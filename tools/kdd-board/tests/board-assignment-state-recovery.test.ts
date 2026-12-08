import assert from 'node:assert/strict';
import { execFileSync, spawn, type ChildProcess } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { once } from 'node:events';
import fs from 'node:fs';
import path from 'node:path';
import { test, type TestContext } from 'node:test';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { tempOutsideGit } from './project-fixture.ts';

const task = '/api/tasks/TASK-001';
const assignment = task + '/assignment';
const integration = task + '/integration';
const caseDirectory = path.dirname(fileURLToPath(import.meta.url));
const fixture = path.resolve(caseDirectory,'../../../tests/fixtures');
const worker = path.join(caseDirectory,'board-ephemeral-fixture.mjs');
const python = process.env.KDD_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');

async function waitFor<T>(read: () => T | Promise<T>, until: (value: T) => boolean, label: string) {
  const deadline = Date.now() + 70_000;
  while (Date.now() < deadline) {
    const value = await read();
    if (until(value)) return value;
    await delay(75);
  }
  assert.fail(label + ' did not settle');
}

async function stop(child: ChildProcess) {
  if (child.exitCode !== null || child.signalCode !== null) return;
  const exited = once(child,'exit');
  child.kill('SIGKILL');
  await exited;
}

function project(t: TestContext, mode: string) {
  const area = fs.realpathSync(tempOutsideGit('kdd-assignment-storage-'));
  const root = path.join(area,'project');
  const faults = path.join(area,'fault-module');
  const marker = path.join(area,'storage-fault.json');
  const token = randomBytes(24).toString('hex');
  const boards: ChildProcess[] = [];
  const env = {...process.env};
  for (const key of Object.keys(env)) if (key.startsWith('GIT_')) delete env[key];
  delete env.NODE_TEST_CONTEXT;
  Object.assign(env,{GIT_CONFIG_NOSYSTEM:'1', GIT_CONFIG_GLOBAL:process.platform==='win32' ? 'NUL' : '/dev/null',
    PYTHONDONTWRITEBYTECODE:'1', PYTHONUTF8:'1', KDD_PYTHON:python, KDD_PROJECT_DIR:root,
    KDD_BOARD_TOKEN:token, KDD_BOARD_FINISH_PROBES:area, KDD_ASSIGNMENT_STORAGE_FIXTURE:area,
    KDD_ASSIGNMENT_STORAGE_FAULT:mode, PYTHONPATH:faults,
    KDD_BOARD_AGENT_ARGV:JSON.stringify([process.execPath,worker,'agent',area,'valid'])});
  t.after(async () => {
    fs.writeFileSync(path.join(area,'release'),'');
    for (const child of boards) await stop(child);
    assert.equal(fs.realpathSync(area),area);
    assert.ok(path.basename(area).startsWith('kdd-assignment-storage-'));
    fs.rmSync(area,{recursive:true,force:true,maxRetries:5,retryDelay:100});
  });
  fs.mkdirSync(faults);
  fs.copyFileSync(path.join(fixture,'board_assignment_storage_fault.py'),path.join(faults,'sitecustomize.py'));
  const {approved_ref} = JSON.parse(execFileSync(python,
    ['-B',path.join(fixture,'board_ephemeral_assignment.py'),root],{env,encoding:'utf8',timeout:45_000}));
  const git = (...args: string[]) => execFileSync('git',['--no-replace-objects','-C',root,...args],
    {env,encoding:'utf8',timeout:15_000}).trim();
  const ready = git('rev-parse','main');
  const tip = () => git('for-each-ref','--format=%(objectname)','refs/heads/task/TASK-001');
  const events = (name: string) => {
    const filename = path.join(area,name);
    return fs.existsSync(filename) ? fs.readFileSync(filename,'utf8').trim().split('\n').filter(Boolean) : [];
  };
  async function open() {
    const portFile = path.join(area,'port-'+boards.length);
    const child = spawn(process.execPath,[worker,'board',area,'normal',portFile],{env,cwd:root,windowsHide:true});
    boards.push(child);
    await waitFor(() => {
      assert.equal(child.exitCode,null);
      return fs.existsSync(portFile);
    },Boolean,'Board startup');
    const port = fs.readFileSync(portFile,'ascii');
    const request = async (route: string, body?: object) => {
      const response = await fetch('http://127.0.0.1:'+port+route,
        {method:body ? 'POST' : 'GET', headers:{authorization:'Bearer '+token,'content-type':'application/json'},
        body:body ? JSON.stringify(body) : undefined, signal:AbortSignal.timeout(30_000)});
      return {http:response.status,data:await response.json()};
    };
    return {request,close:() => stop(child)};
  }
  function fault() {
    const snapshot = JSON.parse(fs.readFileSync(marker,'utf8'));
    assert.equal(snapshot.coordinator,'board_agent_assignment.py');
    assert.equal(snapshot.mode,mode);
    return snapshot;
  }
  const lock = path.join(root,'.git','kdd-tasks.lock');
  async function withForeignLock<T>(operation: () => Promise<T>) {
    const marker = 'foreign-coordinator-fixture';
    fs.writeFileSync(lock,marker,{flag:'wx'});
    try { return await operation(); }
    finally {
      assert.equal(fs.readFileSync(lock,'utf8'),marker);
      fs.unlinkSync(lock);
    }
  }
  const record = () => fs.readFileSync(path.join(root,'.git','kdd-board-assignments','TASK-001.json'),'utf8');
  const manualStart = () => execFileSync(python,['-B',path.join(root,'scripts','tasks.py'),'--repo-root',root,
    'start','TASK-001','--assignee','codex-ephemeral','--json'],{env,encoding:'utf8',timeout:45_000});
  return {open, submit:{approved_ref}, git, ready, tip, fault, record, manualStart, withForeignLock,
    faultObserved:() => fs.existsSync(marker),
    workerFinished:() => fs.existsSync(path.join(area,'worker-finished')),
    agentRuns:() => events('agent.jsonl').map(line => JSON.parse(line)),
    oracleRuns:() => events('runs.jsonl').map(line => JSON.parse(line)),
    release:() => fs.writeFileSync(path.join(area,'release'),'')};
}

