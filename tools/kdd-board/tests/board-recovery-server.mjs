import childProcess from 'node:child_process';
import {syncBuiltinESMExports} from 'node:module';
import {PassThrough} from 'node:stream';
import {promisify} from 'node:util';
import {fileURLToPath} from 'node:url';

const execFile = childProcess.execFile;
const execute = promisify(execFile);
const spawn = childProcess.spawn;
const witness = fileURLToPath(new URL('../../../tests/fixtures/board_recovery_project.py', import.meta.url));

function isFinish(args) {
  return Array.isArray(args) && args.includes('finish') && args.includes('--verify-acceptance');
}

function observe(child, args) {
  if (isFinish(args) && child.pid) {
    const identity = childProcess.execFileSync(process.env.KDD_PYTHON, ['-B', witness, '--birth', String(child.pid)],
      {encoding: 'utf8', timeout: 10_000});
    process.send?.({kind: 'worker', pid: child.pid, birth: JSON.parse(identity)});
  }
  return child;
}

function deferDispatch(args) {
  if (process.env.KDD_TEST_HOLD_FINISH !== '1' || !isFinish(args)) return;
  process.send?.({kind: 'dispatch-held'});
  // Hold dispatch at the process boundary. No coordinator or application result is fabricated.
  const child = new childProcess.ChildProcess();
  child.stdin = new PassThrough();
  child.stdout = new PassThrough();
  child.stderr = new PassThrough();
  child.stdio = [child.stdin, child.stdout, child.stderr];
  return child;
}

childProcess.execFile = (file, args, ...rest) =>
  deferDispatch(args) ?? observe(execFile(file, args, ...rest), args);
Object.defineProperty(childProcess.execFile, promisify.custom, {value: (file, args, ...rest) => {
  const child = deferDispatch(args);
  if (child) return Object.assign(new Promise(() => {}), {child});
  const result = execute(file, args, ...rest);
  observe(result.child, args);
  return result;
}});
childProcess.spawn = (file, args, ...rest) =>
  deferDispatch(args) ?? observe(spawn(file, args, ...rest), args);
syncBuiltinESMExports();

const {createServer} = await import('../src/server.ts');
const server = createServer(process.env.KDD_BOARD_TOKEN);
server.listen(0, '127.0.0.1', () => process.send?.({kind: 'listening', port: server.address().port}));
process.on('message', command => {
  if (command === 'close-listener') {
    server.close(() => process.send?.({kind: 'listener-closed'}));
    server.closeAllConnections();
  }
});
process.on('disconnect', () => process.exit(0));
