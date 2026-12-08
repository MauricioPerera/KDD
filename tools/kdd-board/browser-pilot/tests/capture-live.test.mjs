import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {once} from 'node:events';
import fs from 'node:fs/promises';
import path from 'node:path';
import {after, before, test} from 'node:test';
import {chromium} from 'playwright-core';
import {projectFixture, tempOutsideGit} from '../../tests/project-fixture.ts';

const token = 'synthetic-board-capture-viewer';
const caseId = 'tests/handoff.e2e.ts::ready%20candidate%20requires%20human%20approval';
const screenshot = 'review-handoff.png';
const endpoint = '/api/board/evidence/browser-pilot';
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const json = bytes => JSON.parse(bytes.toString('utf8'));
const local = Object.fromEntries(Object.entries(process.env).filter(([name]) => !name.startsWith('GIT_')));
Object.assign(local, {GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: process.platform === 'win32' ? 'NUL' : '/dev/null'});

let root, bundle, bundleRoot, server, browser, origin, firstRaw, first;
async function selectReceipt(bytes) {
  await fs.writeFile(path.join(bundle, 'receipt.json'), bytes);
  process.env.KDD_BOARD_BROWSER_EVIDENCE_PIN = json(bytes).checkout + ':' + sha256(bytes);
}

before(async () => {
  bundleRoot = process.env.KDD_CAPTURE_RUNS_DIR;
  assert.ok(bundleRoot && path.isAbsolute(bundleRoot), 'Provide two fresh runs in cold and warm directories');
  root = tempOutsideGit('kdd-board-capture-live-');
  bundle = path.join(root, 'bundle');
  await fs.cp(path.join(bundleRoot, 'cold'), bundle, {recursive: true});
  firstRaw = await fs.readFile(path.join(bundle, 'receipt.json'));
  first = json(firstRaw);
  const repository = path.join(root, 'project');
  await fs.mkdir(repository);
  projectFixture(repository);
  execFileSync('git', ['init', '-q', '-b', 'main'], {cwd: repository, env: local});
  execFileSync('git', ['-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
    '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-qm', 'Viewer fixture'],
  {cwd: repository, env: local});
  Object.assign(process.env, {KDD_PROJECT_DIR: repository, KDD_BOARD_BROWSER_EVIDENCE_DIR: bundle});
  await selectReceipt(firstRaw);
  const {createServer} = await import('../../src/server.ts');
  server = createServer(token);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  origin = 'http://127.0.0.1:' + server.address().port;
  browser = await chromium.launch();
  assert.equal(browser.version(), first.runtime.browser_version);
});

after(async () => {
  await browser?.close();
  if (server) await new Promise(resolve => server.close(resolve));
  if (root) await fs.rm(root, {force: true, recursive: true, maxRetries: 12, retryDelay: 125});
});

async function verifyBundle(directory) {
  const receipt = json(await fs.readFile(path.join(directory, 'receipt.json')));
  assert.equal(receipt.checkout, execFileSync('git', ['rev-parse', 'HEAD'], {env: local, encoding: 'utf8'}).trim());
  const report = await fs.readFile(path.join(directory, 'report.json'));
  assert.equal(sha256(report), receipt.report_sha256);
  const {run} = json(report);
  assert.equal(run.id, receipt.run_id);
  assert.ok(receipt.behavior_evidence, 'The passing Chromium run must publish capture evidence');
  assert.equal(receipt.behavior_evidence.schema_version, 1);
  assert.equal(receipt.behavior_evidence.captures.length, 1);
  const [capture] = receipt.behavior_evidence.captures;
  const png = await fs.readFile(path.join(directory, screenshot));
  assert.deepEqual(capture, {checkout: receipt.checkout, case_id: caseId, run_id: run.id,
    sha256: sha256(png), size: png.length, media_type: 'image/png', file: screenshot});
  const [attempt] = run.results.find(result => result.testId === caseId).attempts;
  const [attachment] = attempt.artifacts;
  assert.equal(attempt.artifacts.length, 1);
  assert.equal(attachment.sha256, capture.sha256);
  assert.equal(attachment.size, capture.size);
  assert.equal(attachment.mediaType, capture.media_type);
  const captureStep = attempt.steps.find(step => step.api === 'app.screenshot'
    && step.label === 'review-handoff');
  assert.equal(captureStep.status, 'passed');
  assert.deepEqual(captureStep.artifacts, [attachment.id]);
  assert.deepEqual(attachment.producer, {kind: 'step', stepId: captureStep.id});
  return {capture, png};
}

const request = () => fetch(origin + endpoint, {headers: {Authorization: 'Bearer ' + token}});

async function expectInvalid() {
  const response = await request();
  assert.equal(response.status, 409);
  const body = await response.json();
  assert.equal(body.code, 'BROWSER_EVIDENCE_INVALID');
  assert.ok(!Object.hasOwn(body, 'cases'));
}

