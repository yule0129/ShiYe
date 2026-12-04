import readline from 'node:readline';
import {createV4Runtime,renderLayouts} from './render_v4_html.mjs';
console.log=(...args)=>console.error(...args);
const runtime=await createV4Runtime();
for await (const line of readline.createInterface({input:process.stdin})){
 try{const job=JSON.parse(line);const reports=await renderLayouts(job.layouts,runtime);process.stdout.write(JSON.stringify({reports})+'\n');}
 catch(error){process.stdout.write(JSON.stringify({error:String(error.stack||error)})+'\n');}
}
await runtime.browser.close();
