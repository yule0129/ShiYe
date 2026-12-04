/** Same 90 frozen rule-engine cases, accessed through the new native sheet. */
import fs from 'node:fs/promises';
let test=await fs.readFile('tools/verify_v5_offline_matrix.mjs','utf8');
test=test.replace("for(let n=2;n<=6;n++){", "await page.getByRole('button',{name:'离线纸页与载体',exact:true}).click();await page.getByRole('dialog',{name:'离线纸页与载体'}).waitFor();for(let n=2;n<=6;n++){");
test=test.replaceAll("page.getByRole('group'", "page.getByRole('dialog',{name:'离线纸页与载体'}).getByRole('group'");
test=test.replace("results/v5_overnight/m4_offline_matrix.json","results/v5_overnight/v51/offline_matrix.json").replace("results/v5_overnight/m4_matrix_failure.png","results/v5_overnight/v51/matrix_failure.png");
test=test.replace("from 'playwright'",`from '${new URL('../../node_modules/playwright/index.mjs',import.meta.url).href}'`);
await import('data:text/javascript;base64,'+Buffer.from(test).toString('base64'));
