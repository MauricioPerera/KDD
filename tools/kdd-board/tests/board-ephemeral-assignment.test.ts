import assert from 'node:assert/strict';
import { execFileSync, spawn, type ChildProcess } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import { once } from 'node:events';
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { test, type TestContext } from 'node:test';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { tempOutsideGit } from './project-fixture.ts';

// These requests exercise the Git routes in git-api.ts through Board's real server.
const task = '/api/tasks/TASK-001';
const assignment = task + '/assignment';
const integration = task + '/integration';
const worker = fileURLToPath(new URL('./board-ephemeral-fixture.mjs', import.meta.url));
const prepare = fileURLToPath(new URL('../../../tests/fixtures/board_ephemeral_assignment.py', import.meta.url));
const python = process.env.KDD_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');

async function waitFor<T>(read: () => Promise<T> | T, predicate: (value: T) => boolean, label: string, timeout = 25000) {
  const until = Date.now() + timeout;
  let value: T;
  do {
    value = await read();
    if (predicate(value)) return value;
    await delay(70);
  } while (Date.now() < until);
  assert.fail(label + ' did not settle: ' + JSON.stringify(value));
}

async function stop(child: ChildProcess) {
  if (child.exitCode !== null || child.signalCode !== null) return;
  const stopped = once(child, 'exit');
  child.kill('SIGKILL');
  await stopped;
}

