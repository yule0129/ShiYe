/** Reuse the frozen V5 functional regression with V5.1 sheet-based selectors. */
import fs from 'node:fs/promises';
const source=await fs.readFile('tools/verify_v5_mobile_offline.mjs','utf8');
let test=source.replace("screens=path.join(out,'screenshots')","screens=path.join(out,'screenshots_v51')").replace("'m4_mobile_offline_test.json'","'v51/mobile_acceptance.json'");
test=test.replace("assert(m.scrollWidth<=m.innerWidth,", "assert(m.scrollWidth<=m.innerWidth && m.innerWidth===page.viewportSize().width,");
test=test.replace("function track(page)", "async function mode(page,name){const action=page.getByRole('button',{name,exact:true});if(!await action.isVisible()){await page.getByRole('button',{name:'模式与工具',exact:true}).click();await page.getByRole('dialog',{name:'模式与工具'}).waitFor();}await action.click();await page.getByRole('dialog',{name:'模式与工具'}).waitFor({state:'hidden'}); }\nfunction track(page)");
for(const who of ['page','mobile'])for(const label of ['离线单机','恢复自动模式'])test=test.replaceAll(`await ${who}.getByRole('button',{name:'${label}',exact:true}).click();`,`await mode(${who},'${label}');`);
// Existing toolbar actions moved into a sheet; functional assertions remain intact.
test=test.replace("await mobile.getByRole('button',{name:'放大查看',exact:true}).click();","await mobile.locator('[data-v4-preview]').click();");
test=test.replace("await mobile.screenshot({path:path.join(screens,'iphone-journal.png'),fullPage:true});",`await mobile.screenshot({path:path.join(screens,'iphone-journal.png'),fullPage:true});
 await mobile.getByRole('button',{name:'纸页与载体',exact:true}).click();await mobile.getByRole('dialog',{name:'纸页与载体'}).waitFor();await mobile.waitForTimeout(600);await overflow(mobile,'iphone-style-sheet');await mobile.screenshot({path:path.join(screens,'iphone-style-sheet.png'),fullPage:true});await mobile.getByRole('button',{name:'关闭纸页与载体'}).click();await mobile.getByRole('dialog',{name:'纸页与载体'}).waitFor({state:'hidden'});
 await mobile.getByRole('button',{name:'查看排版检验'}).click();await mobile.getByRole('dialog',{name:'排版检验'}).waitFor();await mobile.waitForTimeout(600);await mobile.screenshot({path:path.join(screens,'iphone-evidence.png'),fullPage:true});await mobile.getByRole('button',{name:'关闭排版检验'}).click();await mobile.getByRole('dialog',{name:'排版检验'}).waitFor({state:'hidden'});evidence.sheetAndEvidencePassed=true;
 assert((await mobile.locator('.v51-topbar').boundingBox()).height<=52);`);
test=test.replace("await offline.getByRole('group',{name:'离线手账风格'})", "await offline.getByRole('button',{name:'离线纸页与载体',exact:true}).click();await offline.getByRole('dialog',{name:'离线纸页与载体'}).getByRole('group',{name:'离线手账风格'})");
test=test.replace("await offline.screenshot({path:path.join(screens,'android-offline-'+theme+'.png'),fullPage:true});", "await offline.getByRole('button',{name:'关闭离线纸页与载体'}).click();await offline.getByRole('dialog',{name:'离线纸页与载体'}).waitFor({state:'hidden'});await offline.screenshot({path:path.join(screens,'android-offline-'+theme+'.png'),fullPage:true});");
test=test.replace("await offline.getByRole('group',{name:'离线文字载体'})", "await offline.getByRole('button',{name:'离线纸页与载体',exact:true}).click();await offline.getByRole('dialog',{name:'离线纸页与载体'}).getByRole('group',{name:'离线文字载体'})");
test=test.replace("await readReport('sky_bleed',mode);", "await readReport('sky_bleed',mode);await offline.getByRole('button',{name:'关闭离线纸页与载体'}).click();await offline.getByRole('dialog',{name:'离线纸页与载体'}).waitFor({state:'hidden'});");
// Run the original assertions in memory without changing tools/ or installing dependencies.
await import('data:text/javascript;base64,'+Buffer.from(test.replace("from 'playwright'",`from '${new URL('../../node_modules/playwright/index.mjs',import.meta.url).href}'`)).toString('base64'));
