import { chromium } from 'playwright';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
const out='results/plog_ui_acceptance';await fs.mkdir(out,{recursive:true});
const browser=await chromium.connectOverCDP('http://127.0.0.1:9238');
const context=await browser.newContext({viewport:{width:1440,height:1600},deviceScaleFactor:1});
await context.tracing.start({screenshots:true,snapshots:true,sources:true});
const page=await context.newPage();page.setDefaultTimeout(180000);
const waitForSheet=()=>page.waitForFunction(()=>{
 const el=document.querySelector('[role="dialog"] .apple-popover, .fixed.inset-0.z-50 > .apple-popover');
 if(!el)return false;const s=getComputedStyle(el);const blur=+(s.filter.match(/blur\(([\d.]+)px\)/)?.[1]??0);
 return +s.opacity>.999 && blur<.01;
});
const responses=[],errors=[];page.on('pageerror',e=>errors.push(e.message));
page.on('response',async r=>{if(r.url().includes('/api/generate_plog_candidates')){try{responses.push(await r.json());}catch{}}});
try{
 await page.goto('http://127.0.0.1:8000');
 await page.getByRole('button',{name:'用示例试试',exact:true}).click();
 await page.getByRole('button',{name:'还原现场',exact:true}).click();
 await page.getByRole('button',{name:'编进手账',exact:true}).click();
 await page.locator('svg[data-layout-id]').waitFor();
 await page.evaluate(()=>document.fonts.ready);
 const styles=page.getByRole('group',{name:'手账风格'}).getByRole('button');
 const checks=[];
 for(let i=0;i<await styles.count();i++){
  await styles.nth(i).click();
  await page.waitForTimeout(350);
  const v=await page.locator('svg[data-layout-id]').evaluate(svg=>{
   const notes=[...svg.querySelectorAll('[data-note-id]')];
   const texts=notes.map(g=>g.textContent.replace(/\s/g,''));
   return {id:svg.dataset.layoutId,viewBox:svg.getAttribute('viewBox'),texts,
    noTextCarriers:notes.every(g=>!g.querySelector('rect,polygon,path')),
    noLeadingPunctuation:[...svg.querySelectorAll('[data-note-id] tspan')].every(t=>! /^[。，、！？：；」』）》]/.test(t.textContent)),
    links:[...svg.querySelectorAll('[data-link-photos]')].map(g=>g.getAttribute('aria-label')),
    imageBoxes:[...svg.querySelectorAll('[data-photo-id] image')].map(im=>({id:im.parentElement.dataset.photoId,href:im.getAttribute('href'),box:['x','y','width','height'].map(k=>+im.getAttribute(k))}))};
  });
  assert.equal(v.viewBox,'0 0 720 960');assert(v.noTextCarriers);assert(v.noLeadingPunctuation);
  assert.equal(new Set(v.texts).size,v.texts.length);assert.equal(new Set(v.links).size,v.links.length);
  const layout=responses.flatMap(r=>r.styleCandidates??r.candidates??[]).find(l=>l.id===v.id);
  assert(layout,'Rendered layout must match an actual backend response');
  assert.equal(layout.scores.maxProtectedRegionOcclusion,0);
  const displayedScore=+(await page.getByTestId('plog-score').innerText()).match(/[\d.]+/)[0];
  assert.equal(displayedScore,+layout.scores.total.toFixed(1));
  for(const im of v.imageBoxes){const f=layout.photos.find(f=>f.id===im.id);assert.deepEqual(im.box,f.cutoutUrl?(f.cutoutBox??f.image):f.image);if(f.cutoutUrl)assert.equal(im.href,f.cutoutUrl);}
  checks.push({...v,imageBoxes:v.imageBoxes.map(({href,...r})=>({...r,isCutout:href.startsWith('data:')})),canonicalJSONMatched:!!layout,displayedScore,backendScore:layout.scores.total,designDimensions:layout.scores.dimensions});
  await page.screenshot({path:`${out}/style-${i}.png`,fullPage:true});
 }
 const old=await page.locator('svg[data-layout-id]').getAttribute('data-layout-id');
 await page.getByRole('button',{name:'换一版排版',exact:true}).click();
 const changed=(await page.locator('svg[data-layout-id]').getAttribute('data-layout-id'))!==old;assert(changed);
 const dock=page.getByRole('button',{name:'画笔',exact:true});await page.mouse.move(0,0);await page.waitForTimeout(500);const small=await dock.boundingBox();await dock.hover();await page.waitForTimeout(500);const large=await dock.boundingBox();assert(large.width>small.width+5);
 await page.getByRole('button',{name:'更多',exact:true}).click();await page.locator('header .apple-popover').waitFor();assert.equal(await page.locator('details,dialog').count(),0);await page.keyboard.press('Escape');
 await page.getByLabel('算法透视',{exact:true}).click();await page.getByRole('dialog').waitFor();await waitForSheet();
 const canonicalReport=await (await page.request.get('http://127.0.0.1:8000/api/model_reports')).json();
 const metric=canonicalReport.plog.critic_head;const fmt=n=>n.toLocaleString('zh-CN',{maximumFractionDigits:3});
 await page.getByRole('dialog').getByText(`Pearson ${fmt(metric.pearson)}`,{exact:false}).waitFor();
 const judgeText=await page.getByRole('dialog').innerText();assert(judgeText.includes(`Pearson ${fmt(metric.safeCandidates.pearson)}`));assert(judgeText.includes(`Spearman ${fmt(metric.safeCandidates.spearman)}`));
 await page.screenshot({path:`${out}/judge-sheet.png`});
 const grab=await page.getByRole('dialog').locator('.cursor-grab').first().boundingBox();await page.mouse.move(grab.x+grab.width/2,grab.y+grab.height/2);await page.mouse.down();await page.mouse.move(grab.x+grab.width/2,grab.y+grab.height/2+180,{steps:12});await page.mouse.up();await page.getByRole('dialog').waitFor({state:'hidden'});
 await page.getByRole('button',{name:'相册选图',exact:true}).click();await page.getByRole('button',{name:'关闭',exact:true}).waitFor();await waitForSheet();await page.screenshot({path:`${out}/album.png`});
 const stage=await page.locator('[style*="perspective: 1200px"]').boundingBox();await page.mouse.move(stage.x+stage.width/2,stage.y+stage.height/2);await page.mouse.down();await page.waitForTimeout(450);await page.mouse.up();await page.waitForTimeout(500);await page.screenshot({path:`${out}/turntable.png`});assert(await page.locator('.border-dashed').count()>0);await page.getByRole('button',{name:'关闭',exact:true}).click();
 const member=page.locator('[data-member][data-prewarmed="true"]').first();await member.waitFor();const memberId=await member.getAttribute('data-member');const beforeTitle=await page.locator('[data-note-id="title"]').textContent();const beforeNotes=await page.locator('[data-note-id]:not([data-note-id="title"])').allTextContents();const tick=performance.now();await member.click();await page.locator(`[data-perspective="${memberId}"] svg[data-layout-id]`).waitFor();const cachedSwitchMs=performance.now()-tick;const memberTitle=await page.locator('[data-note-id="title"]').textContent();assert.notEqual(memberTitle,beforeTitle);const memberNotes=await page.locator('[data-note-id]:not([data-note-id="title"])').allTextContents();assert.notDeepEqual(memberNotes,beforeNotes);await page.screenshot({path:`${out}/member.png`,fullPage:true});await page.getByRole('button',{name:'大家一起',exact:true}).click();
 await styles.nth(0).click();await page.mouse.move(0,0);await page.evaluate(()=>scrollTo(0,0));await page.waitForTimeout(600);
 await page.screenshot({path:`${out}/desktop.png`,fullPage:false});
 assert.equal(await page.locator('[data-export-layer]').count(),0);
 await fs.writeFile(`${out}/playwright_report.json`,JSON.stringify({capturedAt:new Date().toISOString(),viewport:page.viewportSize(),realBackendResponseCount:responses.length,styles:checks,variantChanged:changed,dockWidths:[small.width,large.width],sheetDragDismissed:true,judgeMatchesCanonicalReport:true,albumLongPressTurntable:true,memberId,cachedSwitchMs,memberTitle,memberNarrativeChanged:true,pageErrors:errors},null,2));assert.equal(errors.length,0);
 console.log('Playwright real browser and API checks passed');
}finally{await context.tracing.stop({path:`${out}/playwright-trace.zip`});await context.close();await browser.close();}
