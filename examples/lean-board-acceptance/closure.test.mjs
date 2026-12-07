import assert from 'node:assert/strict';
import {execFileSync, spawnSync} from 'node:child_process';
import {createHash, randomBytes} from 'node:crypto';
import {once} from 'node:events';
import fs from 'node:fs';
import path from 'node:path';
import {test} from 'node:test';
import {setTimeout as delay} from 'node:timers/promises';
import {fileURLToPath} from 'node:url';
import {tempOutsideGit} from '../../tools/kdd-board/tests/project-fixture.ts';

const example = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(example, '../..');
const task = '/api/tasks/TASK-001';
const acceptance = task + '/acceptance';
const python = process.env.KDD_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const leanCommit = '611c117bfaf7b7ae1cfcf246ce6fba31e8f509e9';

function cleanupStack(t) {
  const actions = [];
  t.after(async () => {
    const errors = [];
    for (const action of actions.reverse()) {
      try { await action(errors.length === 0); }
      catch (error) { errors.push(error); }
    }
    if (errors.length) throw new AggregateError(errors, 'Lean pilot cleanup failed');
  });
  return actions;
}

function temporary(cleanups) {
  const root = fs.realpathSync(tempOutsideGit('kdd-lean-close-'));
  cleanups.push(safeToRemove => {
    if (!safeToRemove) throw new Error('Retained the temporary fixture at ' + root);
    assert.equal(fs.realpathSync(root), root);
    assert.ok(path.basename(root).startsWith('kdd-lean-close-'));
    fs.rmSync(root, {recursive: true, force: true, maxRetries: 3});
  });
  return root;
}

function loadLean(root) {
  const directory = process.env.KDD_LEAN_BIN;
  assert.ok(directory && path.isAbsolute(directory), 'KDD_LEAN_BIN must identify the installed Lean bin directory');
  const binary = fs.realpathSync(path.join(directory, process.platform === 'win32' ? 'lean.exe' : 'lean'));
  const sources = path.join(root, 'lean');
  fs.mkdirSync(sources);
  for (const file of ['lean-toolchain', 'Spec.lean', 'Closure.lean', 'Check.lean', 'Proofs.lean']) {
    fs.copyFileSync(path.join(example, file), path.join(sources, file));
  }
  assert.equal(fs.readFileSync(path.join(sources, 'lean-toolchain'), 'utf8').trim(), 'leanprover/lean4:v4.36.0');
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('LEAN_')));
  env.LEAN_PATH = sources;
  function run(...argv) {
    const result = spawnSync(binary, argv, {cwd: sources, env, encoding: 'utf8', timeout: 45_000});
    assert.ifError(result.error);
    assert.equal(result.status, 0, result.stdout + result.stderr);
    return result.stdout;
  }
  const version = run('--version');
  assert.match(version, /version 4\.36\.0,/);
  assert.ok(version.includes('commit ' + leanCommit));
  const compile = (...argv) => run('-DwarningAsError=true', ...argv);
  compile('-o', 'Spec.olean', 'Spec.lean');
  compile('-o', 'Closure.olean', 'Closure.lean');
  return compile;
}

function withEnvironment(cleanups, variables) {
  const names = new Set([...Object.keys(variables), ...Object.keys(process.env).filter(key => key.startsWith('GIT_'))]);
  const original = new Map([...names].map(key => [key, process.env[key]]));
  for (const key of names) delete process.env[key];
  Object.assign(process.env, variables);
  cleanups.push(() => {
    for (const [key, value] of original) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  });
}

async function waitFor(read, condition) {
  const deadline = Date.now() + 40_000;
  while (Date.now() < deadline) {
    const value = await read();
    if (condition(value)) return value;
    await delay(75);
  }
  throw new Error('Timed out waiting for the controlled Board attempt');
}

