import { createHash } from 'node:crypto';
import { Script } from 'node:vm';
import { openSync, readSync, writeSync, closeSync } from 'node:fs';

const fd = openSync(process.argv[2], 'r+');
try {
  const prefix = Buffer.alloc(16);
  readSync(fd, prefix, 0, prefix.length, 0);
  const headerSize = prefix.readUInt32LE(4);
  const headerLength = prefix.readUInt32LE(12);
  const headerBuffer = Buffer.alloc(headerSize);
  readSync(fd, headerBuffer, 0, headerSize, 8);
  const header = JSON.parse(headerBuffer.subarray(8, 8 + headerLength).toString());
  const files = header.files['.vite'].files.build.files;
  const filename = 'early-bootstrap-916-d7f9461fabeceed4.js';
  const entry = files[filename];
  const offset = 8 + headerSize + Number(entry.offset);
  const js = Buffer.alloc(entry.size);
  readSync(fd, js, 0, js.length, offset);
  const hash = data => createHash('sha256').update(data).digest('hex');
  if (hash(js) !== '4b5e948e7dd271d5968d96144a04c33656d188c99b59a53f1ef81a34304632fd') {
    throw new Error('Unexpected ChatGPT marketplace implementation');
  }

  const start = js.indexOf('async function(e,t){if("darwin"===rB().platform)');
  const copyEnd = js.indexOf('}(i,n),', start) + 1;
  const executor = 'await tP().cp(r.cwd,e,{recursive:!0})';
  const executorStart = js.indexOf(executor, copyEnd);
  const end = executorStart + executor.length;
  if (start < 0 || copyEnd <= start || executorStart < copyEnd) {
    throw new Error('Cannot locate bundled plugin copy functions');
  }
  const original = js.subarray(start, end).toString();
  const copy = js.subarray(start, copyEnd).toString();
  // Linux-only package: replace the platform copy branches to leave room for chmod.
  const patchedCopy = 'async function(e,t){await tP().cp(e,t,{recursive:!0,verbatimSymlinks:!0});await st("chmod",["-R","u+w",t])}';
  const patchedExecutor = 'await st("chmod",["-R","u+w",e]).catch(()=>{}),await tP().cp(r.cwd,e,{recursive:!0}),await st("chmod",["-R","u+w",e])';
  // Preserve ASAR offsets and integrity while making both Nix-store copies writable.
  const replacement = Buffer.from(original.replace(copy, patchedCopy).replace(executor, patchedExecutor));
  if (replacement.length > end - start) throw new Error('Marketplace patch exceeds original size');
  replacement.copy(js, start);
  js.fill(0x20, start + replacement.length, end);
  new Script(js.toString());
  entry.integrity.hash = hash(js);
  entry.integrity.blocks = Array.from(
    { length: Math.ceil(js.length / entry.integrity.blockSize) },
    (_, i) => hash(js.subarray(i * entry.integrity.blockSize, (i + 1) * entry.integrity.blockSize)),
  );
  // Do not let bundled bytecode bypass the patched JavaScript.
  const cache = `${filename}.owl-cjs-cache`;
  if (!files[cache]) throw new Error('Expected bundled JavaScript cache');
  files[`${filename}.nix-cjs-cache`] = files[cache];
  delete files[cache];
  const newHeader = Buffer.from(JSON.stringify(header));
  if (newHeader.length !== headerLength) throw new Error('Marketplace patch changed ASAR header size');
  writeSync(fd, js, 0, js.length, offset);
  writeSync(fd, newHeader, 0, newHeader.length, 16);
} finally {
  closeSync(fd);
}