type Board = Awaited<ReturnType<ReturnType<typeof project>['open']>>;

async function delivered(board: Board) {
  const result = await waitFor(() => board.request(assignment),
    row => row.http !== 200 || row.data?.state === 'proposed' || row.data?.state === 'failed',
    'assignment proposal');
  assert.equal(result.http,200,JSON.stringify(result));
  assert.equal(result.data.state,'proposed',JSON.stringify(result));
  return result.data;
}

test('an unavailable first assignment record leaves Git ready for one retry',async t => {
  const p = project(t,'first-write');
  const first = await p.open();
  const denied = await first.request(assignment,p.submit);
  assert.equal(denied.http,503);
  const interrupted = p.fault();
  assert.equal(interrupted.persisted,null);
  assert.deepEqual([interrupted.head,interrupted.tip],[p.ready,'']);
  assert.equal(p.agentRuns().length,0);
  await first.close();
  const next = await p.open();
  assert.equal((await next.request(task)).data.status,'ready');
  assert.equal((await next.request(assignment,p.submit)).http,202);
  const candidate = await delivered(next);
  assert.equal(p.tip(),candidate.proposed_commit);
  assert.equal(p.agentRuns().length,1);
  assert.equal(p.git('rev-list','--count','--first-parent',p.ready+'..main'),'1');
});

test('a Git start with its acknowledgement lost resumes the recorded assignment once',async t => {
  const p = project(t,'lost-start-ack');
  const first = await p.open();
  const interruptedRequest = await first.request(assignment,p.submit);
  assert.equal(interruptedRequest.http,409);
  const interrupted = p.fault();
  assert.notEqual(interrupted.head,p.ready);
  assert.equal(interrupted.tip,p.ready);
  assert.equal(p.agentRuns().length,0);
  await first.close();
  const next = await p.open();
  await p.withForeignLock(async () => {
    const busy = await next.request(assignment,p.submit);
    assert.equal(busy.http,409,JSON.stringify(busy));
    assert.equal(busy.data.code,'TASK_LOCK');
    assert.equal(p.git('rev-parse','main'),interrupted.head);
    assert.equal(p.agentRuns().length,0);
  });
  const reply = await next.request(assignment,p.submit);
  assert.ok([200,202].includes(reply.http),JSON.stringify(reply));
  assert.ok(interrupted.persisted,'the assignment intent was durable before Git advanced');
  assert.equal(reply.data.assignment_id,interrupted.persisted.assignment_id);
  const candidate = await delivered(next);
  assert.equal(candidate.assignment_id,interrupted.persisted.assignment_id);
  assert.equal(p.git('rev-parse','main'),interrupted.head);
  assert.equal(p.agentRuns().length,1);
});

test('a replacement start with the same tree cannot resume an interrupted assignment',async t => {
  const p = project(t,'lost-start-ack');
  const first = await p.open();
  const interrupted = await first.request(assignment,p.submit);
  assert.equal(interrupted.http,409);
  const published = p.fault();
  assert.equal(published.tip,p.ready);
  await first.close();
  const tree = p.git('rev-parse',published.head+'^{tree}');
  const parent = p.git('rev-parse',published.head+'^1');
  const subject = p.git('show','-s','--format=%s',published.head);
  const later = p.git('-c','user.name=Independent coordinator fixture','commit-tree',tree,'-p',parent,'-m',subject);
  assert.notEqual(later,published.head);
  p.git('update-ref','refs/heads/main',later,published.head);
  assert.equal(p.git('rev-parse','main^{tree}'),tree);

  const second = await p.open();
  const stale = await second.request(assignment,p.submit);
  assert.equal(stale.http,409,JSON.stringify(stale));
  assert.equal(p.git('rev-parse','main'),later);
  assert.equal(p.tip(),published.tip);
  assert.equal(p.agentRuns().length,0);
  assert.equal(p.oracleRuns().length,0);
});

