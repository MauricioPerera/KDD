import assert from 'node:assert/strict';
import {execFileSync, fork, spawn, type ChildProcess} from 'node:child_process';
import {createHash, randomBytes} from 'node:crypto';
import {once} from 'node:events';
import fs from 'node:fs';
import path from 'node:path';
import {after, test, type TestContext} from 'node:test';
import {setTimeout as delay} from 'node:timers/promises';
import {fileURLToPath} from 'node:url';
import {tempOutsideGit} from './project-fixture.ts';

const task = '/api/tasks/TASK-001';
const endpoint = task + '/acceptance';
const fixturePath = fileURLToPath(new URL('../../../tests/fixtures/board_recovery_project.py', import.meta.url));
const serverPath = fileURLToPath(new URL('./board-recovery-server.mjs', import.meta.url));
const python = process.env.KDD_PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3');
// A Windows venv can insert a redirector between Node and the Python coordinator.
const coordinatorPython = execFileSync(python, ['-c', 'import sys; print(sys._base_executable)'],
  {encoding: 'utf8', timeout: 10_000}).trim();

type ProcessWitness = {pid: number; birth: string | null};
type Event = {kind: 'listening'; port: number} | ({kind: 'worker'} & ProcessWitness) | {kind: 'listener-closed' | 'dispatch-held'};
type Reply = {
  state?: string; run_id?: string; code?: string; error_code?: string; status?: string;
  tested_commit?: string; approved_ref?: string; closed_commit?: string; receipt_sha256?: string;
  artifact?: {path: string; sha256: string}; acceptance?: {passes: number; checks: number};
};

async function until<T>(read: () => T | Promise<T>, ready: (value: T) => boolean, description: string, timeout = 25_000) {
  const deadline = Date.now() + timeout;
  do {
    const result = await read();
    if (ready(result)) return result;
    await delay(50);
  } while (Date.now() < deadline);
  assert.fail(description);
}

function processProbe(action: '--owns' | '--wait' | '--stop', records: ProcessWitness[]): boolean {
  return JSON.parse(execFileSync(coordinatorPython, ['-B', fixturePath, action, JSON.stringify(records)],
    {encoding: 'utf8', timeout: 95_000}));
}

function alive(record: ProcessWitness) {
  return processProbe('--owns', [record]);
}

async function stop(child: ChildProcess) {
  if (child.exitCode !== null || child.signalCode !== null) return;
  const exited = once(child, 'exit');
  assert.ok(child.kill('SIGKILL'), 'stop the fixture process');
  await exited;
}

