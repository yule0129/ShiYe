import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
const directory=path.resolve('dist');
async function collect(dir){const files=[];for(const item of await fs.readdir(dir,{withFileTypes:true})){const name=path.join(dir,item.name);if(item.isDirectory())files.push(...await collect(name));else if(!name.endsWith('sw.js')&&!name.endsWith('offline-assets.json')&&!name.endsWith('.map'))files.push('/'+path.relative(directory,name).split(path.sep).join('/'));}return files;}
// The configured WASM runtime is served exclusively from /ort/. Vite also
// emits an unused hashed fallback; omit that generated duplicate from the PWA.
for(const name of await fs.readdir(path.join(directory,'assets')))if(/^ort-wasm-.*\.wasm$/.test(name))await fs.unlink(path.join(directory,'assets',name));
const files=await collect(directory);
const required=['/models/plog_v4_critic.onnx','/models/face_detection_yunet_2023mar.onnx','/models/critic_config.json','/models/scene_tagger_mnv3.onnx','/models/scene_tagger_labels.json','/models/depth_u2netp.onnx','/ort/ort-wasm-simd-threaded.wasm','/ort/ort-wasm-simd-threaded.mjs'];
for(const asset of required)if(!files.includes(asset))throw Error('Missing local inference asset: '+asset);
files.push('/');await fs.writeFile(path.join(directory,'offline-assets.json'),JSON.stringify(files));
const hash=crypto.createHash('sha256');for(const file of files){hash.update(file);if(file!=='/')hash.update(await fs.readFile(path.join(directory,file)));}const version=hash.digest('hex').slice(0,12);const worker=await fs.readFile('public/sw.js','utf8');await fs.writeFile(path.join(directory,'sw.js'),worker.replace('shiye-v6-device-1','shiye-v6-device-'+version));console.log(`Offline shell manifest: ${files.length} local resources, cache ${version}`);
