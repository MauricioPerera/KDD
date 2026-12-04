import assert from 'node:assert/strict';
import {execFileSync, spawn, type ChildProcess} from 'node:child_process';
import {createHash, randomBytes, randomUUID} from 'node:crypto';
import {once} from 'node:events';
import fs from 'node:fs';
import {request as httpRequest, type IncomingMessage} from 'node:http';
import path from 'node:path';
import {test, type TestContext} from 'node:test';
import {setTimeout as delay} from 'node:timers/promises';
import {fileURLToPath} from 'node:url';
import vm from 'node:vm';
import {tempOutsideGit} from './project-fixture.ts';

// The subprocess serves the real routes in git-api.ts against a Git project.
const task = '/api/tasks/TASK-001';
const assignment = task + '/assignment';
const answerPath = assignment + '/answer';
const queue = '/api/board/pending-decisions';
const question = '¿Qué significa <em>Disponible</em> & en espera?';
const answer = 'El cálculo se conserva. Muéstralo como «Disponible».\nCaso ñ y 🧪.';
const python = process.env.KDD_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const server = fileURLToPath(new URL('./board-ephemeral-fixture.mjs', import.meta.url));
const agent = fileURLToPath(new URL('./board-blocking-agent.mjs', import.meta.url));
const prepare = fileURLToPath(new URL('../../../tests/fixtures/board_ephemeral_assignment.py', import.meta.url));

type Reply = {http:number; data:any};
type Board = {
  request(route:string, method?:string, body?:object, authenticated?:boolean):Promise<Reply>;
  rawResponse(body:Buffer, split?:number):Promise<Reply>;
  stop():Promise<void>;
};

async function until<T>(read:()=>T|Promise<T>, done:(value:T)=>boolean, label:string, timeout=25000) {
  const deadline = Date.now() + timeout;
  let result: T;
  do {
    result = await read();
    if (done(result)) return result;
    await delay(75);
  } while (Date.now() < deadline);
  assert.fail(label + ' did not settle: ' + JSON.stringify(result));
}

async function stop(child:ChildProcess) {
  if (child.exitCode !== null || child.signalCode !== null || !child.pid) return;
  const stopped = once(child, 'exit');
  child.kill('SIGKILL');
  await stopped;
}

function jsonl(file:string) {
  if (!fs.existsSync(file)) return [];
  const completeLines = fs.readFileSync(file, 'utf8').split('\n').slice(0, -1);
  return completeLines.map(line => JSON.parse(line));
}