async function boardFixture(cleanups, root) {
  const probe = path.join(root, 'probe');
  const projectDir = path.join(root, 'project');
  fs.mkdirSync(probe);
  withEnvironment(cleanups, {
    KDD_PROJECT_DIR: projectDir, KDD_PYTHON: python, KDD_BOARD_FINISH_PROBES: probe,
    GIT_CONFIG_GLOBAL: process.platform === 'win32' ? 'NUL' : '/dev/null',
    GIT_CONFIG_NOSYSTEM: '1', PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1',
  });
  const fixture = path.join(repo, 'tests/fixtures/board_finish_acceptance.py');
  const project = JSON.parse(execFileSync(python, ['-B', fixture, projectDir, 'acceptance', 'one'],
    {encoding: 'utf8', timeout: 45_000}));
  const git = (...args) => execFileSync('git', ['--no-replace-objects', ...args],
    {cwd: project.root, encoding: 'utf8', timeout: 15_000});
  const {createServer} = await import('../../tools/kdd-board/src/server.ts');
  const token = randomBytes(24).toString('hex');
  const server = createServer(token);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const origin = 'http://127.0.0.1:' + server.address().port;
  const release = () => fs.writeFileSync(path.join(probe, 'release'), '');
  const failPolicy = path.join(probe, 'fail-policy');
  const log = path.join(probe, 'runs.jsonl');
  const runs = () => fs.existsSync(log)
    ? fs.readFileSync(log, 'utf8').trim().split(/\r?\n/).filter(Boolean).map(line => JSON.parse(line))
    : [];
  async function request(route, body) {
    const response = await fetch(origin + route, {
      method: body ? 'POST' : 'GET',
      body: body && JSON.stringify(body),
      headers: {Authorization: 'Bearer ' + token, 'Content-Type': 'application/json', Connection: 'close'},
      redirect: 'error', signal: AbortSignal.timeout(15_000),
    });
    return {code: response.status, data: await response.json()};
  }
  const status = () => request(acceptance);
  let observedClosure = false;
  async function settle() {
    const settled = await waitFor(status, row => row.code === 200 &&
      ['idle', 'failed', 'done'].includes(row.data.state));
    observedClosure = settled.data.state === 'done';
    return settled;
  }
  cleanups.push(async () => {
    try {
      release();
      if (!observedClosure) await settle();
    } finally {
      server.closeAllConnections();
      await new Promise(resolve => server.close(resolve));
    }
  });
  return {project, git, request, status, settle, runs, failPolicy, release};
}

const hash = text => createHash('sha256').update(text).digest('hex');

function expectation(board) {
  const {approved_ref, tested_commit} = board.project;
  const raw = board.git('show', approved_ref + ':acceptance.json');
  const obligations = JSON.parse(raw).contracts.flatMap(({path, checks}) =>
    [[path, 'oracle-execution'], ...checks.map(({obligation}) => [path, obligation])]);
  return {approved_ref, tested_commit, policy_sha256: hash(raw), obligations};
}

function requireOpen(board) {
  assert.equal(board.git('rev-parse', 'main').trim(), board.project.tested_commit);
  return board.request(task).then(({code, data}) => {
    assert.equal(code, 200);
    assert.equal(data.status, 'in_progress');
  });
}

async function closeAfterRetry(board, expected) {
  const stale = await board.request(acceptance, {tested_commit: expected.approved_ref});
  assert.equal(stale.code, 409);
  assert.equal(stale.data.code, 'TASK_RACE');
  assert.deepEqual(board.runs(), []);

  fs.writeFileSync(board.failPolicy, '');
  const started = await board.request(acceptance, {tested_commit: expected.tested_commit});
  assert.equal(started.code, 202);
  await waitFor(board.runs, rows => rows.length > 0);
  assert.equal((await board.status()).data.state, 'running');
  await requireOpen(board);
  assert.equal((await board.request(task + '/evidence')).data.status, 'pending');
  board.release();

  const failed = await board.settle();
  assert.equal(failed.code, 200);
  assert.equal(failed.data.state, 'failed');
  assert.equal(failed.data.error_code, 'TASK_ACCEPTANCE');
  assert.deepEqual(board.runs().map(row => row.kind), ['primary', 'primary', 'policy']);
  await requireOpen(board);

  fs.unlinkSync(board.failPolicy);
  const retry = await board.request(acceptance, {tested_commit: expected.tested_commit, retry: true});
  assert.equal(retry.code, 202);
  assert.notEqual(retry.data.run_id, started.data.run_id);
  const closed = await board.settle();
  assert.equal(closed.code, 200);
  assert.equal(closed.data.state, 'done');
  assert.equal(closed.data.run_id, retry.data.run_id);
  assert.equal(closed.data.tested_commit, expected.tested_commit);
  assert.equal(closed.data.approved_ref, expected.approved_ref);
  const runs = board.runs().slice(3);
  assert.equal(runs.length, expected.obligations.length * 2);
  assert.ok(runs.every(row => row.head === expected.tested_commit));
  return closed.data;
}

async function readPublished(board, closed) {
  const projection = await board.request(task + '/evidence');
  assert.equal(projection.code, 200);
  const {artifact, status} = projection.data;
  assert.equal(status, 'available');
  assert.equal(projection.data.acceptance.passes, 2);
  assert.equal(board.git('rev-parse', 'main').trim(), closed.closed_commit);
  const parents = board.git('show', '-s', '--format=%P', closed.closed_commit).trim().split(' ');
  const raw = board.git('show', closed.closed_commit + ':' + artifact.path);
  assert.equal(hash(raw), closed.receipt_sha256);
  assert.equal(hash(raw), artifact.sha256);
  const report = JSON.parse(raw);
  assert.equal(report.schema_version, 2);
  assert.equal(report.tested_commit, closed.tested_commit);
  assert.equal(report.approved_ref, closed.approved_ref);
  assert.equal(report.acceptance.policy_sha256, projection.data.acceptance.policy_sha256);
  return {report, artifact, receipt: {...report.acceptance, parents}};
}

