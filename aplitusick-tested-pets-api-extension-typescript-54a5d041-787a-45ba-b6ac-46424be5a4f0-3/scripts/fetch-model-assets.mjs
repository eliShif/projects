#!/usr/bin/env node
// Downloads model files that are not stored in this repository (too large for
// it) from their permanent public source and verifies each SHA-256.
// Usage: node scripts/fetch-model-assets.mjs
import{createHash}from'node:crypto';
import{mkdir,writeFile,readFile}from'node:fs/promises';
import path from'node:path';
const assets=[
 {
  "path": "public/models/mms-tts-heb/onnx/model_quantized.onnx",
  "url": "https://raw.githubusercontent.com/eliShif/APLITUSICK/060d45029c4f4bdb3dcb62f04c99ccd0c020bf87/public/models/mms-tts-heb/onnx/model_quantized.onnx",
  "sha256": "9ea3a6b53568dca477a26468efc41e24b8a89caf236fdf5653ef53fde6169554",
  "size": 38295400
 }
];
for(const a of assets){
 const target=path.resolve(a.path);
 try{const have=await readFile(target);if(createHash('sha256').update(have).digest('hex')===a.sha256){console.log('ok (present)',a.path);continue;}}catch{}
 const r=await fetch(a.url);if(!r.ok)throw Error('download failed '+r.status+': '+a.url);
 const bytes=Buffer.from(await r.arrayBuffer());
 const sha=createHash('sha256').update(bytes).digest('hex');
 if(sha!==a.sha256||bytes.length!==a.size)throw Error('hash mismatch for '+a.path+': '+sha);
 await mkdir(path.dirname(target),{recursive:true});await writeFile(target,bytes);
 console.log('ok (downloaded)',a.path);
}