function crashOnDurableAnswer(area:string, state:string, env:NodeJS.ProcessEnv) {
  const prefix = path.join(area,'answer-crash-venv');
  execFileSync(python,['-B','-m','venv','--without-pip',prefix],{env,timeout:45000});
  const executable = path.join(prefix,process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  const purelib = execFileSync(executable,['-B','-c','import sysconfig; print(sysconfig.get_path("purelib"))'],
    {env,encoding:'utf8',timeout:15000}).trim();
  const observer = [
    'import json, os, sys',
    'from pathlib import Path',
    'if Path(sys.argv[0]).name == "board_agent_assignment.py" and "answer" in sys.argv:',
    '    original = os.replace',
    '    file = Path(' + JSON.stringify(state) + ').resolve()',
    '    marker = Path(' + JSON.stringify(path.join(area,'answer-persisted')) + ')',
    '    def has_answer(value):',
    '        if not isinstance(value, dict):',
    '            return False',
    '        return (value.get("answer") == ' + JSON.stringify(answer) +
      ' or any(has_answer(item) for item in value.values()))',
    '    def cut(source, target, *args, **kwargs):',
    '        original(source, target, *args, **kwargs)',
    '        if Path(target).resolve() == file and has_answer(json.loads(file.read_bytes())):',
    '            marker.write_text(str(os.getpid()), encoding="ascii")',
    '            os._exit(89)',
    '    os.replace = cut',
    '',
  ].join('\n');
  fs.writeFileSync(path.join(purelib,'sitecustomize.py'),observer);
  return executable;
}

function hasOwnedProcess(root:string, env:NodeJS.ProcessEnv) {
  const observer = [
    'import json, sys',
    'from pathlib import Path',
    'root = Path(sys.argv[1])',
    'sys.path.insert(0, str(root / "scripts"))',
    'from tasks import _attempts, _owner_active, _oracle_group_active',
    'path = root / ".git/kdd-board-assignments/TASK-001.json"',
    'record = json.loads(path.read_bytes()) if path.is_file() else None',
    'active = bool(record and record.get("owner") and _owner_active(record))',
    'with _attempts(root) as db:',
    '    rows = db.execute("SELECT * FROM acceptance_attempt").fetchall() if db is not None else []',
    '    for row in rows:',
    '        if row["phase"] in ("claimed", "running", "publishing"):',
    '            active |= _owner_active(row) or _oracle_group_active(row["oracle_group"])',
    'print(int(active))',
  ].join('\n');
  return execFileSync(python,['-B','-c',observer,root],{env,encoding:'ascii',timeout:12000}).trim() === '1';
}

function parseReply(http:number, text:string): Reply {
  try { return {http,data:JSON.parse(text)}; } catch { return {http,data:text}; }
}

function project(t:TestContext, scenario='normal') {
  const area = fs.realpathSync(tempOutsideGit('kdd-board-decision-'));
  const root = path.join(area,'project');
  const token = randomBytes(24).toString('hex');
  const state = path.join(root,'.git/kdd-board-assignments/TASK-001.json');
  const children: ChildProcess[] = [];
  const env = {...process.env};
  for (const key of Object.keys(env)) if (key.toUpperCase().startsWith('GIT_')) delete env[key];
  delete env.NODE_TEST_CONTEXT;
  Object.assign(env, {
    GIT_CONFIG_GLOBAL:process.platform === 'win32' ? 'NUL' : '/dev/null',
    GIT_CONFIG_NOSYSTEM:'1', GIT_NO_REPLACE_OBJECTS:'1',
    PYTHONUTF8:'1', PYTHONDONTWRITEBYTECODE:'1',
    KDD_PYTHON:python, KDD_PROJECT_DIR:root, KDD_BOARD_TOKEN:token,
    KDD_BOARD_FINISH_PROBES:area,
    KDD_BOARD_AGENT_ARGV:JSON.stringify([process.execPath,agent,area,scenario]),
    KDD_DECISION_VAULT_CANARY:'fixture-only',
  });
  const releaseAgent = () => fs.writeFileSync(path.join(area,'release-continuation'), '');
  const releaseOracle = () => fs.writeFileSync(path.join(area,'release'), '');
  t.after(async () => {
    releaseAgent();
    releaseOracle();
    for (const child of children) await stop(child);
    if (fs.existsSync(state)) await until(() => hasOwnedProcess(root,env), active => !active,
      'workers of this fixture to finish',45000);
    for (const {source,directory} of jsonl(path.join(area,'decision-links.jsonl'))) {
      assert.equal(path.dirname(source),path.dirname(directory));
      assert.match(path.basename(directory),/^kdd-agent-[0-9a-f]{32}$/);
      assert.match(path.basename(source),/^kdd-decision-link-[0-9a-f-]{36}\.json$/);
      if (fs.existsSync(source)) fs.unlinkSync(source);
    }
    assert.equal(fs.realpathSync(area), area);
    assert.ok(path.basename(area).startsWith('kdd-board-decision-'));
    fs.rmSync(area, {recursive:true,force:true,maxRetries:10,retryDelay:150});
  });
  const {approved_ref} = JSON.parse(execFileSync(python, ['-B',prepare,root],
    {env,encoding:'utf8',timeout:45000}));
  if (scenario === 'crash-after-answer') env.KDD_PYTHON = crashOnDurableAnswer(area,state,env);
  fs.mkdirSync(path.join(root,'.kdd-board'), {recursive:true});
  fs.writeFileSync(path.join(root,'.kdd-board/vault.env'), 'KDD_DECISION_VAULT_CANARY=fixture-only\n');
  const gitBytes = (...args:string[]) => execFileSync('git',['--no-replace-objects','-C',root,...args],
    {env,timeout:12000});
  const git = (...args:string[]) => gitBytes(...args).toString('utf8').trim();
  const head = () => git('rev-parse','refs/heads/main');
  const branch = 'refs/heads/task/TASK-001';
  const refs = () => [head(),git('rev-parse',branch),git('status','--porcelain')];
  const ready = head();
  const launches = () => jsonl(path.join(area,'decision-launches.jsonl'));
  const invocations = () => jsonl(path.join(area,'decision-invocations.jsonl'));
  const oracles = () => jsonl(path.join(area,'runs.jsonl'));
  const journal = () => fs.readFileSync(state,'utf8');

  async function open(): Promise<Board> {
    const marker = path.join(area,'port-' + children.length);
    const child = spawn(process.execPath,[server,'board',area,'normal',marker],{env,cwd:root,windowsHide:true});
    children.push(child);
    let output = '';
    let startupError: Error | undefined;
    child.on('error', error => {startupError = error;});
    child.stdout?.setEncoding('utf8').on('data', data => {output += data;});
    child.stderr?.setEncoding('utf8').on('data', data => {output += data;});
    const port = await until(() => {
      assert.equal(startupError, undefined);
      assert.equal(child.exitCode, null, output);
      return fs.existsSync(marker) ? Number(fs.readFileSync(marker,'ascii')) : 0;
    },value => value > 0,'Board port',15000);
    async function request(route:string, method='GET', body?:object, authenticated=true) {
      const response = await fetch('http://127.0.0.1:' + port + route, {
        method, headers:{'content-type':'application/json', ...(authenticated ? {authorization:'Bearer '+token} : {})},
        body:body === undefined ? undefined : JSON.stringify(body), signal:AbortSignal.timeout(25000),
      });
      return parseReply(response.status,await response.text());
    }
    async function rawResponse(body:Buffer, split?:number) {
      const stream = httpRequest({hostname:'127.0.0.1',port,path:answerPath,method:'POST',
        headers:{authorization:'Bearer '+token,'content-type':'application/json','content-length':body.length},
        signal:AbortSignal.timeout(25000)});
      stream.setNoDelay(true);
      async function upload() {
        if (split !== undefined) {
          stream.write(body.subarray(0,split));
          await delay(175);
        }
        stream.end(body.subarray(split ?? 0));
      }
      const [[response]] = await Promise.all([once(stream,'response') as Promise<[IncomingMessage]>,upload()]);
      const chunks: Buffer[] = [];
      for await (const chunk of response) chunks.push(chunk);
      return parseReply(response.statusCode ?? 0,Buffer.concat(chunks).toString('utf8'));
    }
    return {request,rawResponse,stop:() => stop(child)};
  }
  return {open,ready,approved_ref,git,gitBytes,head,branch,refs,launches,invocations,oracles,journal,releaseAgent,
    releaseOracle,crashed:() => fs.existsSync(path.join(area,'answer-persisted')),
    lockBytes:() => fs.readFileSync(path.join(root,'.git/kdd-tasks.lock'))};
}

type Project = ReturnType<typeof project>;

async function waitForState(board:Board, state:string) {
  const result = await until(() => board.request(assignment),
    reply => reply.http !== 200 || [state,'failed'].includes(reply.data?.state), state);
  assert.equal(result.http, 200, JSON.stringify(result));
  assert.equal(result.data.state, state, JSON.stringify(result));
  return result.data;
}

async function start(board:Board, p:Project) {
  const result = await board.request(assignment,'POST',{approved_ref:p.approved_ref});
  assert.equal(result.http, 202, JSON.stringify(result));
  assert.equal(result.data.approved_ref, p.approved_ref);
  assert.equal(result.data.branch_base, p.ready);
  return result.data;
}

async function pause(board:Board, p:Project) {
  const started = await start(board,p);
  const [launch] = await until(p.launches, rows => rows.length > 0,'question channel in agent packet');
  assert.equal(launch.packet.question_output?.path,'.kdd-board-question.json');
  assert.match(launch.packet.instruction,/\.kdd-board-question\.json/);
  const paused = await waitForState(board,'waiting_for_answer');
  assert.equal(paused.assignment_id, started.assignment_id);
  assert.equal(paused.branch_base, p.ready);
  assert.equal(paused.proposed_commit, null);
  assert.equal(paused.pending_decision?.question, question);
  assert.match(paused.pending_decision?.decision_id ?? '', /^[a-f0-9-]{36}$/);
  return paused;
}

function response(paused:any) {
  return {assignment_id:paused.assignment_id, branch_base:paused.branch_base,
    decision_id:paused.pending_decision.decision_id, answer};
}

function assertUntouched(p:Project, state:string, refs:string[]) {
  assert.equal(p.journal(), state);
  assert.deepEqual(p.refs(), refs);
  assert.equal(p.launches().length, 1);
  assert.equal(p.invocations().length, 1);
  assert.equal(p.oracles().length, 0);
}

test('the authorized decision queue is empty before an agent asks', async t => {
  const p = project(t);
  const board = await p.open();
  assert.equal((await board.request(queue,'GET',undefined,false)).http,401);
  const list = await board.request(queue);
  assert.equal(list.http,200,JSON.stringify(list));
  assert.deepEqual(list.data,[]);
  assert.equal(p.head(),p.ready);
  assert.equal(p.launches().length,0);
});

test('a question survives Board restart as a read-only pause of the same assignment', async t => {
  const p = project(t);
  const original = await p.open();
  const paused = await pause(original,p);
  const saved = p.journal();
  const refs = p.refs();
  assert.deepEqual(refs.slice(1),[p.ready,'']);
  assert.equal(p.git('diff','--name-only',p.ready,refs[0]),'knowledge/tasks/TASK-001.md');
  await original.stop();
  const reopened = await p.open();
  assert.deepEqual((await reopened.request(assignment)).data,paused);
  const again = await reopened.request(assignment,'POST',{approved_ref:p.approved_ref});
  assert.equal(again.http,200);
  assert.deepEqual(again.data,paused);
  const listed = await reopened.request(queue);
  assert.equal(listed.http,200);
  assert.deepEqual(listed.data,[{task_id:'TASK-001',assignment_id:paused.assignment_id,
    branch_base:p.ready,approved_ref:p.approved_ref,...paused.pending_decision}]);
  assert.equal((await reopened.request(task)).data.status,'in_progress');
  assertUntouched(p,saved,refs);
});

test('only an authenticated exact decision accepts a bounded text response', async t => {
  const p = project(t);
  const board = await p.open();
  const reply = response(await pause(board,p));
  const saved = p.journal();
  const refs = p.refs();
  assert.equal((await board.request(answerPath,'POST',reply,false)).http,401);
  for (const wrong of [{assignment_id:randomUUID()}, {decision_id:randomUUID()}, {branch_base:p.approved_ref}]) {
    const rejected = await board.request(answerPath,'POST',{...reply,...wrong});
    assert.equal(rejected.http,409,JSON.stringify(rejected));
    assert.equal(rejected.data.code,'TASK_DECISION');
  }
  for (const invalid of [{answer:'\n \t'}, {answer:'é'.repeat(1025)}, {approved_ref:p.ready},
    {executable:'fixture-must-not-start'}]) {
    assert.equal((await board.request(answerPath,'POST',{...reply,...invalid})).http,400);
  }
  assertUntouched(p,saved,refs);
});

test('an advance of either Git ref rejects a response before storing or dispatching it', async t => {
  const p = project(t);
  const board = await p.open();
  const reply = response(await pause(board,p));
  const saved = p.journal();
  const moved = p.git('commit-tree',p.git('rev-parse',p.ready+'^{tree}'),'-p',p.ready,'-m','Move the task tip');
  p.git('update-ref',p.branch,moved,p.ready);
  const taskTipMoved = p.refs();
  const staleTip = await board.request(answerPath,'POST',reply);
  assert.equal(staleTip.http,409,JSON.stringify(staleTip));
  assert.equal(staleTip.data.code,'TASK_RACE');
  assertUntouched(p,saved,taskTipMoved);
  p.git('update-ref',p.branch,p.ready,moved);
  p.git('commit','--allow-empty','-m','Move main while awaiting a clarification');
  const mainMoved = p.refs();
  const staleMain = await board.request(answerPath,'POST',reply);
  assert.equal(staleMain.http,409,JSON.stringify(staleMain));
  assert.equal(staleMain.data.code,'TASK_RACE');
  assertUntouched(p,saved,mainMoved);
});

test('an interrupted answer commit remains queryable without taking the abandoned Git lock', async t => {
  const p = project(t,'crash-after-answer');
  const board = await p.open();
  const paused = await pause(board,p);
  const reply = response(paused);
  const refs = p.refs();
  const interrupted = await board.request(answerPath,'POST',reply);
  assert.ok(interrupted.http >= 400,JSON.stringify(interrupted));
  assert.equal(p.crashed(),true,'the response was written before the coordinator stopped');
  const saved = p.journal();
  const lock = p.lockBytes();
  await board.stop();
  const reopened = await p.open();
  const replay = await reopened.request(answerPath,'POST',reply);
  assert.equal(replay.http,200,JSON.stringify(replay));
  assert.equal(replay.data.assignment_id,paused.assignment_id);
  assert.equal(replay.data.state,'failed');
  assert.equal(replay.data.error_code,'TASK_AGENT_INTERRUPTED');
  assert.deepEqual(p.lockBytes(),lock);
  assert.deepEqual((await reopened.request(queue)).data,[]);
  assertUntouched(p,saved,refs);
});

test('fragmented HTTP preserves literal UTF-8 and rejects malformed response bytes', async t => {
  const p = project(t);
  const board = await p.open();
  const paused = await pause(board,p);
  const body = Buffer.from(JSON.stringify(response(paused)),'utf8');
  const offset = body.indexOf(Buffer.from('🧪','utf8'));
  assert.ok(offset > 0);
  const damaged = Buffer.from(body);
  damaged[offset] = 0xff;
  const saved = p.journal();
  const refs = p.refs();
  const invalid = await board.rawResponse(damaged,offset+2);
  assert.equal(invalid.http,400,JSON.stringify(invalid));
  assertUntouched(p,saved,refs);
  const accepted = await board.rawResponse(body,offset+2);
  assert.ok([200,202].includes(accepted.http),JSON.stringify(accepted));
  const candidate = await waitForState(board,'proposed');
  assert.equal(candidate.assignment_id,paused.assignment_id);
  assert.equal(p.launches()[1].packet.decision.answer,answer);
  assert.equal(p.invocations().length,2);
  assert.equal(p.head(),refs[0]);
});

test('concurrent answer retries launch once and an explicit confirmation closes Git in two passes', async t => {
  const p = project(t,'held');
  const first = await p.open();
  const paused = await pause(first,p);
  const refs = p.refs();
  const second = await p.open();
  const replies = [response(paused),{...response(paused),answer:'Usa el texto «Disponible».'}];
  const competing = await Promise.all([first,second].map((board,index) => board.request(answerPath,'POST',replies[index])));
  assert.deepEqual(competing.map(result => result.http).sort(),[202,409]);
  const winner = competing.findIndex(result => result.http === 202);
  assert.equal(competing[1-winner].data.code,'TASK_DECISION');
  const reply = replies[winner];
  const receipts = await Promise.all([first,second].map(board => board.request(answerPath,'POST',reply)));
  for (const receipt of receipts) {
    assert.equal(receipt.http,202,JSON.stringify(receipt));
    assert.equal(receipt.data.assignment_id,paused.assignment_id);
    assert.equal(receipt.data.state,'working');
  }
  await until(p.launches, runs => runs.length >= 2, 'agent continuation');
  await first.stop();
  await second.stop();
  const reopened = await p.open();
  const replay = await reopened.request(answerPath,'POST',reply);
  assert.equal(replay.http,202,JSON.stringify(replay));
  assert.equal(replay.data.assignment_id,paused.assignment_id);
  const conflicting = await reopened.request(answerPath,'POST',{...reply,answer:'A different answer'});
  assert.equal(conflicting.http,409,JSON.stringify(conflicting));
  assert.equal(conflicting.data.code,'TASK_DECISION');
  assert.deepEqual(p.refs(),refs);
  assert.equal(p.oracles().length,0);
  assert.deepEqual((await reopened.request(queue)).data,[]);
  p.releaseAgent();
  const proposal = await waitForState(reopened,'proposed');
  assert.equal(proposal.assignment_id,paused.assignment_id);
  assert.match(proposal.proposed_commit,/^[a-f0-9]{40}$/);
  assert.equal(p.git('rev-parse',proposal.proposed_commit+'^1'),p.ready);
  assert.equal(p.git('diff','--name-only',p.ready,proposal.proposed_commit),'src/feature1.py');
  const launches = p.launches();
  assert.equal(launches.length,2);
  assert.equal(p.invocations().length,2);
  assert.notEqual(launches[0].directory,launches[1].directory);
  const taskBeforeStart = createHash('sha256').update(
    p.gitBytes('show',p.ready+':knowledge/tasks/TASK-001.md')).digest('hex');
  assert.deepEqual(launches.map(launch => launch.taskSnapshot),[taskBeforeStart,taskBeforeStart]);
  assert.deepEqual(launches[1].packet.decision,{decision_id:reply.decision_id,question,answer:reply.answer});
  assert.equal(launches[1].recordedBeforeLaunch,true);
  for (const key of ['assignment_id','task_id','approved_ref','branch_base','contract_sha256','touch_only','test_command']) {
    assert.deepEqual(launches[1].packet[key],launches[0].packet[key],key);
  }
  assert.equal(p.head(),refs[0]);
  const stale = await reopened.request(task+'/integration','POST',
    {assignment_id:paused.assignment_id,proposed_commit:p.ready});
  assert.equal(stale.http,409);
  assert.equal(p.head(),refs[0]);
  assert.equal(p.oracles().length,0);
  p.releaseOracle();
  const confirmation = {assignment_id:paused.assignment_id,proposed_commit:proposal.proposed_commit};
  const accepted = await reopened.request(task+'/integration','POST',confirmation);
  assert.ok([200,202].includes(accepted.http),JSON.stringify(accepted));
  const merged = accepted.data.integrated_commit;
  assert.equal(p.git('show','-s','--format=%P',merged),refs[0]+' '+proposal.proposed_commit);
  const closure = await until(() => reopened.request(task+'/acceptance'),
    current => current.http !== 200 || ['done','failed'].includes(current.data?.state),'acceptance closure',65000);
  assert.equal(closure.data.state,'done',JSON.stringify(closure));
  assert.equal(closure.data.tested_commit,merged);
  assert.equal(p.git('rev-parse','main^1'),merged);
  const artifact = await reopened.request(task+'/evidence');
  assert.equal(artifact.data.status,'available');
  const canonical = JSON.parse(p.git('show','main:'+artifact.data.artifact.path));
  assert.equal(canonical.approved_ref,p.approved_ref);
  assert.equal(canonical.tested_commit,merged);
  assert.deepEqual(canonical.acceptance.checks.map((check:any) => check.obligation).sort(),
    ['budget','dependencies','forbids','invariants','oracle-execution','signature']);
  const hashes = new Map<string,string>();
  for (const check of canonical.acceptance.checks) {
    assert.deepEqual(check.passes.map((pass:any) => pass.iteration),[1,2]);
    assert.match(check.passes[0].case_ids_sha256,/^[a-f0-9]{64}$/);
    assert.equal(check.passes[0].case_ids_sha256,check.passes[1].case_ids_sha256);
    assert.ok(check.passes.every((pass:any) => pass.executed === 1));
    hashes.set(check.obligation,check.passes[0].case_ids_sha256);
  }
  const primaryHash = hashes.get('oracle-execution');
  hashes.delete('oracle-execution');
  const policyHashes = new Set(hashes.values());
  assert.equal(policyHashes.size,1);
  assert.ok(primaryHash && !policyHashes.has(primaryHash));
  assert.deepEqual(p.oracles().map(row => row.head),Array(12).fill(merged));
  assert.deepEqual(p.oracles().map(row => row.kind).sort(),[...Array(10).fill('policy'),'primary','primary']);
  await reopened.stop();
  const last = await p.open();
  const closedAgain = await last.request(task+'/integration','POST',confirmation);
  assert.equal(closedAgain.http,200,JSON.stringify(closedAgain));
  assert.equal(closedAgain.data.acceptance.run_id,closure.data.run_id);
  assert.equal(closedAgain.data.acceptance.closed_commit,p.head());
  const answerAgain = await last.request(answerPath,'POST',reply);
  assert.equal(answerAgain.http,200,JSON.stringify(answerAgain));
  assert.equal(answerAgain.data.assignment_id,paused.assignment_id);
  assert.equal(p.git('rev-list','--count','--first-parent',p.ready+'..main'),'3');
  assert.equal(p.launches().length,2);
  assert.equal(p.invocations().length,2);
  assert.equal(p.oracles().length,12);
  assert.equal(p.git('status','--porcelain'),'');
});

for (const scenario of ['extra-field','with-edits','oversized-file','oversized-question','duplicate-key','linked']) {
  test('an invalid question ('+scenario+') leaves no pending decision or proposal', async t => {
    const p = project(t,scenario);
    const board = await p.open();
    await start(board,p);
    const failed = await waitForState(board,'failed');
    assert.ok(['TASK_DECISION','TASK_PERIMETER'].includes(failed.error_code),JSON.stringify(failed));
    assert.equal(failed.proposed_commit,null);
    assert.equal(failed.pending_decision,undefined);
    assert.deepEqual(p.refs().slice(1),[p.ready,'']);
    assert.equal(p.git('diff','--name-only',p.ready,p.head()),'knowledge/tasks/TASK-001.md');
    assert.deepEqual((await board.request(queue)).data,[]);
    assert.equal(p.launches().length,1);
    assert.equal(p.invocations().length,1);
    assert.equal(p.oracles().length,0);
  });
}

test('one clarification cannot be turned into another approval or another question', async t => {
  const p = project(t,'second-question');
  const board = await p.open();
  const paused = await pause(board,p);
  const refs = p.refs();
  const retry = await board.request(answerPath,'POST',response(paused));
  assert.ok([200,202].includes(retry.http),JSON.stringify(retry));
  const failed = await waitForState(board,'failed');
  assert.ok(['TASK_DECISION','TASK_PERIMETER'].includes(failed.error_code),JSON.stringify(failed));
  assert.equal(failed.assignment_id,paused.assignment_id);
  assert.equal(failed.proposed_commit,null);
  assert.deepEqual((await board.request(queue)).data,[]);
  assert.equal(p.invocations().length,2);
  assert.equal(p.oracles().length,0);
  assert.deepEqual(p.refs(),refs);
});

function boardView(board:Board, script:string) {
  const nodes = new Map<string,any>();
  function node(id:string) {
    if (!nodes.has(id)) nodes.set(id,{
      innerHTML:'',textContent:'',value:'',hidden:false,disabled:false,dataset:{},style:{},
      classList:{add(){},remove(){}},closest(){return this;},insertAdjacentHTML(){},
      events:new Map(), addEventListener(type:string, listener:()=>void){this.events.set(type,listener);},
      setAttribute(){},querySelectorAll(){return [];},
    });
    return nodes.get(id);
  }
  const context = vm.createContext({
    document:{getElementById:node,activeElement:null,querySelectorAll:()=>[]},console,URLSearchParams,Headers,
  });
  context.window = context;
  vm.runInContext(script,context);
  async function api(route:string, options?:{method?:string;body?:string}) {
    const reply = await board.request(route, options?.method, options?.body ? JSON.parse(options.body) : undefined);
    if (reply.http >= 400) throw new Error(JSON.stringify(reply));
    return reply.data;
  }
  return {node,configure:() => context.KddGitBoard.configure(api),
    render:(taskData:any) => context.KddGitBoard.render(taskData,api,async()=>{})};
}

test('Board renders the question as text and resumes only from the separate answer action', async t => {
  const p = project(t,'held');
  const board = await p.open();
  const page = await board.request('/');
  assert.equal(page.http,200);
  assert.match(page.data,/id="git-board-pending-decisions"/);
  assert.match(page.data,/id="git-board-pending-decisions-list"/);
  assert.match(page.data,/<script\b[^>]*\bsrc=["'](?:\.\/|\/)?git-board\.js["']/i);
  const script = await board.request('/git-board.js');
  assert.equal(script.http,200);
  const render = boardView(board,script.data);
  await render.configure();
  const list = render.node('git-board-pending-decisions');
  const listed = render.node('git-board-pending-decisions-list');
  assert.doesNotMatch(listed.innerHTML+' '+listed.textContent,/TASK-001/);
  const paused = await pause(board,p);
  await render.configure();
  assert.equal(list.hidden,false);
  assert.match(listed.innerHTML+' '+listed.textContent,/TASK-001/);
  assert.match(listed.innerHTML+' '+listed.textContent,/Disponible/);
  assert.doesNotMatch(listed.innerHTML,/<em>Disponible<\/em>/);
  await render.render((await board.request(task)).data);
  const content = render.node('workspace-container').innerHTML;
  if (!/&lt;em&gt;Disponible&lt;\/em&gt; &amp; en espera/.test(content)) {
    assert.match(content,/id="git-agent-decision-question"/);
    assert.equal(render.node('git-agent-decision-question').textContent,question);
  }
  assert.doesNotMatch(content,/<em>Disponible<\/em>|id="git-agent-assignment-confirm"/);
  assert.match(content,/id="git-agent-decision-answer"/);
  assert.match(content,/id="git-agent-decision-submit"/);
  assert.equal(p.launches().length,1);
  render.node('git-agent-decision-answer').value = answer;
  const submit = render.node('git-agent-decision-submit');
  const click = submit.onclick ?? submit.events.get('click');
  assert.equal(typeof click,'function');
  await click.call(submit,{preventDefault(){}});
  await until(p.launches,runs => runs.length >= 2,'answer through Board');
  p.releaseAgent();
  const proposal = await waitForState(board,'proposed');
  assert.equal(proposal.assignment_id,paused.assignment_id);
  assert.equal(p.launches().length,2);
  assert.equal(p.invocations().length,2);
  assert.equal(p.launches()[1].packet.decision.answer,answer);
  assert.equal(p.oracles().length,0);
});