function standardVenv(area: string, env: NodeJS.ProcessEnv) {
  const prefix = path.join(area, 'runtime');
  execFileSync(python, ['-B','-m','venv','--without-pip',prefix], {env, timeout:45000});
  const executable = path.join(prefix, process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  const purelib = execFileSync(executable, ['-B','-c','import sysconfig; print(sysconfig.get_path("purelib"))'],
    {env, encoding:'utf8', timeout:12000}).trim();
  const marker = path.join(area,'worker-interpreter.json');
  const observer = [
    'import json, os, sys',
    'from pathlib import Path',
    'if "work" in sys.argv and Path(sys.argv[0]).name == "board_agent_assignment.py":',
    '    data = {"pid": os.getpid(), "prefix": sys.prefix}',
    '    Path(' + JSON.stringify(marker) + ').write_text(json.dumps(data), encoding="utf-8")',
    '',
  ].join('\n');
  fs.writeFileSync(path.join(purelib,'sitecustomize.py'),observer);
  return {executable, prefix, marker};
}

async function project(t: TestContext, behavior = 'valid', useVenv = false) {
  const area = fs.realpathSync(tempOutsideGit('kdd-board-ephemeral-'));
  const root = path.join(area, 'project');
  const token = randomBytes(24).toString('hex');
  const children: ChildProcess[] = [];
  t.after(async () => {
    fs.writeFileSync(path.join(area, 'release'), '');
    fs.writeFileSync(path.join(area, 'release-agent'), '');
    for (const child of children) await stop(child);
    assert.equal(fs.realpathSync(area), area);
    assert.ok(path.basename(area).startsWith('kdd-board-ephemeral-'));
    fs.rmSync(area, {recursive:true, force:true, maxRetries:5, retryDelay:100});
  });
  const env = {...process.env};
  for (const key of Object.keys(env)) if (key.startsWith('GIT_')) delete env[key];
  Object.assign(env, {GIT_CONFIG_GLOBAL:process.platform === 'win32' ? 'NUL' : '/dev/null',
    GIT_CONFIG_NOSYSTEM:'1', GIT_NO_REPLACE_OBJECTS:'1', PYTHONUTF8:'1', PYTHONDONTWRITEBYTECODE:'1',
    KDD_PYTHON:python, KDD_PROJECT_DIR:root, KDD_BOARD_TOKEN:token, KDD_BOARD_FINISH_PROBES:area,
    KDD_BOARD_AGENT_ARGV:JSON.stringify([process.execPath, worker, 'agent', area, behavior])});
  const runtime = useVenv ? standardVenv(area,env) : null;
  if (runtime) env.KDD_PYTHON = runtime.executable;
  delete env.NODE_TEST_CONTEXT;
  const {approved_ref, contract} = JSON.parse(execFileSync(python, ['-B', prepare, root],
    {env, encoding:'utf8', timeout:45000}));
  fs.mkdirSync(path.join(root,'.kdd-board'));
  fs.writeFileSync(path.join(root,'.kdd-board/vault.env'), 'KDD_EPHEMERAL_VAULT_CANARY=fixture-only\n');
  env.KDD_EPHEMERAL_VAULT_CANARY = 'fixture-only';
  const git = (...args: string[]) => execFileSync('git', ['--no-replace-objects','-C',root,...args],
    {env, encoding:'utf8', timeout:12000}).trim();
  const head = () => git('rev-parse', 'refs/heads/main');
  const tip = () => git('rev-parse', 'refs/heads/task/TASK-001');
  const ready = head();
  const lines = (name: string) => {
    const source = path.join(area,name);
    return fs.existsSync(source) ? fs.readFileSync(source,'utf8').trim().split('\n').map(line => JSON.parse(line)) : [];
  };

  async function open(mode = 'normal') {
    const marker = path.join(area, 'port-' + children.length);
    const child = spawn(process.execPath, [worker, 'board', area, mode, marker], {env, cwd:root, windowsHide:true});
    children.push(child);
    let output = '';
    child.stdout?.setEncoding('utf8').on('data', data => {output += data;});
    child.stderr?.setEncoding('utf8').on('data', data => {output += data;});
    const port = await waitFor(() => {
      assert.equal(child.exitCode, null, output);
      return fs.existsSync(marker) ? Number(fs.readFileSync(marker,'ascii')) : 0;
    }, n => n > 0, 'Board listen', 15000);
    async function request(route: string, method = 'GET', body?: object, auth = true) {
      const response = await fetch('http://127.0.0.1:' + port + route, {method,
        headers:{'content-type':'application/json',...(auth ? {authorization:'Bearer '+token} : {})},
        body:body === undefined ? undefined : JSON.stringify(body),signal:AbortSignal.timeout(25000)});
      return {http:response.status, data:await response.json()};
    }
    return {request, stop:() => stop(child)};
  }
  return {area, root, git, head, tip, ready, open, approved_ref, contract, runtime,
    agentRuns:() => lines('agent.jsonl'), oracleRuns:() => lines('runs.jsonl')};
}

type Reply = {http:number; data:any};
type Board = {request(route:string, method?:string, body?:object, auth?:boolean):Promise<Reply>};
type ReceiptPass = {iteration:number; case_ids_sha256:string; executed:number};

function began(reply: Reply, approved: string) {
  assert.equal(reply.http, 202, JSON.stringify(reply));
  assert.equal(reply.data.approved_ref, approved);
  assert.equal(reply.data.state, 'working');
  assert.ok(reply.data.assignment_id);
  return reply.data;
}

async function proposal(board: Board) {
  const reply = await waitFor(() => board.request(assignment),
    reply => reply.http !== 200 || reply.data?.state === 'proposed' || reply.data?.state === 'failed',
    'ephemeral proposal');
  assert.equal(reply.http, 200, JSON.stringify(reply));
  assert.equal(reply.data.state, 'proposed', JSON.stringify(reply));
  assert.match(reply.data.proposed_commit, /^[a-f0-9]{40}$/);
  return reply.data;
}

test('existing Git task remains readable and starting an assignment requires authorization', async t => {
  const p = await project(t);
  const board = await p.open();
  const current = await board.request(task);
  assert.equal(current.http, 200);
  assert.equal(current.data.status, 'ready');
  assert.equal((await board.request(assignment, 'POST', {approved_ref:p.approved_ref}, false)).http, 401);
  assert.equal(p.head(), p.ready);
  assert.equal(p.agentRuns().length, 0);
});

test('Board accepts the recorded approval only and the client cannot add an executable', async t => {
  const p = await project(t);
  const board = await p.open();
  assert.equal((await board.request(assignment,'POST',{approved_ref:p.ready})).http, 409);
  assert.equal((await board.request(assignment,'POST',{approved_ref:p.approved_ref,executable:'not-permitted'})).http, 400);
  const status = await board.request(assignment);
  assert.equal(status.http, 200);
  assert.equal(status.data, null);
  assert.equal(p.git('for-each-ref','refs/heads/task/TASK-001'), '');
  assert.equal(p.head(), p.ready);
  assert.equal(p.agentRuns().length, 0);
});

test('a standard Python venv preserves the worker identity across a Board restart', async t => {
  const p = await project(t,'held',true);
  const runtime = p.runtime;
  assert.ok(runtime);
  const first = await p.open();
  const payload = {approved_ref:p.approved_ref};
  const started = began(await first.request(assignment,'POST',payload),p.approved_ref);
  const before = p.head();
  await waitFor(async () => {
    const reply = await first.request(assignment);
    assert.equal(reply.data?.state,'working',JSON.stringify(reply));
    return p.agentRuns();
  }, runs => runs.length === 1, 'venv agent subprocess');
  const observed = JSON.parse(fs.readFileSync(runtime.marker,'utf8'));
  const common = p.git('rev-parse','--path-format=absolute','--git-common-dir');
  const file = path.join(common,'kdd-board-assignments','TASK-001.json');
  const original = fs.readFileSync(file,'utf8');
  const record = JSON.parse(original);
  const [host,pid,birth] = JSON.parse(record.owner);
  assert.equal(pid,observed.pid);
  assert.equal(fs.realpathSync(observed.prefix),fs.realpathSync(runtime.prefix));
  assert.equal(record.assignment_id,started.assignment_id);
  const differentBirth = birth.replace(/\d+$/, (digits: string) => String(BigInt(digits) + 1n));
  assert.notEqual(differentBirth,birth);
  const stale = JSON.stringify({...record, owner:JSON.stringify([host,pid,differentBirth])});
  // The fixture keeps the real worker alive until the release file is written.
  fs.writeFileSync(file,stale);
  try {
    const rejected = await first.request(assignment);
    assert.equal(rejected.http,200);
    assert.equal(rejected.data.state,'failed');
    assert.equal(rejected.data.error_code,'TASK_AGENT_INTERRUPTED');
    assert.equal(fs.readFileSync(file,'utf8'),stale);
  } finally {
    fs.writeFileSync(file,original);
  }
  await first.stop();
  const reopened = await p.open();
  const retry = began(await reopened.request(assignment,'POST',payload),p.approved_ref);
  assert.equal(retry.assignment_id,started.assignment_id);
  assert.equal(p.agentRuns().length,1);
  fs.writeFileSync(path.join(p.area,'release-agent'),'');
  await waitFor(() => JSON.parse(fs.readFileSync(file,'utf8')).state, state => state === 'proposed', 'persisted venv proposal');
  const proposed = await proposal(reopened);
  assert.equal(proposed.assignment_id,started.assignment_id);
  assert.equal(p.tip(),proposed.proposed_commit);
  assert.equal(p.head(),before);
  assert.equal(p.agentRuns().length,1);
  assert.equal(p.oracleRuns().length,0);
});

test('a fresh agent proposal and the same human confirmation survive restarts and close only once', async t => {
  const p = await project(t);
  const first = await p.open();
  const started = began(await first.request(assignment,'POST',{approved_ref:p.approved_ref}), p.approved_ref);
  const proposed = await proposal(first);
  const agent = p.agentRuns();
  assert.equal(agent.length, 1);
  const agentRelativePath = path.relative(fs.realpathSync(p.root),agent[0].checkout);
  assert.ok(agentRelativePath === '..' || agentRelativePath.startsWith('..'+path.sep) || path.isAbsolute(agentRelativePath));
  assert.equal(proposed.assignment_id, started.assignment_id);
  assert.equal(proposed.branch_base, p.ready);
  assert.equal(proposed.contract_sha256, createHash('sha256').update(p.git('show',p.approved_ref+':'+p.contract)+'\n').digest('hex'));
  for (const name of ['assignment_id','task_id','approved_ref','branch_base','contract_sha256']) {
    assert.equal(agent[0].packet[name], proposed[name]);
  }
  assert.equal(p.tip(), proposed.proposed_commit);
  const startedMain = p.head();
  assert.equal(p.git('rev-parse','main^1'), p.ready);
  assert.equal(p.git('diff','--name-only',p.ready,startedMain), 'knowledge/tasks/TASK-001.md');
  assert.equal(p.oracleRuns().length, 0);
  await first.stop();

  observeConfirmation(p.area,p.git);
  const second = await p.open('pause');
  const replay = await second.request(assignment,'POST',{approved_ref:p.approved_ref});
  assert.equal(replay.http, 200);
  assert.equal(replay.data.assignment_id, proposed.assignment_id);
  assert.equal(replay.data.proposed_commit, proposed.proposed_commit);
  assert.equal(p.head(), startedMain);
  const confirm = {assignment_id:proposed.assignment_id, proposed_commit:proposed.proposed_commit};
  assert.equal((await second.request(integration,'POST',confirm,false)).http, 401);
  assert.equal(p.head(), startedMain);
  const interrupted = second.request(integration, 'POST', confirm).then(
    reply => ({reply}), failure => ({failure}),
  );
  await waitFor(() => fs.existsSync(path.join(p.area,'acceptance-entry')), Boolean, 'merge published before acceptance');
  const decision = JSON.parse(fs.readFileSync(path.join(p.area,'confirmation-before-ref.json'),'utf8')).confirmation;
  assert.deepEqual(decision,{...confirm,expected_main:startedMain});
  const merged = p.head();
  assert.deepEqual(p.git('show','-s','--format=%P',merged).split(' '), [startedMain,proposed.proposed_commit]);
  assert.equal(p.oracleRuns().length, 0);
  await second.stop();
  assert.ok('failure' in await interrupted);

  const third = await p.open();
  const integrated = await third.request(assignment);
  assert.equal(integrated.data.integrated_commit, merged);
  const submitted = await third.request(integration,'POST',confirm);
  assert.equal(submitted.http, 202, JSON.stringify(submitted));
  assert.equal(submitted.data.assignment_id, proposed.assignment_id);
  assert.equal(submitted.data.proposed_commit, proposed.proposed_commit);
  assert.equal(submitted.data.integrated_commit, merged);
  assert.ok(submitted.data.acceptance.run_id);
  assert.equal(submitted.data.acceptance.tested_commit, merged);
  assert.equal(submitted.data.acceptance.approved_ref, p.approved_ref);
  const repeated = await third.request(integration,'POST',confirm);
  assert.equal(repeated.data.acceptance.run_id, submitted.data.acceptance.run_id);
  fs.writeFileSync(path.join(p.area,'release'), '');
  const closed = await waitFor(() => third.request(task+'/acceptance'),
    reply => reply.http !== 200 || reply.data.state !== 'running', 'two-pass Git closure', 50000);
  assert.equal(closed.data.state, 'done', JSON.stringify(closed));
  assert.equal(closed.data.run_id, submitted.data.acceptance.run_id);
  assert.equal(closed.data.closed_commit, p.head());
  assert.equal(p.git('rev-parse','main^1'), merged);
  assert.equal(p.git('rev-list','--count','--first-parent',p.ready+'..main'), '3');
  const evidence = await third.request(task+'/evidence');
  assert.equal(evidence.data.status, 'available');
  assert.equal(evidence.data.acceptance.passes, 2);
  assert.equal(evidence.data.acceptance.checks, 6);
  const receipt = JSON.parse(p.git('show','main:'+evidence.data.artifact.path));
  assert.equal(receipt.branch_tip, proposed.proposed_commit);
  assert.equal(receipt.tested_commit, merged);
  assert.equal(receipt.approved_ref, p.approved_ref);
  for (const item of receipt.acceptance.checks as {passes:ReceiptPass[]}[]) {
    assert.deepEqual(item.passes.map(pass => pass.iteration), [1,2]);
    assert.equal(item.passes[0].case_ids_sha256, item.passes[1].case_ids_sha256);
    assert.ok(item.passes.every(pass => pass.executed === 1));
  }
  assert.deepEqual(p.oracleRuns().map(row => row.head), Array(12).fill(merged));
  assert.equal(p.agentRuns().length, 1);
  await third.stop();

  const fourth = await p.open();
  const done = await fourth.request(integration,'POST',confirm);
  assert.equal(done.http, 200, JSON.stringify(done));
  assert.equal(done.data.assignment_id, proposed.assignment_id);
  assert.equal(done.data.proposed_commit, proposed.proposed_commit);
  assert.equal(done.data.acceptance.closed_commit, closed.data.closed_commit);
  assert.equal(done.data.acceptance.run_id, closed.data.run_id);
  assert.equal(p.head(), closed.data.closed_commit);
  assert.equal(p.agentRuns().length, 1);
  assert.equal(p.oracleRuns().length, 12);
});

for (const [behavior,code] of [['oracle','TASK_PERIMETER'], ['empty','TASK_PROPOSAL_EMPTY'],
  ['directory','TASK_PERIMETER'], ['interrupted','TASK_AGENT_FAILED']]) {
  test('assignment rejects the '+behavior+' agent delivery without publishing a proposal', async t => {
    const p = await project(t, behavior);
    const board = await p.open();
    const running = began(await board.request(assignment,'POST',{approved_ref:p.approved_ref}), p.approved_ref);
    const failed = await waitFor(() => board.request(assignment),
      reply => reply.http !== 200 || ['failed','proposed'].includes(reply.data?.state),
      'rejected '+behavior+' agent delivery');
    assert.equal(failed.http, 200, JSON.stringify(failed));
    assert.equal(failed.data.state, 'failed', JSON.stringify(failed));
    assert.equal(failed.data.error_code, code);
    assert.equal(failed.data.proposed_commit, null);
    assert.equal(p.tip(), p.ready);
    const retries = await board.request(assignment, 'POST', {approved_ref:p.approved_ref});
    assert.equal(retries.http, 200);
    assert.equal(retries.data.assignment_id, running.assignment_id);
    assert.equal(p.agentRuns().length, 1);
    assert.equal(p.oracleRuns().length, 0);
    assert.equal(p.git('diff','--name-only',p.ready,p.head()), 'knowledge/tasks/TASK-001.md');
    assert.equal(p.git('status','--porcelain'), '');
  });
}

test('the next integration verifies the confirmed SHA and refuses main drift', async t => {
  const p = await project(t);
  const board = await p.open();
  began(await board.request(assignment,'POST',{approved_ref:p.approved_ref}),p.approved_ref);
  const proposed = await proposal(board);
  const spec = {assignment_id:proposed.assignment_id,proposed_commit:proposed.proposed_commit};
  const started = p.head();
  const wrong = await board.request(integration,'POST',{...spec,proposed_commit:p.ready});
  assert.equal(wrong.http, 409);
  assert.equal(p.head(), started);
  const changedTip = p.git('commit-tree',p.git('rev-parse',proposed.proposed_commit+'^{tree}'),
    '-p',proposed.proposed_commit,'-m','Move the proposed task branch');
  p.git('update-ref','refs/heads/task/TASK-001',changedTip,proposed.proposed_commit);
  const staleTip = await board.request(integration,'POST',spec);
  assert.equal(staleTip.http, 409, JSON.stringify(staleTip));
  assert.equal(p.head(), started);
  assert.equal(p.tip(), changedTip);
  assert.equal(p.oracleRuns().length, 0);
  p.git('update-ref','refs/heads/task/TASK-001',proposed.proposed_commit,changedTip);
  p.git('commit','--allow-empty','-m','Advance canonical main before approval');
  const advanced = p.head();
  const stale = await board.request(integration,'POST',spec);
  assert.equal(stale.http, 409);
  assert.equal(stale.data.code, 'TASK_RACE');
  assert.equal(p.head(), advanced);
  assert.equal(p.tip(), proposed.proposed_commit);
  assert.equal((await board.request(assignment)).data.proposed_commit, proposed.proposed_commit);
  assert.equal(p.oracleRuns().length, 0);
});

test('concurrent requests and a reopened Board attach to a worker already in progress', async t => {
  const p = await project(t, 'held');
  const first = await p.open();
  const payload = {approved_ref:p.approved_ref};
  const started = began(await first.request(assignment,'POST',payload),p.approved_ref);
  await waitFor(p.agentRuns, runs => runs.length > 0, 'worker subprocess');
  const workerPid = p.agentRuns()[0].pid;
  const second = await p.open();
  const replies = await Promise.all([
    first.request(assignment,'POST',payload),
    second.request(assignment,'POST',payload),
  ]);
  for (const reply of replies) {
    assert.ok([200,202].includes(reply.http), JSON.stringify(reply));
    assert.equal(reply.data.assignment_id, started.assignment_id);
  }
  await first.stop();
  assert.doesNotThrow(() => process.kill(workerPid,0));
  const reopened = await p.open();
  const observed = await reopened.request(assignment,'POST',payload);
  assert.equal(observed.data.assignment_id, started.assignment_id);
  assert.equal(observed.data.state, 'working');
  assert.equal(p.agentRuns().length, 1);
  fs.writeFileSync(path.join(p.area,'release-agent'), '');
  const result = await proposal(reopened);
  assert.equal(result.assignment_id, observed.data.assignment_id);
  assert.equal(p.agentRuns().length, 1);
  assert.equal(p.oracleRuns().length, 0);
});

test('an external merge cannot substitute for the human confirmation of the assignment', async t => {
  const p = await project(t);
  const board = await p.open();
  began(await board.request(assignment,'POST',{approved_ref:p.approved_ref}),p.approved_ref);
  const candidate = await proposal(board);
  p.git('merge','--no-ff','task/TASK-001','-m','Integrate outside the assignment');
  const merged = p.head();
  await board.stop();
  const reopened = await p.open();
  const response = await reopened.request(integration,'POST',{
    assignment_id:candidate.assignment_id, proposed_commit:candidate.proposed_commit,
  });
  assert.equal(response.http, 409, JSON.stringify(response));
  assert.equal(response.data.code, 'TASK_RACE');
  assert.equal(p.head(), merged);
  assert.equal(p.oracleRuns().length, 0);
});

test('Board shows the exact proposal and integrates only from the operator action', async t => {
  const p = await project(t);
  const board = await p.open();
  const ready = (await board.request(task)).data;
  await showAssignment(board, ready, async view => {
    assert.match(view.html, /id="git-agent-assignment-start"/);
    assert.equal(p.agentRuns().length, 0);
    assert.equal(p.head(), p.ready);
    await view.click('git-agent-assignment-start');
  });
  const candidate = await proposal(board);
  const before = p.head();
  const running = (await board.request(task)).data;
  await showAssignment(board, running, async view => {
    assert.match(view.html, new RegExp(candidate.proposed_commit));
    assert.equal(p.head(), before);
    assert.equal(p.oracleRuns().length, 0);
    fs.writeFileSync(path.join(p.area,'release'), '');
    await view.click('git-agent-assignment-confirm');
  });
  const closed = await waitFor(() => board.request(task+'/acceptance'),
    reply => reply.http !== 200 || reply.data.state === 'done' || reply.data.state === 'failed',
    'acceptance from Board action', 50000);
  assert.equal(closed.data.state, 'done', JSON.stringify(closed));
  assert.equal(p.git('show','-s','--format=%P',closed.data.tested_commit),
    before + ' ' + candidate.proposed_commit);
});

async function showAssignment(board: Board, taskData: any,
  inspect: (view: {html:string; click:(id:string)=>Promise<unknown>}) => Promise<void>) {
  const nodes = new Map<string,any>();
  function node(id: string) {
    if (!nodes.has(id)) nodes.set(id,{innerHTML:'',textContent:'',value:'',hidden:false,disabled:false,
      dataset:{},style:{},classList:{add(){},remove(){}},closest(){return this;},
      insertAdjacentHTML(){},addEventListener(){},setAttribute(){},querySelectorAll(){return [];}});
    return nodes.get(id);
  }
  const context = vm.createContext({
    document:{getElementById:node,activeElement:null,querySelectorAll:()=>[]}, console, URLSearchParams, Headers,
  });
  context.window = context;
  vm.runInContext(fs.readFileSync(new URL('../public/git-board.js',import.meta.url),'utf8'), context);
  async function api(route: string, options?: {method?:string;body?:string}) {
    const reply = await board.request(route,options?.method,options?.body ? JSON.parse(options.body) : undefined);
    if (reply.http >= 400) throw new Error(JSON.stringify(reply));
    return reply.data;
  }
  await context.KddGitBoard.configure(api);
  await context.KddGitBoard.render(taskData,api,async()=>{});
  await inspect({html:node('workspace-container').innerHTML,click:async id => {
    assert.equal(typeof node(id).onclick, 'function');
    return node(id).onclick({preventDefault(){}});
  }});
}

function observeConfirmation(area: string, git: (...args:string[])=>string) {
  const hooks = path.join(area,'hooks');
  fs.mkdirSync(hooks);
  const source = [
    '#!/bin/sh','test "$1" = prepared || exit 0',
    'while read -r old new ref; do',
    '  if test "$ref" = refs/heads/main && test ! -e "$KDD_BOARD_FINISH_PROBES/confirmation-before-ref.json"; then',
    '    common="$(git rev-parse --path-format=absolute --git-common-dir)" || exit 1',
    '    cat "$common/kdd-board-assignments/TASK-001.json" > "$KDD_BOARD_FINISH_PROBES/confirmation-before-ref.json" || exit 1',
    '  fi',
    'done','',
  ].join('\n');
  fs.writeFileSync(path.join(hooks,'reference-transaction'),source,{mode:0o755});
  git('config','--local','core.hooksPath',hooks);
}
