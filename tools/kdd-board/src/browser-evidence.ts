import assert from 'node:assert/strict';
import {execFile} from 'node:child_process';
import {createHash} from 'node:crypto';
import {constants, type BigIntStats} from 'node:fs';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {promisify} from 'node:util';
import {BoardGitError} from './git-task-store.ts';

const execute = promisify(execFile);
const boardRepo = fileURLToPath(new URL('../../..', import.meta.url));
const verifier = fileURLToPath(new URL('../browser-pilot/run.mjs', import.meta.url));
const pinFormat = /^([a-f0-9]{40}):([a-f0-9]{64})$/;
const commitFormat = /^[a-f0-9]{40}$/;
const maxBytes = 4 * 1024 * 1024;
const maxCaptureBytes = 1024 * 1024;
const pngHeader = Buffer.from('89504e470d0a1a0a','hex');
const digest = (bytes: Buffer) => createHash('sha256').update(bytes).digest('hex');

function sameFile(a: BigIntStats, b: BigIntStats) {
  return a.dev === b.dev && a.ino === b.ino && a.size === b.size &&
    a.mtimeNs === b.mtimeNs && a.ctimeNs === b.ctimeNs;
}

async function directoryChain(directory: string) {
  const {root} = path.parse(directory);
  const parts = directory.slice(root.length).split(path.sep).filter(Boolean);
  const prefixes = [root];
  for (const part of parts) prefixes.push(path.join(prefixes[prefixes.length - 1], part));
  const snapshots = [];
  for (const prefix of prefixes) {
    const info = await fs.lstat(prefix, {bigint: true});
    assert.ok(info.isDirectory() && !info.isSymbolicLink());
    snapshots.push(info);
  }
  return snapshots;
}

function sameDirectoryChain(left: BigIntStats[], right: BigIntStats[]) {
  return left.length === right.length && left.every((info, index) =>
    info.ino !== 0n && info.ino === right[index].ino && info.dev === right[index].dev);
}

async function inspectDirectory(direct: string) {
  if (process.platform === 'win32') assert.match(direct, /^[A-Za-z]:\\/);
  const chain = await directoryChain(direct);
  const canonical = await fs.realpath(direct);
  if (path.relative(direct, canonical)) {
    assert.equal(process.platform, 'win32');
    assert.equal(path.relative(path.parse(direct).root, path.parse(canonical).root), '');
    // Win32 can expand a real 8.3 name without traversing a link.
    assert.ok(sameDirectoryChain(chain, await directoryChain(canonical)));
  }
  return {canonical, chain, leaf: chain[chain.length - 1]};
}

function isRegularEvidenceFile(info: BigIntStats) {
  return info.isFile() && info.nlink === 1n;
}

async function readRegular(file: string, limit = maxBytes): Promise<Buffer> {
  const before = await fs.lstat(file, {bigint: true});
  assert.ok(isRegularEvidenceFile(before) && before.size <= BigInt(limit));
  const flags = constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0) | (constants.O_NONBLOCK ?? 0);
  const handle = await fs.open(file, flags);
  try {
    const opened = await handle.stat({bigint: true});
    assert.ok(isRegularEvidenceFile(opened) && sameFile(opened, before));
    const bytes = Buffer.alloc(Number(opened.size));
    const read = await handle.read(bytes, 0, bytes.length, 0);
    assert.equal(read.bytesRead, bytes.length);
    const final = await handle.stat({bigint: true});
    const named = await fs.lstat(file, {bigint: true});
    assert.ok(isRegularEvidenceFile(final) && sameFile(opened, final));
    assert.ok(isRegularEvidenceFile(named) && sameFile(final, named));
    return bytes;
  } finally {
    await handle.close();
  }
}

function localOptions() {
  const allowed = /^(PATH|PATHEXT|HOME|USERPROFILE|SYSTEMROOT|WINDIR|SYSTEMDRIVE|COMSPEC|LOCALAPPDATA|APPDATA|TMP|TEMP|TMPDIR|LANG|LC_ALL)$/i;
  const env = Object.fromEntries(Object.entries(process.env).filter(([name])=>allowed.test(name)));
  return {cwd:boardRepo, timeout:10000, maxBuffer:65536, windowsHide:true, env:{...env,
    GIT_NO_REPLACE_OBJECTS:'1', GIT_NO_LAZY_FETCH:'1', GIT_OPTIONAL_LOCKS:'0', GIT_TERMINAL_PROMPT:'0',
    GIT_CONFIG_NOSYSTEM:'1', GIT_CONFIG_GLOBAL:process.platform==='win32'?'NUL':'/dev/null'}};
}

