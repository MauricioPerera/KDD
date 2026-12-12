import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
import { existsSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { join, basename } from 'node:path';
import { test } from 'node:test';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { tempOutsideGit } from './project-fixture.ts';

const board = fileURLToPath(new URL('./board-ephemeral-fixture.mjs', import.meta.url));
const fixture = fileURLToPath(new URL('../../../tests/fixtures/board_ephemeral_assignment.py', import.meta.url));
const adapter = fileURLToPath(new URL('../../../scripts/board_lmstudio_agent.py', import.meta.url));
const pythonOption = process.env.KDD_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const model = 'thinkingmachines/inkling-2-mini';
const task = '/api/tasks/TASK-001';
const assignment = task + '/assignment';
const integration = task + '/integration';

async function waitFor<T>(read: () => Promise<T> | T, ready: (value: T) => boolean, label: string) {
  const deadline = Date.now() + 55000;
  do {
    const value = await read();
    if (ready(value)) return value;
    await delay(85);
  } while (Date.now() < deadline);
  assert.fail(label + ' did not settle');
}

test('LM Studio proposes through Board and only confirmation of the exact SHA runs the two passes', async t => {
  const area = realpathSync(tempOutsideGit('kdd-board-lmstudio-'));
  const root = join(area, 'project');
  const token = 'fixture-only-board-token';
  const replies: { route: string; model: string; packet: string }[] = [];
  const server = createServer(async (req, res) => {
    let raw = '';
    for await (const chunk of req) raw += chunk;
    const body = JSON.parse(raw);
    replies.push({route: req.url ?? '', model: body.model, packet: raw});
    const content = JSON.stringify({path: 'src/feature1.py',
      content: 'def f1(value):\n    if value < 0:\n        raise ValueError("negative")\n    return value * 10\n'});
    res.setHeader('Content-Type', 'application/json');
    res.end(JSON.stringify({model, choices: [{message:{role:'assistant', content}, finish_reason:'stop'}]}));
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const address = server.address();
  assert.ok(address && typeof address !== 'string');

  const env = {...process.env};
  for (const name of Object.keys(env)) if (name.startsWith('GIT_')) delete env[name];
  delete env.NODE_TEST_CONTEXT;
  Object.assign(env, {
    GIT_CONFIG_GLOBAL:process.platform === 'win32' ? 'NUL' : '/dev/null',
    GIT_CONFIG_NOSYSTEM:'1', GIT_NO_REPLACE_OBJECTS:'1', PYTHONUTF8:'1', PYTHONDONTWRITEBYTECODE:'1',
    KDD_PROJECT_DIR:root, KDD_BOARD_TOKEN:token, KDD_BOARD_FINISH_PROBES:area,
  });
  const python = execFileSync(pythonOption, ['-B', '-c', 'import sys; print(sys.executable)'],
    {env, encoding:'utf8', timeout:12000}).trim();
  env.KDD_PYTHON = python;
  env.KDD_BOARD_AGENT_ARGV = JSON.stringify([python, '-B', adapter, '--model', model, '--port', String(address.port)]);

  let child: ReturnType<typeof spawn> | undefined;
  t.after(async () => {
    if (child && child.exitCode === null && child.signalCode === null) {
      const exit = once(child, 'exit');
      child.kill();
      await exit;
    }
    server.closeAllConnections();
    await new Promise<void>(resolve => server.close(() => resolve()));
    assert.equal(realpathSync(area), area);
    assert.ok(basename(area).startsWith('kdd-board-lmstudio-'));
    rmSync(area,{recursive:true,force:true,maxRetries:8,retryDelay:100});
  });
  const {approved_ref} = JSON.parse(execFileSync(python, ['-B', fixture, root],
    {env, encoding:'utf8', timeout:45000}));
  const git = (...args: string[]) => execFileSync('git', ['--no-replace-objects', '-C', root, ...args],
    {env, encoding:'utf8', timeout:12000}).trim();
  const head = () => git('rev-parse','refs/heads/main');
  const ready = head();
  const runs = join(area, 'runs.jsonl');
  const marker = join(area,'port');
  child = spawn(process.execPath, [board, 'board', area, 'normal', marker],
    {env, cwd:root, windowsHide:true, stdio:'ignore'});

  const port = await waitFor(() => existsSync(marker) ? Number(readFileSync(marker,'ascii')) : 0,
    value => value > 0, 'Board listen');
  async function request(route: string, body?: object) {
    const response = await fetch('http://127.0.0.1:'+port+route,{
      method:body === undefined ? 'GET' : 'POST',
      headers:{authorization:'Bearer '+token,'content-type':'application/json'},
      body:body === undefined ? undefined : JSON.stringify(body),
      signal:AbortSignal.timeout(25000),
    });
    return {status:response.status, value:await response.json()};
  }

  assert.equal((await request(assignment, {approved_ref:ready})).status,409);
  assert.equal(replies.length,0);
  const started = await request(assignment,{approved_ref});
  assert.equal(started.status,202);
  const proposal = await waitFor(() => request(assignment),
    reply => ['proposed','failed'].includes(reply.value?.state), 'LM Studio proposal');
  assert.equal(proposal.value.state,'proposed',JSON.stringify(proposal));
  const {assignment_id, proposed_commit} = proposal.value;
  assert.equal(assignment_id,started.value.assignment_id);
  assert.equal(replies.length,1);
  assert.equal(replies[0].route,'/v1/chat/completions');
  assert.equal(replies[0].model,model);
  assert.ok(!replies[0].packet.includes(token));
  assert.equal(git('rev-parse','refs/heads/task/TASK-001'),proposed_commit);
  assert.equal(git('diff','--name-only',ready,proposed_commit),'src/feature1.py');
  const startedMain = head();
  assert.equal(git('diff','--name-only',ready,startedMain),'knowledge/tasks/TASK-001.md');
  assert.equal(existsSync(runs),false);

  const wrong = await request(integration,{assignment_id,proposed_commit:ready});
  assert.equal(wrong.status,409);
  assert.equal(head(),startedMain);
  assert.equal(existsSync(runs),false);
  const decision = {assignment_id,proposed_commit};
  writeFileSync(join(area,'release'),'');
  const confirmed = await request(integration,decision);
  assert.equal(confirmed.status,202,JSON.stringify(confirmed));
  const { integrated_commit, acceptance } = confirmed.value;
  assert.equal(acceptance.tested_commit,integrated_commit);
  assert.match(acceptance.run_id,/^[0-9a-f-]{36}$/);
  assert.deepEqual(git('show','-s','--format=%P',integrated_commit).split(' '), [startedMain,proposed_commit]);
  const closed = await waitFor(() => request(task+'/acceptance'),
    reply => reply.value.state !== 'running','two-pass closure');
  assert.equal(closed.value.state,'done',JSON.stringify(closed));
  assert.equal(closed.value.run_id,acceptance.run_id);
  assert.equal(git('rev-parse','main^1'),integrated_commit);
  assert.equal(git('rev-list','--count','--first-parent',ready+'..main'),'3');
  const evidence = await request(task+'/evidence');
  assert.equal(evidence.value.acceptance.passes,2);
  assert.equal(evidence.value.acceptance.checks,6);
  const receipt = JSON.parse(git('show','main:'+evidence.value.artifact.path));
  assert.equal(receipt.approved_ref,approved_ref);
  assert.equal(receipt.branch_tip,proposed_commit);
  assert.equal(receipt.tested_commit,integrated_commit);
  for (const check of receipt.acceptance.checks) {
    assert.deepEqual(check.passes.map((pass: {iteration:number}) => pass.iteration),[1,2]);
    assert.match(check.passes[0].case_ids_sha256,/^[0-9a-f]{64}$/);
    assert.equal(check.passes[0].case_ids_sha256,check.passes[1].case_ids_sha256);
    assert.ok(check.passes.every((pass: {executed:number}) => pass.executed === 1));
  }
  const replay = await request(integration,decision);
  assert.equal(replay.status,200);
  assert.equal(replay.value.acceptance.run_id,acceptance.run_id);
  assert.equal(head(),closed.value.closed_commit);
  assert.equal(replies.length,1);
  const executed = readFileSync(runs,'utf8').trim().split('\n').map(line => JSON.parse(line));
  assert.deepEqual(executed.map(row => row.head), Array(12).fill(integrated_commit));
});
