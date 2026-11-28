import assert from 'node:assert/strict';
import {execFileSync, fork, spawn, type ChildProcess} from 'node:child_process';
import {createHash, randomBytes} from 'node:crypto';
import {once} from 'node:events';
import fs from 'node:fs';
import path from 'node:path';
import {test, type TestContext} from 'node:test';
import {setTimeout as delay} from 'node:timers/promises';
import {fileURLToPath} from 'node:url';
import {tempOutsideGit} from './project-fixture.ts';

const task = '/api/tasks/TASK-001';
const endpoint = task + '/acceptance';
const fixturePath = fileURLToPath(new URL('../../../tests/fixtures/board_finish_acceptance.py', import.meta.url));
const serverPath = fileURLToPath(new URL('./board-recovery-server.mjs', import.meta.url));
const python = process.env.KDD_PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3');
// A Windows venv can insert a redirector between Node and the Python coordinator.
const coordinatorPython = execFileSync(python, ['-c', 'import sys; print(sys._base_executable)'],
  {encoding: 'utf8', timeout: 10_000}).trim();

type Event = {kind: 'listening'; port: number} | {kind: 'worker'; pid: number} | {kind: 'listener-closed'};
type Reply = {
  state?: string; run_id?: string; code?: string; error_code?: string; status?: string;
  tested_commit?: string; approved_ref?: string; closed_commit?: string; receipt_sha256?: string;
  artifact?: {path: string; sha256: string}; acceptance?: {passes: number; checks: number};
};

async function until<T>(read: () => T | Promise<T>, ready: (value: T) => boolean, description: string) {
  const deadline = Date.now() + 20_000;
  do {
    const result = await read();
    if (ready(result)) return result;
    await delay(50);
  } while (Date.now() < deadline);
  assert.fail(description);
}

function alive(pid: number) {
  try {
    process.kill(pid, 0);
    if (process.platform !== 'linux') return true;
    return !/\) Z /.test(fs.readFileSync('/proc/' + pid + '/stat', 'utf8'));
  } catch (error) {
    if (['ESRCH', 'ENOENT'].includes((error as NodeJS.ErrnoException).code ?? '')) return false;
    throw error;
  }
}

async function stop(child: ChildProcess) {
  if (child.exitCode !== null || child.signalCode !== null) return;
  const exited = once(child, 'exit');
  assert.ok(child.kill('SIGKILL'), 'stop the fixture process');
  await exited;
}