// Exercise task-acceptance.ts through the production server and its authenticated routes.
async function openBoard(env: NodeJS.ProcessEnv, testedCommit: string, holdDispatch: boolean, onChild: (child: ChildProcess) => void) {
  const token = randomBytes(24).toString('hex');
  const child = fork(serverPath, [], {env: {...env, KDD_BOARD_TOKEN: token, KDD_TEST_HOLD_FINISH: holdDispatch ? '1' : '0'},
    execArgv: [], stdio: ['ignore', 'ignore', 'pipe', 'ipc']});
  onChild(child);
  const witnesses: ProcessWitness[] = [];
  const workers: number[] = [];
  let port = 0;
  let closed = false;
  let dispatchHeld = false;
  let stderr = '';
  child.stderr?.on('data', chunk => {stderr = (stderr + chunk).slice(-4_000);});
  child.on('message', (message: Event) => {
    if (message.kind === 'listening') port = message.port;
    if (message.kind === 'worker') {
      workers.push(message.pid);
      witnesses.push({pid: message.pid, birth: message.birth});
    }
    if (message.kind === 'listener-closed') closed = true;
    if (message.kind === 'dispatch-held') dispatchHeld = true;
  });
  await until(() => {
    assert.equal(child.exitCode, null, 'Board exited before listening: ' + stderr);
    return port;
  }, Boolean, 'Board must start listening');
  async function request(route: string, method = 'GET', body?: object) {
    const response = await fetch('http://127.0.0.1:' + port + route, {method,
      headers: {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', Connection: 'close'},
      body: body && JSON.stringify(body), signal: AbortSignal.timeout(15_000)});
    return {http: response.status, body: await response.json() as Reply};
  }
  return {
    child, workers, witnesses, request, get dispatchHeld() { return dispatchHeld; },
    read: () => request(endpoint),
    start: (route = endpoint) => request(route, 'POST', {tested_commit: testedCommit}),
    closeListener: async () => {
      child.send('close-listener');
      await until(() => closed, Boolean, 'the old Board must release its listener');
    },
  };
}

type Project = {root: string; approved_ref: string; tested_commit: string};
let seed: Project | undefined;
let seedDirectory: string | undefined;

after(() => {
  if (!seedDirectory) return;
  assert.equal(fs.realpathSync(seedDirectory), seedDirectory);
  assert.ok(path.basename(seedDirectory).startsWith('kdd-board-recovery-seed-'));
  fs.rmSync(seedDirectory, {recursive: true, force: true, maxRetries: 3});
});

function prepared(env: NodeJS.ProcessEnv) {
  if (seed) return seed;
  seedDirectory = fs.realpathSync(tempOutsideGit('kdd-board-recovery-seed-'));
  const root = path.join(seedDirectory, 'reference');
  seed = JSON.parse(execFileSync(python, ['-B', fixturePath, root],
    {env, encoding: 'utf8', timeout: 90_000})) as Project;
  // The seed contains a normal standalone .git directory. Copy its bytes for an independent repository per case.
  const owners = execFileSync('git', ['worktree', 'list', '--porcelain'], {cwd: root, env, encoding: 'utf8'});
  assert.equal(owners.split(/\r?\n/).filter(line => line.startsWith('worktree ')).length, 1);
  assert.ok(fs.lstatSync(path.join(root, '.git')).isDirectory());
  return seed;
}

function fixture(t: TestContext) {
  const area = fs.realpathSync(tempOutsideGit('kdd-board-recovery-'));
  const probe = path.join(area, 'probe');
  const log = path.join(probe, 'runs.jsonl');
  const children: ChildProcess[] = [];
  const boards: Awaited<ReturnType<typeof openBoard>>[] = [];
  fs.mkdirSync(probe);
  let observedOracles: () => ProcessWitness[] = () => [];
  const release = () => fs.writeFileSync(path.join(probe, 'release'), '');
  t.after(async () => {
    release();
    try {
      const tracked = [...boards.flatMap(board => board.witnesses), ...observedOracles()];
      assert.ok(processProbe('--wait', tracked), 'the fixture coordinators must exit before deleting their worktrees');
    } finally {
      await Promise.all(children.map(stop));
    }
    assert.equal(fs.realpathSync(area), area);
    assert.ok(path.basename(area).startsWith('kdd-board-recovery-'));
    fs.rmSync(area, {recursive: true, force: true, maxRetries: 3});
  });
  const env = {...process.env};
  for (const key of Object.keys(env)) {
    if (key.startsWith('GIT_') || key === 'NODE_TEST_CONTEXT') delete env[key];
  }
  Object.assign(env, {
    KDD_PROJECT_DIR: path.join(area, 'project'), KDD_PYTHON: coordinatorPython, KDD_BOARD_FINISH_PROBES: probe,
    GIT_CONFIG_GLOBAL: process.platform === 'win32' ? 'NUL' : '/dev/null',
    GIT_CONFIG_NOSYSTEM: '1', GIT_NO_REPLACE_OBJECTS: '1', PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1',
  });
  const template = prepared(env);
  const project = {...template, root: env.KDD_PROJECT_DIR!};
  fs.cpSync(template.root, project.root, {recursive: true, force: false, errorOnExist: true});
  const git = (...args: string[]) => execFileSync('git', ['--no-replace-objects', ...args],
    {cwd: project.root, env, encoding: 'utf8', timeout: 10_000}).trim();
  const board = async (holdDispatch = false) => {
    const service = await openBoard(env, project.tested_commit, holdDispatch, child => children.push(child));
    boards.push(service);
    return service;
  };
  const entries = () => fs.existsSync(log) ? fs.readFileSync(log, 'utf8').split(/\r?\n/)
    .slice(0, -1).map(line => JSON.parse(line) as ({kind: string; head: string} & ProcessWitness)) : [];
  observedOracles = () => entries().map(({pid, birth}) => ({pid, birth}));
  const releaseOracle = ({pid, birth}: ProcessWitness) =>
    fs.writeFileSync(path.join(probe, 'release-' + pid + '-' + birth), '');
  const runs = () => entries().map(({kind, head}) => ({kind, head}));
  const gitDir = fs.realpathSync(git('rev-parse', '--path-format=absolute', '--git-common-dir'));
  assert.equal(gitDir, path.join(fs.realpathSync(project.root), '.git'));
  const lock = path.join(gitDir, 'kdd-tasks.lock');
  const failPolicy = (enable = true) => {
    const file = path.join(probe, 'fail-policy');
    if (enable) fs.writeFileSync(file, '');
    else fs.rmSync(file, {force: true});
  };
  return {project, git, board, runs, entries, release, releaseOracle, env, children, lock, failPolicy};
}

type Fixture = ReturnType<typeof fixture>;
type Board = Awaited<ReturnType<Fixture['board']>>;

async function startBlocked(f: Fixture) {
  const board = await f.board();
  const started = await board.start();
  assert.equal(started.http, 202);
  assert.equal(started.body.state, 'running');
  assert.match(started.body.run_id ?? '', /^[0-9a-f-]{36}$/);
  const coordinator = await until(() => board.witnesses[0], Boolean, 'the real coordinator must start');
  await until(f.runs, rows => rows.length > 0, 'the original oracle must reach its barrier');
  assert.deepEqual(f.runs(), [{kind: 'primary', head: f.project.tested_commit}]);
  const oracle = f.entries()[0];
  assert.ok(alive(coordinator) && alive(oracle));
  return {board, coordinator, oracle, id: started.body.run_id!};
}

async function interrupt(blocked: Awaited<ReturnType<typeof startBlocked>>) {
  // Stop Board first so it cannot turn the interruption into a reported oracle failure.
  await stop(blocked.board.child);
  assert.ok(processProbe('--stop', [blocked.coordinator, blocked.oracle]), 'the original process tree must stop');
}

async function checkClosed(f: Fixture, board: Board, id: string, expectedRuns: number) {
  const result = await until(board.read, reply => reply.body.state !== 'running', 'acceptance must finish', 90_000);
  assert.equal(result.http, 200);
  assert.equal(result.body.state, 'done');
  assert.equal(result.body.run_id, id);
  assert.equal(result.body.tested_commit, f.project.tested_commit);
  assert.equal(result.body.approved_ref, f.project.approved_ref);
  const closed = f.git('rev-parse', 'main');
  assert.equal(result.body.closed_commit, closed);
  assert.equal(f.git('rev-list', '--parents', '-1', closed), closed + ' ' + f.project.tested_commit);
  const evidence = await board.request(task + '/evidence');
  assert.equal(evidence.http, 200);
  assert.equal(evidence.body.status, 'available');
  assert.deepEqual(evidence.body.acceptance && {passes: evidence.body.acceptance.passes,
    checks: evidence.body.acceptance.checks}, {passes: 2, checks: 6});
  assert.ok(evidence.body.artifact);
  const raw = execFileSync('git', ['--no-replace-objects', 'show', closed + ':' + evidence.body.artifact.path],
    {cwd: f.project.root, env: f.env, timeout: 10_000});
  const digest = createHash('sha256').update(raw).digest('hex');
  assert.equal(evidence.body.artifact.sha256, digest);
  assert.equal(result.body.receipt_sha256, digest);
  const receipt = JSON.parse(raw.toString('utf8'));
  for (const check of receipt.acceptance.checks) {
    assert.deepEqual(check.passes.map((pass: {iteration: number}) => pass.iteration), [1, 2]);
    assert.equal(check.passes[0].executed, 1);
    assert.equal(check.passes[1].executed, 1);
    assert.match(check.passes[0].case_ids_sha256, /^[0-9a-f]{64}$/);
    assert.equal(check.passes[0].case_ids_sha256, check.passes[1].case_ids_sha256);
  }
  assert.equal(f.runs().length, expectedRuns);
  assert.ok(f.runs().every(row => row.head === f.project.tested_commit));
  return result;
}

async function replaceListener(original: Awaited<ReturnType<typeof startBlocked>>) {
  if (process.platform === 'win32') {
    // This runner also terminates Python on Board exit. Keep the actual worker alive for this case.
    await original.board.closeListener();
  } else {
    await stop(original.board.child);
  }
  assert.ok(alive(original.coordinator));
}

test('a new Board attaches to a live worker without dispatching a second coordinator', async t => {
  const f = fixture(t);
  const original = await startBlocked(f);
  await replaceListener(original);
  const next = await f.board();
  const seen = await next.read();
  const repeated = await next.start();
  assert.deepEqual([seen.http, seen.body.state, seen.body.run_id, repeated.http, repeated.body.run_id],
    [200, 'running', original.id, 202, original.id]);
  const other = await next.start('/api/tasks/TASK-002/acceptance');
  assert.deepEqual([other.http, other.body.code], [409, 'TASK_LOCK']);
  assert.deepEqual(next.workers, []);
  f.release();
  await checkClosed(f, next, original.id, 12);
  assert.deepEqual(next.workers, []);
});

test('two fresh Boards recover a killed coordinator once before the first HTTP request', async t => {
  const f = fixture(t);
  const original = await startBlocked(f);
  f.releaseOracle(original.oracle);
  const secondPass = await until(f.entries, rows => rows.length === 2, 'the original must enter its second pass');
  assert.ok(secondPass[0].pid !== secondPass[1].pid || secondPass[0].birth !== secondPass[1].birth);
  assert.ok(alive(secondPass[1]));
  await interrupt({...original, oracle: secondPass[1]});
  assert.equal(f.git('rev-parse', 'main'), f.project.tested_commit);
  const boards = await Promise.all([f.board(), f.board()]);
  await until(f.runs, rows => rows.length > 2, 'restart must resume the real oracle without a new HTTP request');
  assert.deepEqual(f.runs(), Array(3).fill({kind: 'primary', head: f.project.tested_commit}));
  for (const answer of await Promise.all(boards.map(board => board.start()))) {
    assert.deepEqual([answer.http, answer.body.state, answer.body.run_id], [202, 'running', original.id]);
  }
  f.release();
  for (const board of boards) await checkClosed(f, board, original.id, 14);
  assert.equal(boards.flatMap(board => board.workers).length, 1);
});

test('a dead coordinator cannot dispatch a replacement over a surviving oracle', async t => {
  const f = fixture(t);
  const original = await startBlocked(f);
  await stop(original.board.child);
  assert.ok(processProbe('--stop', [original.coordinator]), 'the old coordinator must stop');
  const previousSurvived = alive(original.oracle);
  const marker = fs.readFileSync(f.lock);
  const next = await f.board(true);
  const observed = await until(next.read, reply => next.dispatchHeld || reply.body.state !== 'running',
    'resume only after the old oracle ends or report a blocked attempt', 55_000);
  assert.equal(observed.http, 200);
  assert.equal(observed.body.run_id, original.id);
  if (next.dispatchHeld) {
    assert.equal(observed.body.state, 'running');
    assert.equal(alive(original.oracle), false);
  } else {
    assert.ok(previousSurvived);
    assert.deepEqual([observed.body.state, observed.body.error_code], ['failed', 'TASK_LOCK']);
    assert.deepEqual(fs.readFileSync(f.lock), marker);
  }
  assert.deepEqual(next.workers, []);
  assert.deepEqual(f.runs(), [{kind: 'primary', head: f.project.tested_commit}]);
  assert.equal(f.git('rev-parse', 'main'), f.project.tested_commit);
});

test('a completed receipt retains the original run ID across a process restart', async t => {
  const f = fixture(t);
  const original = await startBlocked(f);
  f.release();
  const closed = await checkClosed(f, original.board, original.id, 12);
  await stop(original.board.child);
  const next = await f.board();
  const seen = await next.read();
  const repeated = await next.start();
  for (const reply of [seen, repeated]) {
    assert.equal(reply.http, 200);
    assert.deepEqual(reply.body, closed.body);
  }
  assert.deepEqual(next.workers, []);
  assert.equal(f.runs().length, 12);
});

test('a candidate that changed while Board was down keeps its run ID and reports TASK_RACE', async t => {
  const f = fixture(t);
  const original = await startBlocked(f);
  await interrupt(original);
  f.git('commit', '-q', '--allow-empty', '-m', 'Advance main while Board is offline');
  const advanced = f.git('rev-parse', 'main');
  assert.notEqual(advanced, f.project.tested_commit);
  assert.equal(f.git('rev-parse', 'main^{tree}'), f.git('rev-parse', f.project.tested_commit + '^{tree}'));
  const next = await f.board();
  const failure = await until(next.read, result => result.body.state !== 'running', 'record the changed SHA');
  assert.equal(failure.http, 200);
  assert.deepEqual([failure.body.state, failure.body.error_code, failure.body.run_id,
    failure.body.tested_commit, failure.body.approved_ref],
  ['failed', 'TASK_RACE', original.id, f.project.tested_commit, f.project.approved_ref]);
  f.release();
  assert.equal(f.git('rev-parse', 'main'), advanced);
  assert.equal((await next.request(task)).body.status, 'in_progress');
  assert.equal((await next.request(task + '/evidence')).body.status, 'pending');
  assert.deepEqual(f.runs(), [{kind: 'primary', head: f.project.tested_commit}]);
});

test('a 202 survives termination before the first dispatch and starts once after reopening', async t => {
  const f = fixture(t);
  const original = await f.board(true);
  const accepted = await original.start();
  assert.deepEqual([accepted.http, accepted.body.state], [202, 'running']);
  assert.match(accepted.body.run_id ?? '', /^[0-9a-f-]{36}$/);
  await stop(original.child);
  assert.deepEqual(original.workers, []);
  assert.deepEqual(f.runs(), []);
  const next = await f.board();
  await until(f.runs, rows => rows.length === 1, 'the acknowledged run must start from durable state');
  const repeated = await next.start();
  assert.deepEqual([repeated.http, repeated.body.run_id], [202, accepted.body.run_id]);
  f.release();
  await checkClosed(f, next, accepted.body.run_id!, 12);
  assert.equal(next.workers.length, 1);
});

test('an interrupted run preserves a staged change and reports TASK_DIRTY', async t => {
  const f = fixture(t);
  const original = await startBlocked(f);
  await interrupt(original);
  const file = path.join(f.project.root, 'src/feature1.py');
  fs.appendFileSync(file, '\n# A local edit made with Board offline.\n');
  f.git('add', '--', 'src/feature1.py');
  const staged = f.git('diff', '--cached', '--binary');
  const bytes = fs.readFileSync(file);
  assert.ok(staged.includes('A local edit'));
  const next = await f.board();
  const failed = await until(next.read, result => result.body.state !== 'running', 'report the dirty worktree');
  assert.deepEqual([failed.http, failed.body.state, failed.body.error_code, failed.body.run_id],
    [200, 'failed', 'TASK_DIRTY', original.id]);
  assert.equal(f.git('rev-parse', 'main'), f.project.tested_commit);
  assert.equal(f.git('diff', '--cached', '--binary'), staged);
  assert.deepEqual(fs.readFileSync(file), bytes);
  assert.deepEqual(f.runs(), [{kind: 'primary', head: f.project.tested_commit}]);
});

function holdExternalLock(f: Fixture) {
  const command = [
    'import sys', 'from pathlib import Path', 'sys.path.insert(0, "scripts")', 'from task_git import _lock',
    'with _lock(Path.cwd()):', '    print("locked", flush=True)', '    sys.stdin.read(1)',
  ].join('\n');
  const child = spawn(coordinatorPython, ['-B', '-c', command], {cwd: f.project.root, env: f.env,
    stdio: ['pipe', 'pipe', 'pipe']});
  f.children.push(child);
  let output = '';
  let stderr = '';
  child.stdout.on('data', chunk => {output += chunk;});
  child.stderr.on('data', chunk => {stderr += chunk;});
  return {
    child,
    ready: () => until(() => {
      assert.equal(child.exitCode, null, 'external coordinator exited: ' + stderr);
      return output.trim();
    }, value => value === 'locked', 'the external coordinator must hold the Git lock'),
    release: async () => {
      const exited = once(child, 'exit');
      child.stdin.end('x');
      assert.deepEqual(await exited, [0, null]);
    },
  };
}

test('starting Board and reading idle state preserve a lock owned by a real external coordinator', async t => {
  const f = fixture(t);
  const holder = holdExternalLock(f);
  await holder.ready();
  const marker = fs.readFileSync(f.lock);
  const board = await f.board();
  const reply = await board.read();
  assert.deepEqual([reply.http, reply.body.state], [200, 'idle']);
  assert.ok((holder.child.exitCode === null && holder.child.signalCode === null));
  assert.deepEqual(fs.readFileSync(f.lock), marker);
  assert.deepEqual(board.workers, []);
  assert.deepEqual(f.runs(), []);
  await holder.release();
  assert.equal(fs.existsSync(f.lock), false);
});

for (const owner of ['active', 'stopped']) {
  test('recovery preserves a foreign '+owner+' lock and reports the blocked original attempt', async t => {
    const f = fixture(t);
    const original = await startBlocked(f);
    await interrupt(original);
    // Simulate a separate actor acquiring the lock after the isolated fixture removes its dead owner.
    fs.rmSync(f.lock, {force: true});
    const holder = holdExternalLock(f);
    await holder.ready();
    if (owner === 'stopped') await stop(holder.child);
    const marker = fs.readFileSync(f.lock);
    const next = await f.board();
    const blocked = await until(next.read, result => result.body.state !== 'running', 'report the external lock');
    assert.equal(blocked.http, 200);
    assert.deepEqual([blocked.body.state, blocked.body.error_code, blocked.body.run_id, blocked.body.tested_commit],
      ['failed', 'TASK_LOCK', original.id, f.project.tested_commit]);
    const repeated = await next.start();
    assert.equal(repeated.http, 200);
    assert.deepEqual(repeated.body, blocked.body);
    assert.equal((holder.child.exitCode === null && holder.child.signalCode === null), owner === 'active');
    assert.deepEqual(fs.readFileSync(f.lock), marker);
    assert.deepEqual(f.runs(), [{kind: 'primary', head: f.project.tested_commit}]);
    assert.equal(f.git('rev-parse', 'main'), f.project.tested_commit);
    if (owner === 'active') await holder.release();
  });
}

test('a real oracle failure persists after restart and permits an explicit retry', async t => {
  const f = fixture(t);
  f.failPolicy();
  const original = await startBlocked(f);
  if (process.platform !== 'win32') await stop(original.board.child);
  f.release();
  assert.ok(processProbe('--wait', [original.coordinator]), 'the real policy must finish with a failure');
  assert.deepEqual(f.runs().map(row => row.kind), ['primary', 'primary', 'policy']);
  if (process.platform === 'win32') {
    const failed = await until(original.board.read, result => result.body.state !== 'running', 'save the original failure');
    assert.deepEqual([failed.http, failed.body.state, failed.body.error_code], [200, 'failed', 'TASK_ACCEPTANCE']);
    await stop(original.board.child);
  }
  const next = await f.board();
  const seen = await next.read();
  const repeated = await next.start();
  assert.deepEqual([seen.http, seen.body.state, seen.body.error_code, seen.body.run_id],
    [200, 'failed', 'TASK_ACCEPTANCE', original.id]);
  assert.deepEqual(repeated, seen);
  assert.deepEqual(next.workers, []);
  assert.equal(f.git('rev-parse', 'main'), f.project.tested_commit);
  f.failPolicy(false);
  const retry = await next.request(endpoint, 'POST', {tested_commit: f.project.tested_commit, retry: true});
  assert.deepEqual([retry.http, retry.body.state], [202, 'running']);
  assert.notEqual(retry.body.run_id, original.id);
  await checkClosed(f, next, retry.body.run_id!, 15);
});

test('the fixture refuses a stale process identity and can stop the process it actually owns', async t => {
  const child = spawn(coordinatorPython, ['-c', 'import time; time.sleep(60)'], {stdio: 'ignore'});
  t.after(() => stop(child));
  await once(child, 'spawn');
  const pid = child.pid!;
  const birth = JSON.parse(execFileSync(coordinatorPython, ['-B', fixturePath, '--birth', String(pid)],
    {encoding: 'utf8', timeout: 10_000}));
  const nativeBirth = process.platform === 'win32'
    ? execFileSync(path.join(process.env.SystemRoot!, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe'),
      ['-NoLogo', '-NoProfile', '-NonInteractive', '-Command',
        '(Get-Process -Id ' + pid + ').StartTime.ToUniversalTime().ToFileTimeUtc().ToString("x16")'],
      {encoding: 'utf8', timeout: 15_000}).trim()
    : fs.readFileSync('/proc/' + pid + '/stat', 'utf8').split(/\) /).at(-1)!.split(' ')[19];
  assert.equal(birth, nativeBirth);
  const observed = {pid, birth};
  const windows = process.platform === 'win32';
  const older = BigInt((windows ? '0x' : '') + birth) - 1n;
  const outdated = {pid, birth: windows ? older.toString(16).padStart(16, '0') : older.toString()};
  assert.ok(alive(observed));
  assert.equal(alive(outdated), false);
  assert.ok(processProbe('--stop', [outdated]));
  assert.ok(alive(observed));
  const exit = once(child, 'exit');
  assert.ok(processProbe('--stop', [observed]));
  await exit;
  assert.equal(alive(observed), false);
});