test('a manual start cannot supply the interrupted Board start',async t => {
  const p = project(t,'before-start-commit');
  const first = await p.open();
  assert.equal((await first.request(assignment,p.submit)).http,409);
  assert.equal(p.fault().head,p.ready);
  assert.equal(p.git('rev-parse','main'),p.ready);
  assert.equal(p.tip(),'');
  await first.close();

  p.manualStart();
  const manual = p.git('rev-parse','main');
  const second = await p.open();
  assert.equal((await second.request(assignment,p.submit)).http,409);
  assert.equal(p.git('rev-parse','main'),manual);
  assert.equal(p.tip(),p.ready);
  assert.equal(p.agentRuns().length,0);
});

test('a published proposal stays confirmable after its final record write fails',async t => {
  const p = project(t,'final-write');
  const first = await p.open();
  const started = await first.request(assignment,p.submit);
  assert.equal(started.http,202,JSON.stringify(started));
  await waitFor(p.workerFinished,Boolean,'agent worker exit after proposal save');
  assert.equal(p.faultObserved(),true,'the proposal save fault was reached');
  const interrupted = p.fault();
  assert.equal(interrupted.persisted.assignment_id,started.data.assignment_id);
  assert.equal(interrupted.tip,interrupted.persisted.proposed_commit);
  assert.equal(p.agentRuns().length,1);
  await first.close();

  const second = await p.open();
  const durable = p.record();
  const alternative = p.git('commit-tree',p.git('rev-parse',interrupted.tip+'^{tree}'),
    '-p',interrupted.persisted.branch_base,'-m','An independent advancement of the task branch');
  p.git('update-ref','refs/heads/task/TASK-001',alternative,interrupted.tip);
  const drifted = await second.request(assignment);
  assert.notEqual(drifted.data?.state,'proposed');
  assert.equal(p.record(),durable);
  const unavailable = await second.request(integration,{assignment_id:started.data.assignment_id,
    proposed_commit:interrupted.tip});
  assert.equal(unavailable.http,409,JSON.stringify(unavailable));
  assert.equal(p.tip(),alternative);
  assert.equal(p.git('rev-parse','main'),interrupted.head);
  p.git('update-ref','refs/heads/task/TASK-001',interrupted.tip,alternative);

  const beforeRead = p.record();
  const found = await delivered(second);
  assert.equal(p.record(),beforeRead);
  assert.equal(found.assignment_id,started.data.assignment_id);
  assert.equal(found.proposed_commit,interrupted.tip);
  const same = await second.request(assignment,p.submit);
  assert.equal(same.data.proposed_commit,found.proposed_commit);
  assert.equal(same.data.assignment_id,found.assignment_id);
  assert.equal(p.agentRuns().length,1);
  assert.equal(p.oracleRuns().length,0);
  const exact = {assignment_id:found.assignment_id,proposed_commit:found.proposed_commit};
  assert.equal((await second.request(integration,{...exact,proposed_commit:p.ready})).http,409);
  assert.equal(p.git('rev-parse','main'),interrupted.head);
  const accepted = await second.request(integration,exact);
  assert.equal(accepted.http,202,JSON.stringify(accepted));
  const tested = accepted.data.integrated_commit;
  const run = accepted.data.acceptance.run_id;
  assert.ok(run);
  assert.equal(p.git('show','-s','--format=%P',tested),interrupted.head+' '+interrupted.tip);
  await second.close();

  const final = await p.open();
  const repeat = await final.request(integration,exact);
  assert.equal(repeat.http,202,JSON.stringify(repeat));
  assert.equal(repeat.data.acceptance.run_id,run);
  p.release();
  const done = await waitFor(() => final.request(task+'/acceptance'),
    row => row.http !== 200 || ['done','failed'].includes(row.data.state),'Git acceptance');
  assert.equal(done.data.state,'done',JSON.stringify(done));
  assert.equal(done.data.run_id,run);
  assert.equal(p.git('rev-parse','main'),done.data.closed_commit);
  assert.equal(p.git('rev-parse','main^1'),tested);
  assert.equal(p.git('rev-list','--count','--first-parent',p.ready+'..main'),'3');
  const evidence = await final.request(task+'/evidence');
  const receipt = JSON.parse(p.git('show','main:'+evidence.data.artifact.path));
  assert.equal(receipt.tested_commit,tested);
  assert.equal(receipt.branch_tip,found.proposed_commit);
  assert.equal(receipt.acceptance.checks.length,6);
  for (const {passes} of receipt.acceptance.checks) {
    assert.deepEqual(passes.map((entry: {iteration:number}) => entry.iteration),[1,2]);
    assert.equal(passes[0].case_ids_sha256,passes[1].case_ids_sha256);
  }
  assert.deepEqual(p.oracleRuns().map(row => row.head),Array(12).fill(tested));
  assert.equal(p.agentRuns().length,1);
});