async function verifyCommitPair(checkout: string, approved: unknown) {
  assert.ok(typeof approved === 'string' && commitFormat.test(approved));
  const options = localOptions();
  const objects = await Promise.all([checkout, approved].map(ref=>
    execute('git',['cat-file','-t',ref],options)));
  for (const {stdout} of objects) assert.equal(stdout.trim(),'commit');
  await execute('git',['merge-base','--is-ancestor',approved,checkout],options);
}

async function verifyReport(bytes: Buffer, exitCode: number) {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(),'kdd-board-evidence-'));
  try {
    const file = path.join(directory,'report.json');
    await fs.writeFile(file,bytes,{flag:'wx',mode:0o600});
    const {stdout} = await execute(process.execPath,
      [verifier,'--verify-report','--report',file,'--exit-code',String(exitCode)],localOptions());
    const result = JSON.parse(stdout);
    assert.equal(result.ok,true);
    assert.ok((await readRegular(file)).equals(bytes));
    return result;
  } finally {
    await fs.rm(directory,{force:true,recursive:true,maxRetries:4,retryDelay:100});
  }
}

type Capture = {case_id:string; sha256:string; size:number};

async function projectCapture(directory: string, receipt: any, verified: Capture | undefined) {
  if (!verified) {
    assert.ok(!Object.hasOwn(receipt,'behavior_evidence'));
    return null;
  }
  const capture = {checkout:receipt.checkout, case_id:verified.case_id, run_id:receipt.run_id,
    sha256:verified.sha256, size:verified.size, media_type:'image/png', file:'review-handoff.png'};
  assert.deepEqual(receipt.behavior_evidence,{schema_version:1,captures:[capture]});
  const bytes = await readRegular(path.join(directory,capture.file),maxCaptureBytes);
  assert.equal(bytes.length,capture.size);
  assert.ok(bytes.subarray(0,pngHeader.length).equals(pngHeader));
  assert.equal(digest(bytes),capture.sha256);
  return {...capture,png_base64:bytes.toString('base64')};
}

function projectCase(result: any, capture: Awaited<ReturnType<typeof projectCapture>>) {
  const attempt = result.attempts[0];
  return {id:result.testId,status:result.status,attempt:attempt.index,
    duration_ms:attempt.durationMs,artifacts:capture?.case_id === result.testId ? [capture] : []};
}

async function readBrowserEvidence(directory: string, pin: string) {
  const parts = pin.match(pinFormat);
  assert.ok(parts && path.isAbsolute(directory));
  const [,checkout,receiptHash] = parts;
  const direct = path.resolve(directory);
  const before = await inspectDirectory(direct);
  const receiptBytes = await readRegular(path.join(before.canonical,'receipt.json'));
  assert.equal(digest(receiptBytes),receiptHash);
  const receipt = JSON.parse(receiptBytes.toString('utf8'));
  assert.equal(receipt.checkout,checkout);
  assert.equal(receipt.exit_code,0);
  const bytes = await readRegular(path.join(before.canonical,'report.json'));
  const reportHash = digest(bytes);
  assert.equal(reportHash,receipt.report_sha256);
  await verifyCommitPair(checkout,receipt.approved_ref);
  const verified = await verifyReport(bytes,receipt.exit_code);
  assert.equal(receipt.run_id,verified.run_id);
  assert.deepEqual(receipt.ids,verified.ids);
  const capture = await projectCapture(before.canonical,receipt,verified.capture);
  const after = await inspectDirectory(direct);
  assert.equal(path.relative(before.canonical, after.canonical), '');
  assert.ok(sameDirectoryChain(before.chain, after.chain) && sameFile(before.leaf, after.leaf));
  const {run} = JSON.parse(bytes.toString('utf8'));
  return {status:'available',source:'local_bundle',checkout,approved_ref:receipt.approved_ref,
    run_id:verified.run_id,receipt_sha256:receiptHash,report_sha256:reportHash,
    cases:run.results.map((result: any) => projectCase(result,capture))};
}

export async function browserEvidence() {
  const directory = process.env.KDD_BOARD_BROWSER_EVIDENCE_DIR;
  const pin = process.env.KDD_BOARD_BROWSER_EVIDENCE_PIN;
  if (!directory && !pin) return {status:'unavailable'};
  try {
    assert.ok(directory && pin);
    return await readBrowserEvidence(directory,pin);
  } catch {
    throw new BoardGitError('No se pudo cotejar la evidencia de Chromium.',409,'BROWSER_EVIDENCE_INVALID');
  }
}