// Exercise task-acceptance.ts through the production server and its authenticated routes.
async function openBoard(env: NodeJS.ProcessEnv, testedCommit: string, onChild: (child: ChildProcess) => void) {
  const token = randomBytes(24).toString('hex');
  const child = fork(serverPath, [], {env: {...env, KDD_BOARD_TOKEN: token},
    execArgv: [], stdio: ['ignore', 'ignore', 'pipe', 'ipc']});
  onChild(child);
  const workers: number[] = [];
  let port = 0;
  let closed = false;
  let stderr = '';
  child.stderr?.on('data', chunk => {stderr = (stderr + chunk).slice(-4_000);});
  child.on('message', (message: Event) => {
    if (message.kind === 'listening') port = message.port;
    if (message.kind === 'worker') workers.push(message.pid);
    if (message.kind === 'listener-closed') closed = true;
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
    child, workers, request,
    read: () => request(endpoint),
    start: (route = endpoint) => request(route, 'POST', {tested_commit: testedCommit}),
    closeListener: async () => {
      child.send('close-listener');
      await until(() => closed, Boolean, 'the old Board must release its listener');
    },
  };
}

function fixture(t: TestContext, secondTask = false) {
  const area = fs.realpathSync(tempOutsideGit('kdd-board-recovery-'));
  const probe = path.join(area, 'probe');
  const log = path.join(probe, 'runs.jsonl');
  const children: ChildProcess[] = [];
  const boards: Awaited<ReturnType<typeof openBoard>>[] = [];
  fs.mkdirSync(probe);
  const release = () => fs.writeFileSync(path.join(probe, 'release'), '');
  t.after(async () => {
    release();
    await until(() => boards.flatMap(board => board.workers).some(alive), value => !value,
      'the fixture coordinators must exit before deleting their worktrees').finally(async () => {
      await Promise.all(children.map(stop));
    });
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
  const project = JSON.parse(execFileSync(python, ['-B', fixturePath, env.KDD_PROJECT_DIR!, 'acceptance', secondTask ? 'two' : 'one'],
    {env, encoding: 'utf8', timeout: 45_000})) as {root: string; approved_ref: string; tested_commit: string};
  const git = (...args: string[]) => execFileSync('git', ['--no-replace-objects', ...args],
    {cwd: project.root, env, encoding: 'utf8', timeout: 10_000}).trim();
  const board = async () => {
    const service = await openBoard(env, project.tested_commit, child => children.push(child));
    boards.push(service);
    return service;
  };
  const runs = () => fs.existsSync(log) ? fs.readFileSync(log, 'utf8').trim().split(/\r?\n/)
    .filter(Boolean).map(line => JSON.parse(line) as {kind: string; head: string}) : [];
  const gitDir = fs.realpathSync(git('rev-parse', '--path-format=absolute', '--git-common-dir'));
  assert.equal(gitDir, path.join(fs.realpathSync(project.root), '.git'));
  const lock = path.join(gitDir, 'kdd-tasks.lock');
  const failPolicy = () => fs.writeFileSync(path.join(probe, 'fail-policy'), '');
  return {project, git, board, runs, release, env, children, lock, failPolicy};
}

type Fixture = ReturnType<typeof fixture>;
type Board = Awaited<ReturnType<Fixture['board']>>;

async function startBlocked(f: Fixture) {
  const board = await f.board();
  const started = await board.start();
  assert.equal(started.http, 202);
  assert.equal(started.body.state, 'running');
  assert.match(started.body.run_id ?? '', /^[0-9a-f-]{36}$/);
  const pid = await until(() => board.workers[0], Boolean, 'the real coordinator must start');
  await until(f.runs, rows => rows.length > 0, 'the original oracle must reach its barrier');
  assert.deepEqual(f.runs(), [{kind: 'primary', head: f.project.tested_commit}]);
  assert.ok(alive(pid));
  return {board, pid, id: started.body.run_id!};
}

async function interrupt(blocked: Awaited<ReturnType<typeof startBlocked>>) {
  // Stop Board first so it cannot turn the interruption into a reported oracle failure.
  await stop(blocked.board.child);
  if (alive(blocked.pid)) process.kill(blocked.pid, 'SIGKILL');
  await until(() => alive(blocked.pid), value => !value, 'the original coordinator must stop');
}

async function checkClosed(f: Fixture, board: Board, id: string, expectedRuns: number) {
  const result = await until(board.read, reply => reply.body.state !== 'running', 'acceptance must finish');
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
    assert.equal(check.passes[0].case_ids_sha256, check.passes[1].case_ids_sha256);
  }
  assert.equal(f.runs().length, expectedRuns);
  assert.ok(f.runs().every(row => row.head === f.project.tested_commit));
  return result;
}

test('a new Board attaches to a live worker without dispatching a second coordinator', async t => {
  const f = fixture(t, true);
  const original = await startBlocked(f);
  await original.board.closeListener();
  assert.ok(alive(original.pid));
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
  await interrupt(original);
  assert.equal(f.git('rev-parse', 'main'), f.project.tested_commit);
  const boards = await Promise.all([f.board(), f.board()]);
  await until(f.runs, rows => rows.length > 1, 'restart must resume the real oracle without a new HTTP request');
  assert.deepEqual(f.runs(), Array(2).fill({kind: 'primary', head: f.project.tested_commit}));
  for (const answer of await Promise.all(boards.map(board => board.start()))) {
    assert.deepEqual([answer.http, answer.body.state, answer.body.run_id], [202, 'running', original.id]);
  }
  f.release();
  for (const board of boards) await checkClosed(f, board, original.id, 13);
  assert.equal(boards.flatMap(board => board.workers).length, 1);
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
  assert.ok(alive(holder.child.pid!));
  assert.deepEqual(fs.readFileSync(f.lock), marker);
  assert.deepEqual(board.workers, []);
  assert.deepEqual(f.runs(), []);
  await holder.release();
  assert.equal(fs.existsSync(f.lock), false);
});

test('recovery preserves a foreign coordinator lock and reports the blocked original attempt', async t => {
  const f = fixture(t);
  const original = await startBlocked(f);
  await interrupt(original);
  // Simulate a separate actor acquiring the lock after the isolated fixture removes its dead owner.
  fs.rmSync(f.lock, {force: true});
  const holder = holdExternalLock(f);
  await holder.ready();
  const marker = fs.readFileSync(f.lock);
  const next = await f.board();
  const blocked = await until(next.read, result => result.body.state !== 'running', 'report the external lock');
  assert.equal(blocked.http, 200);
  assert.deepEqual([blocked.body.state, blocked.body.error_code, blocked.body.run_id, blocked.body.tested_commit],
    ['failed', 'TASK_LOCK', original.id, f.project.tested_commit]);
  const repeated = await next.start();
  assert.equal(repeated.http, 200);
  assert.deepEqual(repeated.body, blocked.body);
  assert.ok(alive(holder.child.pid!));
  assert.deepEqual(fs.readFileSync(f.lock), marker);
  assert.deepEqual(f.runs(), [{kind: 'primary', head: f.project.tested_commit}]);
  assert.equal(f.git('rev-parse', 'main'), f.project.tested_commit);
  await holder.release();
});

test('a confirmed oracle failure stays failed across restart until an explicit retry', async t => {
  const f = fixture(t);
  f.failPolicy();
  f.release();
  const board = await f.board();
  const started = await board.start();
  assert.equal(started.http, 202);
  const failed = await until(board.read, result => result.body.state !== 'running', 'the real policy must fail');
  assert.deepEqual([failed.http, failed.body.state, failed.body.error_code, failed.body.run_id],
    [200, 'failed', 'TASK_ACCEPTANCE', started.body.run_id]);
  await stop(board.child);
  const next = await f.board();
  const seen = await next.read();
  const repeated = await next.start();
  assert.deepEqual(seen, failed);
  assert.deepEqual(repeated, failed);
  assert.deepEqual(next.workers, []);
  assert.deepEqual(f.runs().map(row => row.kind), ['primary', 'primary', 'policy']);
  assert.equal(f.git('rev-parse', 'main'), f.project.tested_commit);
});