function observationsFor(expected, receipt) {
  const accepted = [
    {name: 'published', receipt},
    {name: 'rows-reordered', receipt: {...receipt, checks: receipt.checks.toReversed()}},
  ];
  const absent = ['stale-sha', 'still-running', 'failed-policy'].map(name => ({name, receipt: null}));
  const edits = [
    ['different-tested-sha', copy => {copy.tested_commit = expected.approved_ref;}],
    ['different-approved-sha', copy => {copy.approved_ref = expected.tested_commit;}],
    ['different-parent', copy => {copy.parents = [expected.approved_ref];}],
    ['second-parent', copy => {copy.parents.push(expected.approved_ref);}],
    ['different-policy', copy => {copy.policy_sha256 = hash('another policy');}],
    ['missing-obligation', copy => {copy.checks.pop();}],
    ['repeated-obligation', copy => {copy.checks[1] = copy.checks[0];}],
    ['unexpected-obligation', copy => {copy.checks[0].obligation = 'outside-policy';}],
    ['missing-second-pass', copy => {copy.checks.find(row => row.obligation === 'budget').passes.pop();}],
    ['wrong-pass-number', copy => {copy.checks[0].passes[1].iteration = 1;}],
    ['zero-cases', copy => {for (const row of copy.checks[0].passes) row.executed = 0;}],
    ['different-positive-counts', copy => {copy.checks[0].passes[1].executed += 1;}],
    ['changed-inventory', copy => {copy.checks[0].passes[1].case_ids_sha256 = hash('other case');}],
    ['invalid-equal-inventories', copy => {
      for (const row of copy.checks[0].passes) row.case_ids_sha256 = 'invalid';
    }],
    ['invalid-first-output-digest', copy => {copy.checks[0].passes[0].output_sha256 = 'invalid';}],
    ['invalid-output-digest', copy => {copy.checks[0].passes[1].output_sha256 = 'invalid';}],
  ];
  const changed = edits.map(([name, edit]) => {
    const copy = structuredClone(receipt);
    edit(copy);
    return {name, receipt: copy};
  });
  return {accepted, rejected: [...absent, ...changed]};
}

function commitReceiptVariant(board, published, checks) {
  const node = 'knowledge/tasks/TASK-001.md';
  const report = {...published.report, acceptance: {...published.report.acceptance, checks}};
  const raw = JSON.stringify(report, null, 2) + '\n';
  const receiptFile = path.join(board.project.root, published.artifact.path);
  const previous = hash(fs.readFileSync(receiptFile));
  const file = path.join(board.project.root, node);
  const original = fs.readFileSync(file, 'utf8');
  assert.ok(original.includes(previous));
  fs.writeFileSync(receiptFile, raw);
  fs.writeFileSync(file, original.replace(previous, hash(raw)));
  board.git('add', '--', node, published.artifact.path);
  board.git('commit', '-qm', 'Exercise the evidence projection with a controlled receipt');
  return hash(raw);
}

async function compareReceiptVariants(board, published, reordered, incomplete) {
  const digest = commitReceiptVariant(board, published, reordered.checks);
  const accepted = await board.request(task + '/evidence');
  assert.equal(accepted.code, 200);
  assert.equal(accepted.data.status, 'available');
  assert.equal(accepted.data.artifact.sha256, digest);

  commitReceiptVariant(board, published, incomplete.checks);
  const rejected = await board.request(task + '/evidence');
  assert.equal(rejected.code, 409);
  assert.equal(rejected.data.code, 'TASK_EVIDENCE_INVALID');
  return {reordered: accepted.code, incomplete: rejected.code};
}

test('Lean proves equivalence with the sealed closure rule using standard axioms', t => {
  const compile = loadLean(temporary(cleanupStack(t)));
  compile('Proofs.lean');
});

test('the Lean checker agrees with live Board and rejects incomplete receipt variants', async t => {
  const cleanups = cleanupStack(t);
  const root = temporary(cleanups);
  const compile = loadLean(root);
  const board = await boardFixture(cleanups, root);
  const expected = expectation(board);
  const closed = await closeAfterRetry(board, expected);
  const published = await readPublished(board, closed);
  const {accepted, rejected} = observationsFor(expected, published.receipt);
  const reordered = accepted.find(row => row.name === 'rows-reordered');
  const incomplete = rejected.find(row => row.name === 'missing-second-pass');
  const projection = await compareReceiptVariants(board, published, reordered.receipt, incomplete.receipt);
  const trace = path.join(root, 'trace.json');
  fs.writeFileSync(trace, JSON.stringify({expected, observations: [...accepted, ...rejected]}));
  const actual = JSON.parse(compile('--run', 'Check.lean', trace));
  t.diagnostic(JSON.stringify({tested_commit: expected.tested_commit, approved_ref: expected.approved_ref,
    closed_commit: closed.closed_commit, receipt_sha256: published.artifact.sha256,
    obligations: expected.obligations.length, projection, verdicts: actual}));
  assert.deepEqual(actual, [
    ...accepted.map(row => [row.name, true]), ...rejected.map(row => [row.name, false]),
  ]);
});
