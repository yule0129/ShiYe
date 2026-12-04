/** Browser evidence for measured spring thumbs, sheets and real carrier requests. */
import {chromium} from 'playwright';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
const base=process.env.SHIYE_TEST_URL??'http://127.0.0.1:8032',out='results/v5_overnight/screenshots_v51';
const browser=await chromium.launch({headless:true,channel:'chrome'}),errors=[],result={};
async function ready(page){await page.waitForFunction(()=>{const im=document.querySelector('[data-v4-preview]');return im?.complete&&im.naturalWidth===1800&&!document.querySelector('[aria-label="V4 手账画布"] [aria-busy="true"]');});}
async function sample(page){await page.goto(base);await page.getByRole('button',{name:'用示例试试',exact:true}).click();await page.getByRole('button',{name:'还原现场',exact:true}).click();await page.getByRole('button',{name:'编进手账',exact:true}).click();await ready(page);}
async function thumb(page,label){await page.waitForTimeout(400);const m=await page.getByRole('group',{name:label,exact:true}).evaluate(e=>{const selected=e.querySelector('[aria-pressed="true"]').getBoundingClientRect(),thumb=e.querySelector('.apple-sliding-thumb').getBoundingClientRect();return {widthDelta:Math.abs(selected.width-thumb.width),xDelta:Math.abs(selected.x-thumb.x)};});assert(m.xDelta<1&&m.widthDelta<1);return m;}
try{
 const desktop=await browser.newContext({viewport:{width:1440,height:900}}),page=await desktop.newPage();page.setDefaultTimeout(120000);page.on('pageerror',e=>errors.push(e.message));await sample(page);result.navigationThumb=await thumb(page,'手账步骤');
 await page.screenshot({path:out+'/desktop-viewport.png'});
 const request=page.waitForRequest(r=>r.url().endsWith('/api/plog_v4')&&r.method()==='POST'&&r.postDataJSON().carrierMode==='sticky_note');
 await page.getByRole('group',{name:'文字载体',exact:true}).getByRole('button',{name:'便签',exact:true}).click();await request;await ready(page);result.carrierThumb=await thumb(page,'文字载体');result.carrierRequestVerified=true;
 const oldSource=await page.locator('[data-v4-preview]').getAttribute('src');await page.getByRole('button',{name:'下一页手账'}).click();await page.waitForFunction(old=>document.querySelector('[data-v4-preview]')?.getAttribute('src')!==old&&document.querySelector('[data-v4-preview]'),oldSource);await ready(page);assert.notEqual(await page.locator('[data-v4-preview]').getAttribute('src'),oldSource);result.pageDotsChangeRealImage=true;
 const mobile=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true}),phone=await mobile.newPage();phone.setDefaultTimeout(120000);phone.on('pageerror',e=>errors.push(e.message));await sample(phone);await phone.waitForTimeout(600);await phone.screenshot({path:out+'/iphone-first-screen.png'});
 await phone.getByRole('button',{name:'纸页与载体',exact:true}).click();await phone.waitForTimeout(600);await phone.screenshot({path:out+'/iphone-style-sheet.png'});
 await phone.getByRole('button',{name:'关闭纸页与载体'}).click();await phone.getByRole('dialog',{name:'纸页与载体'}).waitFor({state:'hidden'});
 await phone.getByRole('button',{name:'查看排版检验'}).click();await phone.waitForTimeout(600);await phone.screenshot({path:out+'/iphone-evidence.png'});await phone.keyboard.press('Escape');await phone.getByRole('dialog',{name:'排版检验'}).waitFor({state:'hidden'});assert(await phone.getByRole('button',{name:'查看排版检验'}).evaluate(e=>e===document.activeElement));result.focusRestored=true;
 await phone.getByRole('button',{name:'纸页与载体',exact:true}).click();await phone.waitForTimeout(500);await phone.mouse.click(20,90);await phone.getByRole('dialog',{name:'纸页与载体'}).waitFor({state:'hidden'});result.backdropDismissed=true;
 await phone.emulateMedia({reducedMotion:'reduce'});result.reducedMotion=await phone.locator('[data-v4-preview]').evaluate(e=>getComputedStyle(e).animationName);assert.equal(result.reducedMotion,'none');
 result.mobileHeaderHeight=(await phone.locator('.v51-topbar').boundingBox()).height;assert(result.mobileHeaderHeight<=52);result.pageErrors=errors;assert.deepEqual(errors,[]);await fs.writeFile('results/v5_overnight/v51/apple_details.json',JSON.stringify(result,null,2));console.log(result);
}finally{await browser.close();}
