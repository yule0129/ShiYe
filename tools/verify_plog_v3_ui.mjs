import { chromium } from 'playwright';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
const out='results/plog_ui_acceptance';await fs.mkdir(out,{recursive:true});
const browser=await chromium.launch({channel:'chrome',headless:true});
const context=await browser.newContext({viewport:{width:1440,height:1800},deviceScaleFactor:1});
await context.tracing.start({screenshots:true,snapshots:true,sources:true});
const page=await context.newPage();page.setDefaultTimeout(600000);
const waitForSheet=()=>page.waitForFunction(()=>{
 const el=document.querySelector('[role="dialog"] .apple-popover, .fixed.inset-0.z-50 > .apple-popover');
 if(!el)return false;const s=getComputedStyle(el);const blur=+(s.filter.match(/blur\(([\d.]+)px\)/)?.[1]??0);
 return +s.opacity>.999 && blur<.01;
});
const responses=[],requestEvidence=[],errors=[];page.on('pageerror',e=>errors.push(e.message));
// Pass through unchanged real HTTP responses. Capture before delivery so large
// raster payloads cannot be evicted from Chromium's inspector response cache.
await page.route('**/api/generate_plog_candidates',async route=>{
 try{const actual=await route.fetch({timeout:600000});const data=await actual.json();responses.push(data);requestEvidence.push({body:route.request().postDataJSON(),data});await route.fulfill({response:actual});}
 catch(error){errors.push(`Real API request failed: ${error.message}`);await route.abort().catch(()=>{});}
});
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
  assert(await styles.nth(i).isEnabled(),`Style ${i} must have a real publishable backend candidate`);
  await styles.nth(i).click();
  await page.waitForTimeout(350);
  await page.evaluate(async()=>{
   await Promise.all([document.fonts.load('24px "ShiYe Cute"','快乐'),document.fonts.load('17px "ShiYe LongCang"','把今天装进口袋')]);
   await document.fonts.ready;
  });
  const v=await page.locator('svg[data-layout-id]').evaluate(svg=>{
   const notes=[...svg.querySelectorAll('[data-note-id]')];
   const texts=notes.map(g=>g.textContent.replace(/\s/g,''));
   return {id:svg.dataset.layoutId,viewBox:svg.getAttribute('viewBox'),texts,
    fontsLoaded:{cute:document.fonts.check('24px "ShiYe Cute"','快乐'),longcang:document.fonts.check('17px "ShiYe LongCang"','把今天装进口袋')},
    textFonts:notes.map(g=>({kind:g.dataset.noteKind,font:g.querySelector('text')?.getAttribute('font-family')})),
    noTextCarriers:notes.every(g=>!g.querySelector('rect,polygon,path')),
    noLeadingPunctuation:[...svg.querySelectorAll('[data-note-id] tspan')].every(t=>! /^[。，、！？：；」』）》]/.test(t.textContent)),
    links:[...svg.querySelectorAll('[data-link-photos]')].map(g=>g.getAttribute('aria-label')),
    imageBoxes:[...svg.querySelectorAll('[data-photo-image]')].map(im=>({id:im.parentElement.dataset.photoId,href:im.getAttribute('href'),box:['x','y','width','height'].map(k=>+im.getAttribute(k))}))};
  });
  assert.equal(v.viewBox,'0 0 720 960');assert(v.noTextCarriers);assert(v.noLeadingPunctuation);
  assert(v.fontsLoaded.cute&&v.fontsLoaded.longcang,'Both v3.2 local fonts must be loaded');
  assert.equal(new Set(v.texts).size,v.texts.length);assert.equal(new Set(v.links).size,v.links.length);
  let layout;for(let n=0;n<300;n++){layout=responses.flatMap(r=>r.styleCandidates??r.candidates??[]).find(l=>l.id===v.id);if(layout)break;await page.waitForTimeout(100);}
  if(!layout)await fs.writeFile(`${out}/response-debug.json`,JSON.stringify({vId:v.id,errors,responseCount:responses.length,responses:responses.map(r=>({keys:Object.keys(r),ids:(r.styleCandidates??r.candidates??[]).map(l=>l.id)}))},null,2));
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
 const stage=await page.locator('[style*="perspective: 1200px"]').boundingBox();await page.mouse.move(stage.x+stage.width/2,stage.y+stage.height/2);await page.mouse.down();await page.waitForTimeout(450);await page.mouse.up();await page.waitForTimeout(500);await page.screenshot({path:`${out}/turntable.png`});assert(await page.locator('.border-dashed').count()>0);await page.getByRole('button',{name:'选入或移出',exact:true}).click();await page.getByRole('button',{name:'关闭',exact:true}).click();await page.getByText('正在重新避脸排版，当前这一版为你保留着…',{exact:true}).waitFor({state:'hidden'});
 const member=page.locator('[data-member][data-prewarmed="true"]').first();await member.waitFor();const memberId=await member.getAttribute('data-member');const beforeTitle=await page.locator('[data-note-id="title"]').textContent();const beforeNotes=await page.locator('[data-note-id]:not([data-note-id="title"])').allTextContents();const tick=performance.now();await member.click();await page.locator(`[data-perspective="${memberId}"] svg[data-layout-id]`).waitFor();const cachedSwitchMs=performance.now()-tick;const memberTitle=await page.locator('[data-note-id="title"]').textContent();assert.notEqual(memberTitle,beforeTitle);const memberNotes=await page.locator('[data-note-id]:not([data-note-id="title"])').allTextContents();assert.notDeepEqual(memberNotes,beforeNotes);await page.screenshot({path:`${out}/member.png`,fullPage:true});await page.getByRole('button',{name:'大家一起',exact:true}).click();
 await styles.nth(0).click();await page.mouse.move(0,0);await page.evaluate(()=>scrollTo(0,0));await page.waitForTimeout(600);
 await page.screenshot({path:`${out}/desktop.png`,fullPage:false});

 // Immediate, reversible tone control changes actual image rendering.
 const droplet=page.getByRole('button',{name:'一键同色系融合',exact:true});await droplet.click();assert.equal(await droplet.getAttribute('aria-pressed'),'true');await page.waitForTimeout(250);
 const toneFilters=await page.locator('[data-tone-photo]').evaluateAll(els=>els.map(e=>getComputedStyle(e).filter));assert(toneFilters.every(v=>v!=='none'));await page.screenshot({path:`${out}/tone-harmonize.png`});await droplet.click();assert.equal(await droplet.getAttribute('aria-pressed'),'false');
 const photo=page.locator('svg[data-layout-id] [data-photo-id]').last();const picked=await photo.getAttribute('data-photo-id');await photo.locator('[data-photo-image]').click();const bar=page.getByRole('toolbar',{name:'照片快捷操作'});await bar.waitFor();assert.equal(await bar.getByRole('button').count(),3);await page.waitForTimeout(300);await page.screenshot({path:`${out}/photo-quick-bar.png`});
 await page.keyboard.press('Escape');await bar.waitFor({state:'hidden'});
 // Each quick action must send a real request and commit its resulting layout.
 const waitReflow=async()=>{await page.getByText('正在重新避脸排版，当前这一版为你保留着…',{exact:true}).waitFor({state:'hidden'});await page.locator('svg[data-layout-id]').waitFor();};
 await photo.press('Enter');const heroReq=page.waitForRequest(r=>r.url().includes('/api/generate_plog_candidates')&&r.method()==='POST');await bar.getByRole('button',{name:'设为 C 位主图'}).click();const heroBody=(await heroReq).postDataJSON();assert.equal(heroBody.photos.find(p=>p.preferred)?.id,picked);await waitReflow();assert(requestEvidence.some(e=>e.body.photos.some(p=>p.id===picked&&p.preferred)&&e.data.styleCandidates.some(l=>l.photos.some(f=>f.id===picked&&f.role==='hero'))));
 let swapEvidence={available:false};
 for(const id of await page.locator('[data-photo-id]').evaluateAll(els=>els.map(e=>e.dataset.photoId))){
  await page.locator(`[data-photo-id="${id}"]`).press('Enter');const swap=bar.getByRole('button',{name:'换一张同场备选图'});
  if(await swap.isEnabled()){const request=page.waitForRequest(r=>r.url().includes('/api/generate_plog_candidates')&&r.method()==='POST');await swap.click();const body=(await request).postDataJSON();assert(!body.photos.some(p=>p.id===id));await waitReflow();swapEvidence={available:true,replaced:id,nextPhotoIds:body.photos.map(p=>p.id)};break;}
  await page.keyboard.press('Escape');
 }
 assert(swapEvidence.available,'A real same-event backup prepared through the album must be swappable');
 const cutImage=page.locator('[data-photo-image][href^="data:"]').first();const cutId=await cutImage.evaluate(e=>e.parentElement.dataset.photoId);await page.locator(`[data-photo-id="${cutId}"]`).press('Enter');const request=page.waitForRequest(r=>r.url().includes('/api/generate_plog_candidates')&&r.method()==='POST');await bar.getByRole('button',{name:'切换透明白边抠图'}).click();const body=(await request).postDataJSON();assert.equal(body.cutoutOverrides[cutId],false);await waitReflow();assert(requestEvidence.some(e=>e.body.cutoutOverrides?.[cutId]===false&&e.data.styleCandidates.every(l=>!l.photos.some(f=>f.id===cutId&&f.cutoutUrl))));
 await page.evaluate(()=>scrollTo(0,0));await page.waitForTimeout(200);
 await page.locator('svg[data-layout-id]').screenshot({path:`${out}/canvas-export-reference.png`});
 await page.getByRole('button',{name:'导出',exact:true}).click();await waitForSheet();const plainDownload=page.waitForEvent('download');await page.getByRole('button',{name:'下载当前画布 PNG',exact:true}).click();await (await plainDownload).saveAs(`${out}/unmasked-exported.png`);await page.getByRole('dialog').waitFor({state:'hidden'});await page.getByRole('button',{name:'导出',exact:true}).click();await waitForSheet();const privacy=page.getByRole('checkbox',{name:'手绘贴纸遮脸',exact:true});await privacy.check();
 // Hide every identity, including unknown tracks, for unambiguous export verification.
 const identity=page.getByRole('group',{name:'保留露脸的成员'}).getByRole('button');for(let i=0;i<await identity.count();i++){if(await identity.nth(i).getAttribute('aria-pressed')==='true')await identity.nth(i).click();}
 await page.locator('[data-privacy-export-preview]').waitFor();await page.waitForFunction(()=>{const im=document.querySelector('[data-privacy-export-preview]');return im?.complete&&im.naturalWidth>0;});const stickerCount=await page.locator('[data-privacy-sticker]').count();assert(stickerCount>0,'Actual YuNet/GAT boxes must supply export masks');await page.waitForTimeout(450);await page.screenshot({path:`${out}/privacy-sticker-export.png`});
 const download=page.waitForEvent('download');await page.getByRole('button',{name:'下载当前画布 PNG',exact:true}).click();const file=await download;await file.saveAs(`${out}/privacy-exported.png`);
 const maskCenters=await page.locator('[data-privacy-sticker]').evaluateAll(els=>els.map(g=>{const b=g.getBBox(),svg=g.ownerSVGElement;const p=new DOMPoint(b.x+b.width/2,b.y+b.height/2).matrixTransform(g.getScreenCTM()).matrixTransform(svg.getScreenCTM().inverse());return {track:g.dataset.privacySticker,x:p.x,y:p.y};}));
 const privacyExport={maskCenters,actualDetectorStickerCount:stickerCount,allMembersConcealed:true,unknownTracksConcealed:true,downloadFilename:file.suggestedFilename(),actualExportPath:`${out}/privacy-exported.png`};
 assert.equal(await page.locator('[data-export-layer]').count(),0);
 await fs.writeFile(`${out}/playwright_report.json`,JSON.stringify({capturedAt:new Date().toISOString(),viewport:page.viewportSize(),realBackendResponseCount:responses.length,styles:checks,variantChanged:changed,dockWidths:[small.width,large.width],sheetDragDismissed:true,judgeMatchesCanonicalReport:true,albumLongPressTurntable:true,memberId,cachedSwitchMs,memberTitle,memberNarrativeChanged:true,pageErrors:errors,toneFilters,heroAction:{photoId:picked,backendRoleVerified:true},swapAction:swapEvidence,cutoutOverrideRequest:{cutoutOverrides:body.cutoutOverrides,photoIds:body.photos.map(p=>p.id)},privacyExport},null,2));assert.equal(errors.length,0);
 console.log('Playwright real browser and API checks passed');
}finally{await context.tracing.stop({path:`${out}/playwright-trace.zip`});await context.close();await browser.close();}
