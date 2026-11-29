import assert from 'node:assert/strict';
import childProcess from 'node:child_process';
import { createHash } from 'node:crypto';
import { once } from 'node:events';
import { appendFileSync, existsSync, mkdirSync, readFileSync, realpathSync, unlinkSync, writeFileSync } from 'node:fs';
import { syncBuiltinESMExports } from 'node:module';
import { join } from 'node:path';
import { promisify } from 'node:util';
import { setTimeout as delay } from 'node:timers/promises';

async function agent(area, behavior, launch) {
  assert.ok(launch.includes('exec'));
  assert.ok(launch.includes('--ephemeral'));
  assert.ok(launch.includes('--skip-git-repo-check'));
  assert.equal(launch[launch.indexOf('--sandbox') + 1], 'workspace-write');
  assert.equal(process.env.KDD_BOARD_TOKEN, undefined);
  assert.equal(process.env.KDD_EPHEMERAL_VAULT_CANARY, undefined);
  let text = '';
  for await (const part of process.stdin) text += part;
  assert.ok(!text.includes('fixture-only'));
  const packet = JSON.parse(text);
  assert.equal(packet.schema_version, 1);
  const contract = readFileSync(packet.contract_path);
  assert.equal(createHash('sha256').update(contract).digest('hex'), packet.contract_sha256);
  assert.ok(packet.touch_only.includes('src/feature1.py'));
  assert.match(packet.test_command, /unittest/);
  const checkout = realpathSync(process.cwd());
  assert.equal(existsSync(join(checkout, '.git')), false);
  assert.equal(existsSync(join(checkout, '.kdd-board/vault.env')), false);
  appendFileSync(join(area, 'agent.jsonl'), JSON.stringify({packet, checkout, pid:process.pid}) + '\n');
  if (behavior === 'held') {
    const deadline = Date.now() + 25000;
    while (!existsSync(join(area, 'release-agent'))) {
      assert.ok(Date.now() < deadline, 'Agent fixture was not released');
      await delay(35);
    }
  }
  if (behavior === 'interrupted') {
    process.exitCode = 7;
    return;
  }
  if (behavior === 'directory') {
    unlinkSync('src/feature1.py');
    mkdirSync('src/feature1.py');
    return;
  }
  if (behavior === 'empty') return;
  writeFileSync('src/feature1.py',
    'def f1(value):\n    if value < 0:\n        raise ValueError("negative")\n    return value * 10\n');
  if (behavior === 'oracle') appendFileSync('tests/test_feature1.py', '\n# Outside the task perimeter.\n');
}

function pauseBeforeAcceptance(checkpoint) {
  const original = childProcess.execFile;
  const execute = original[promisify.custom];
  function observed(...args) { return original(...args); }
  observed[promisify.custom] = (binary, args, options) => {
    if (args.some(arg => /[\\/]scripts[\\/]tasks\.py$/.test(arg)) &&
        args.includes('board-acceptance') && args.includes('submit')) {
      writeFileSync(checkpoint, 'entering canonical acceptance\n');
      return new Promise(() => {});
    }
    return execute(binary, args, options);
  };
  childProcess.execFile = observed;
  syncBuiltinESMExports();
}

async function board(area, behavior, ready) {
  if (behavior === 'pause') pauseBeforeAcceptance(join(area, 'acceptance-entry'));
  const { createServer } = await import('../src/server.ts');
  const server = createServer(process.env.KDD_BOARD_TOKEN);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  writeFileSync(ready, String(server.address().port));
}

const [role, area, behavior, ...args] = process.argv.slice(2);
if (role === 'agent') await agent(area, behavior, args);
else if (role === 'board') await board(area, behavior, args[0]);
else throw new Error('Unknown fixture role');
