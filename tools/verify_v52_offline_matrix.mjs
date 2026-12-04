/** Original 90 safety cases, fresh local workspace per count for incremental imports. */
import fs from 'node:fs/promises';
let test=await fs.readFile('tools/verify_v5_offline_matrix.mjs','utf8');
test=test.replace("for(let n=2;n<=6;n++){", "for(let n=2;n<=6;n++){await page.reload();await page.getByRole('button',{name:'微调',exact:true}).click();await page.getByRole('dialog',{name:'微调'}).waitFor();");
test=test.replaceAll("page.getByRole('group'", "page.getByRole('dialog',{name:'微调'}).getByRole('group'");
test=test.replace("results/v5_overnight/m4_offline_matrix.json","results/v5_overnight/v52/offline_matrix.json").replace("results/v5_overnight/m4_matrix_failure.png","results/v5_overnight/v52/matrix_failure.png");
// Duplicate cases require their own empty workspace now that file selection appends.
test=test.replace("await page.locator('[data-offline-files]').setInputFiles([duplicate,duplicate,other]);", "await page.reload();await page.locator('[data-offline-files]').setInputFiles([duplicate,duplicate,other]);");
test=test.replace("await page.locator('[data-offline-files]').setInputFiles([duplicate,duplicate]);", "await page.reload();await page.locator('[data-offline-files]').setInputFiles([duplicate,duplicate]);");
test=test.replace("from 'playwright'",`from '${new URL('../node_modules/playwright/index.mjs',import.meta.url).href}'`);
await import('data:text/javascript;base64,'+Buffer.from(test).toString('base64'));