test('shows the exact receipt attachment and decodes it in the real Chromium evidence panel', {timeout: 40000}, async t => {
  const {capture, png} = await verifyBundle(bundle);
  assert.equal((await fetch(origin + endpoint)).status, 401);
  const response = await request();
  assert.equal(response.status, 200);
  const view = await response.json();
  assert.equal(view.checkout, capture.checkout);
  assert.equal(view.run_id, capture.run_id);
  assert.equal(view.receipt_sha256, sha256(firstRaw));
  const row = view.cases.find(item => item.id === caseId);
  assert.equal(row.artifacts.length, 1);
  const [{png_base64: payload, ...identified}] = row.artifacts;
  assert.deepEqual(identified, capture);
  assert.equal(sha256(Buffer.from(payload, 'base64')), sha256(png));
  assert.equal(view.cases.find(item => item.id !== caseId).artifacts.length, 0);
  const page = await browser.newPage();
  t.after(() => page.close());
  await page.goto(origin + '/#token=' + token);
  await page.getByRole('button', {name: 'Evidencia Chromium', exact: true}).click({timeout: 10000});
  const panel = page.getByRole('region', {name: 'Evidencia Chromium'});
  const caseRow = panel.getByRole('row').filter({hasText: caseId});
  const image = caseRow.getByRole('img', {name: 'Captura del caso'});
  await image.waitFor({timeout: 10000});
  assert.ok(await image.evaluate(async element => {
    await element.decode();
    return element.naturalWidth > 0 && element.naturalHeight > 0;
  }));
  const imageSource = await image.getAttribute('src');
  const prefix = 'data:image/png;base64,';
  assert.ok(imageSource?.startsWith(prefix));
  assert.equal(sha256(Buffer.from(imageSource.slice(prefix.length), 'base64')), capture.sha256);
  await caseRow.getByText(capture.sha256, {exact: true}).waitFor({timeout: 8000});
  const tested = panel.locator('dt:text-is("Commit probado") + dd');
  await tested.getByText(capture.checkout, {exact: true}).waitFor({timeout: 8000});
  await panel.getByText(capture.run_id, {exact: true}).waitFor({timeout: 8000});
});

test('rejects another real Chromium run image with the first receipt and pin unchanged', {timeout: 40000}, async t => {
  const original = await verifyBundle(bundle);
  const other = await verifyBundle(path.join(bundleRoot, 'warm'));
  assert.equal(other.capture.checkout, original.capture.checkout);
  assert.equal(other.capture.case_id, original.capture.case_id);
  assert.notEqual(other.capture.run_id, original.capture.run_id);
  assert.notEqual(other.capture.sha256, original.capture.sha256);
  const image = path.join(bundle, screenshot);
  t.after(() => fs.writeFile(image, original.png));
  await fs.writeFile(image, other.png);
  await expectInvalid();
  assert.deepEqual(await fs.readFile(path.join(bundle, 'receipt.json')), firstRaw);
});

test('rejects a hardlinked PNG even when its bytes match the report and receipt', {timeout: 40000}, async t => {
  await verifyBundle(bundle);
  const alias = path.join(root, 'image-hardlink.png');
  await fs.link(path.join(bundle, screenshot), alias);
  t.after(() => fs.unlink(alias));
  await expectInvalid();
});

test('rejects mismatched case, checkout and run even when the receipt has the expected external pin', {timeout: 40000}, async t => {
  const {capture} = await verifyBundle(bundle);
  const otherReceipt = json(await fs.readFile(path.join(bundleRoot, 'warm/receipt.json')));
  for (const [key, value] of Object.entries({
    case_id: first.ids.find(id => id !== capture.case_id),
    checkout: execFileSync('git', ['rev-parse', 'HEAD^'], {env: local, encoding: 'utf8'}).trim(),
    run_id: otherReceipt.run_id,
  })) {
    assert.ok(value && value !== capture[key], key);
    const next = structuredClone(first);
    next.behavior_evidence.captures[0][key] = value;
    await t.test(key, async scope => {
      scope.after(() => selectReceipt(firstRaw));
      await selectReceipt(Buffer.from(JSON.stringify(next)));
      await expectInvalid();
    });
  }
});

test('rejects another run image when its hash is pinned but the original report still attests the first image', {timeout: 40000}, async t => {
  const original = await verifyBundle(bundle);
  const other = await verifyBundle(path.join(bundleRoot, 'warm'));
  assert.notEqual(other.capture.sha256, original.capture.sha256);
  const image = path.join(bundle, screenshot);
  t.after(async () => {
    await fs.writeFile(image, original.png);
    await selectReceipt(firstRaw);
  });
  const next = structuredClone(first);
  Object.assign(next.behavior_evidence.captures[0], {sha256: other.capture.sha256, size: other.capture.size});
  await fs.writeFile(image, other.png);
  await selectReceipt(Buffer.from(JSON.stringify(next)));
  await expectInvalid();
});

test('rejects an otherwise coherent report attributing the real screenshot to another step', {timeout: 40000}, async t => {
  const {capture} = await verifyBundle(bundle);
  const reportPath = path.join(bundle, 'report.json');
  const original = await fs.readFile(reportPath);
  const report = json(original);
  const [attempt] = report.run.results.find(result => result.testId === capture.case_id).attempts;
  const shot = attempt.steps.find(step => step.api === 'app.screenshot' && step.label === 'review-handoff');
  const previous = attempt.steps[shot.index - 1];
  assert.deepEqual(previous.artifacts, []);
  previous.artifacts = shot.artifacts;
  attempt.artifacts[0].producer.stepId = previous.id;
  shot.artifacts = [];
  const reportBytes = Buffer.from(JSON.stringify(report));
  t.after(async () => {
    await fs.writeFile(reportPath, original);
    await selectReceipt(firstRaw);
  });
  await fs.writeFile(reportPath, reportBytes);
  await selectReceipt(Buffer.from(JSON.stringify({...first, report_sha256: sha256(reportBytes)})));
  await expectInvalid();
});
