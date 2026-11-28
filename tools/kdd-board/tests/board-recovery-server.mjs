import childProcess from 'node:child_process';
import {syncBuiltinESMExports} from 'node:module';
import {promisify} from 'node:util';

const execFile = childProcess.execFile;
const execute = promisify(execFile);
const spawn = childProcess.spawn;

function observe(child, args) {
  if (Array.isArray(args) && args.includes('finish') && args.includes('--verify-acceptance')) {
    process.send?.({kind: 'worker', pid: child.pid});
  }
  return child;
}

// Report the actual coordinator PID without altering its arguments or result.
childProcess.execFile = (file, args, ...rest) => observe(execFile(file, args, ...rest), args);
Object.defineProperty(childProcess.execFile, promisify.custom, {value: (file, args, ...rest) => {
  const result = execute(file, args, ...rest);
  observe(result.child, args);
  return result;
}});
childProcess.spawn = (file, args, ...rest) => observe(spawn(file, args, ...rest), args);
syncBuiltinESMExports();

const {createServer} = await import('../src/server.ts');
const server = createServer(process.env.KDD_BOARD_TOKEN);
server.listen(0, '127.0.0.1', () => {
  process.send?.({kind: 'listening', port: server.address().port});
});
process.on('message', command => {
  if (command === 'close-listener') {
    server.close(() => process.send?.({kind: 'listener-closed'}));
    server.closeAllConnections();
  }
});
process.on('disconnect', () => process.exit(0));
