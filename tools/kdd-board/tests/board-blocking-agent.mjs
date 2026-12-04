import assert from 'node:assert/strict';
import {createHash, randomUUID} from 'node:crypto';
import {appendFileSync, existsSync, linkSync, readFileSync, writeFileSync} from 'node:fs';
import {dirname, join} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';

const [area, scenario, ...invocation] = process.argv.slice(2);
const directory = process.cwd();
appendFileSync(join(area,'decision-invocations.jsonl'),JSON.stringify({pid:process.pid,directory})+'\n');
assert.ok(invocation.includes('--ephemeral'));
assert.equal(invocation[invocation.indexOf('--sandbox') + 1], 'workspace-write');
assert.equal(process.env.KDD_BOARD_TOKEN, undefined);
assert.equal(process.env.KDD_DECISION_VAULT_CANARY, undefined);
assert.equal(existsSync('.git'), false);
assert.equal(existsSync('.kdd-board/vault.env'), false);

let envelope = '';
for await (const part of process.stdin) envelope += part;
const packet = JSON.parse(envelope);
assert.equal(createHash('sha256').update(readFileSync(packet.contract_path)).digest('hex'),
  packet.contract_sha256);
const question = '¿Qué significa <em>Disponible</em> & en espera?';
const product = 'def f1(value):\n    if value < 0:\n        raise ValueError("negative")\n    return value * 10\n';
const taskSnapshot = createHash('sha256').update(readFileSync('knowledge/tasks/TASK-001.md')).digest('hex');
let recordedBeforeLaunch = false;
if (packet.decision) {
  const current = JSON.parse(readFileSync(join(area, 'project/.git/kdd-board-assignments/TASK-001.json'), 'utf8'));
  function hasDecision(value) {
    if (!value || typeof value !== 'object') return false;
    if (value.decision_id === packet.decision.decision_id && value.answer === packet.decision.answer) return true;
    return Object.values(value).some(hasDecision);
  }
  recordedBeforeLaunch = hasDecision(current);
  assert.ok(recordedBeforeLaunch, 'Expected the operator answer to be persisted before continuing');
  assert.equal(packet.decision.question, question);
}
appendFileSync(join(area, 'decision-launches.jsonl'),
  JSON.stringify({packet,directory,recordedBeforeLaunch,taskSnapshot}) + '\n');

if (!packet.decision) {
  if (!packet.question_output) process.exit(0);
  assert.deepEqual(packet.question_output,{path:'.kdd-board-question.json',schema_version:1,
    max_bytes:4096,max_question_bytes:1024});
  assert.match(packet.instruction,/\.kdd-board-question\.json/);
  const response = {schema_version:1, question};
  if (scenario === 'extra-field') response.approved_ref = packet.branch_base;
  if (scenario === 'oversized-question') response.question = 'é'.repeat(513);
  if (scenario === 'linked') {
    const source = join(dirname(directory),'kdd-decision-link-'+randomUUID()+'.json');
    appendFileSync(join(area,'decision-links.jsonl'),JSON.stringify({source,directory})+'\n');
    writeFileSync(source,JSON.stringify(response),{flag:'wx'});
    linkSync(source,'.kdd-board-question.json');
  } else {
    const encoded = JSON.stringify(response);
    const content = scenario === 'duplicate-key' ? '{"question":"another question",'+encoded.slice(1)
      : scenario === 'oversized-file' ? encoded+' '.repeat(4096) : encoded;
    writeFileSync('.kdd-board-question.json',content);
  }
  if (scenario === 'with-edits') writeFileSync('src/feature1.py', product);
} else {
  assert.equal(packet.question_output,undefined);
  assert.ok(!packet.instruction.includes(packet.decision.answer));
  if (scenario === 'second-question') {
    writeFileSync('.kdd-board-question.json',JSON.stringify({schema_version:1,question:'¿Otra aclaración?'}));
    process.exit(0);
  }
  if (scenario === 'held') {
    const until = Date.now() + 40000;
    while (!existsSync(join(area, 'release-continuation'))) {
      assert.ok(Date.now() < until, 'The continuation was not released');
      await delay(45);
    }
  }
  writeFileSync('src/feature1.py', product);
}
