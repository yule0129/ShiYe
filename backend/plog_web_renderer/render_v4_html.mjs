import {themeTokens} from '../../shared/plogLayout.mjs';
import {escapeHTML} from './tokens.mjs';
/** V4.2 orchestration only: modules -> local browser -> measured acceptance JSON. */
import fs from 'node:fs/promises';
import { execFile } from 'node:child_process';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { chromium } from 'playwright';
import { PAGE, THEMES, fontDeclarations } from './tokens.mjs';
import { MATERIAL_CSS, materialMarkup } from './materials.mjs';
import { blueprint, renderPhoto } from './blueprints.mjs';
import { TYPOGRAPHY_CSS, sentenceSegments, renderHandwrittenBlock, placeHandwriting, resolveContrastInk } from './typography.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const local = file => pathToFileURL(path.resolve(file)).href;
function documentHTML(layout) {
  const theme = themeTokens(layout.theme,layout.paletteVariant);
  if (!theme) throw Error(`Unknown theme: ${layout.theme}`);
  const foreground = layout.photos.map((photo, sourceIndex) => ({ photo, sourceIndex }))
    .filter(item => layout.theme !== 'sky_bleed' || item.sourceIndex !== layout.backgroundIndex);
  const plan = blueprint(layout.theme, foreground.length,layout);
  const cards = foreground.map((item, index) => renderPhoto(item, plan.photos[index], index, layout, local)).join('\n');
  const segments=layout.structuredCopy?[layout.structuredCopy.lead[THEMES[layout.theme].diary?'long':'short'],layout.structuredCopy.body]:sentenceSegments(layout.diary, plan.captions.map((p,i)=>({...p,carrierMode:i===0?(layout.carrierMode??'bare'):'bare'})));
  const metaPocket=plan.captions[0].w*plan.captions[0].h>plan.captions[1].w*plan.captions[1].h?0:1;
  const body=segments.map((text, index) => {
    const options = plan.captions[index];
    const target = foreground[Math.min(options.target, foreground.length - 1)].sourceIndex;
    return renderHandwrittenBlock(text, { ...options, index, target, metaStrip:index===metaPocket?layout.metaStrip:'',carrierMode:layout.carrierMode??'bare' });
  }).join('\n');
  const title = plan.title;
  const [english,...context]=String(layout.displayTitle??'').split(' · ');
  const titleLines=english.includes(' ')?2:1;
  const titleSize=Math.min(82,title.w/3.1,(title.h-(context.length?40:12))/titleLines);
  const titleHTML=layout.displayTitle?escapeHTML(english).replace(/ /g,'<br>')+(context.length?`<span class="title-context">${escapeHTML(context.join(' · '))}</span>`:''):theme.title;
  const background = ['sky_bleed', 'blur_cinema'].includes(layout.theme)
    ? `<div class="bleed" style="background-image:url('${local(layout.photos[layout.backgroundIndex].path)}')"></div>` : '';
  const fonts = fontDeclarations(name => local(path.join(ROOT, 'public/fonts', name + '.ttf')));
  return `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>ShiYe V4.2</title><style>
    ${fonts}*{box-sizing:border-box}html,body{margin:0;width:900px;height:1200px;overflow:hidden}
    #page{position:relative;width:900px;height:1200px;isolation:isolate;background:${theme.paper};--ink:${theme.ink};--hand:'${theme.font}';--paper:${theme.paper}}
    #depth-pop{position:absolute;inset:0;width:900px;height:1200px;pointer-events:none;z-index:6}
    #rough,#calendar{position:absolute;inset:0;width:900px;height:1200px;pointer-events:none}#rough{z-index:5}#calendar{z-index:2}
    ${MATERIAL_CSS}${TYPOGRAPHY_CSS}
    </style><body><main id="page" class="${layout.theme} ${layout.mirror?'mirrored':''} ${layout.structuredCopy?'structured':''} palette-${layout.paletteVariant??0}">${materialMarkup(layout.theme, background)}
    <svg id="calendar"></svg>${cards}<svg id="rough"></svg>
    <header class="title text-block" style="left:${title.x}px;top:${title.y}px;width:${title.w}px;font-size:${titleSize}px">${titleHTML.replace(/^([^<]+)/, '<span class="display-mark">$1</span>')}</header>${body}
    ${layout.theme === 'bw_editorial' ? '<div class="music">a little slower / acoustic<div class="track"></div></div>' : ''}
    ${layout.theme === 'blur_cinema' ? '<div class="rec">REC ●　HD 4K 25FPS　99%</div>' : ''}</main>
    <script type="module" src="${local(path.join(ROOT, 'backend/plog_web_renderer/depthPop.mjs'))}"></script>
    <script src="${local(path.join(ROOT, 'node_modules/roughjs/bundled/rough.js'))}"></script>
    <script src="${local(path.join(ROOT, 'node_modules/rough-notation/lib/rough-notation.iife.js'))}"></script>
    <script type="module" src="${local(path.join(ROOT, 'backend/plog_web_renderer/doodles.mjs'))}"></script></body></html>`;
}

async function photoGeometry(page) {
  return page.evaluate(() => {
    const point = (m, x, y) => { const p = new DOMPoint(x, y).matrixTransform(m); return [p.x, p.y]; };
    const rects = [], all = [];
    let croppedFaces = 0;
    for (const el of document.querySelectorAll('.photo')) {
      const index = Number(el.dataset.index), img = el.querySelector('img'), style = getComputedStyle(img);
      const w = parseFloat(style.width), h = parseFloat(style.height), pad = parseFloat(getComputedStyle(el).paddingLeft);
      const rotation = new DOMMatrix(getComputedStyle(el).transform), cx = el.offsetWidth / 2, cy = el.offsetHeight / 2;
      const matrix = new DOMMatrix().translate(el.offsetLeft + cx, el.offsetTop + cy).multiply(rotation).translate(-cx, -cy);
      const scale = Math.max(w / img.naturalWidth, h / img.naturalHeight), sw = img.naturalWidth * scale, sh = img.naturalHeight * scale;
      const position = style.objectPosition.split(' ').map(parseFloat), ox = (sw - w) * position[0] / 100, oy = (sh - h) * position[1] / 100;
      const faces = JSON.parse(img.dataset.faces).map(([x, y, fw, fh]) => {
        const a = x * sw - ox, b = y * sh - oy, c = (x + fw) * sw - ox, d = (y + fh) * sh - oy;
        if (a < -.5 || b < -.5 || c > w + .5 || d > h + .5) croppedFaces++;
        const points = [[a + pad, b + pad], [c + pad, b + pad], [c + pad, d + pad], [a + pad, d + pad]].map(p => point(matrix, ...p));
        const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
        return { owner: index, x: Math.min(...xs), y: Math.min(...ys), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) };
      });
      // Preserve previous photographs' faces even under intentional corner overlap.
      const guard = [], inv = matrix.inverse(), ow = el.offsetWidth, oh = el.offsetHeight;
      let clip = `M 0 0 H ${ow} V ${oh} H 0 Z `;
      for (const face of all) {
        const points = [[face.x - 4, face.y - 4], [face.x + face.w + 4, face.y - 4], [face.x + face.w + 4, face.y + face.h + 4], [face.x - 4, face.y + face.h + 4]].map(p => point(inv, ...p));
        if (points.every(p => p[0] < 0 || p[0] > ow || p[1] < 0 || p[1] > oh)) continue;
        clip += 'M ' + points.map(p => p.map(v => v.toFixed(2)).join(' ')).join(' L ') + ' Z ';
        guard.push(face);
      }
      if (guard.length) el.style.clipPath = `path(evenodd, "${clip}")`;
      all.push(...faces);
      rects.push({ index, w, h, pad, ow, oh, clip: getComputedStyle(el).clipPath, m: [matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f], faces, guard });
    }
    window.__photoGeometry = { rects, faces: all, croppedFaces };
  });
}
async function audit(page, layout) {
  return page.evaluate(layout => {
    const rect = el => { const b = el.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height }; };
    const intersect = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
    const { faces, rects, croppedFaces } = window.__photoGeometry;
    const blockers = [...document.querySelectorAll('.text-block,.note,.music,.rec' )];
    const collisions = faces.filter(f => faces.some(other => other.owner !== f.owner && intersect(other, f) > 0) || blockers.some(el => intersect(rect(el), f) > 0));
    const canvas = document.createElement('canvas'); canvas.width = 900; canvas.height = 1200;
    const ctx = canvas.getContext('2d');
    for (const item of rects) {
      ctx.save(); ctx.setTransform(...item.m);
      if (item.clip.startsWith('polygon(')) {
        const points = item.clip.slice(8, -1).split(',').map(v => v.trim().split(/\s+/).map(parseFloat));
        ctx.beginPath(); points.forEach(([x, y], i) => ctx[i ? 'lineTo' : 'moveTo'](x * item.ow / 100, y * item.oh / 100)); ctx.closePath(); ctx.clip();
      } else if (item.clip.startsWith('path(')) {
        const match = item.clip.match(/["'](.*)["']/); if (match) ctx.clip(new Path2D(match[1]), 'evenodd');
      }
      ctx.fillStyle = '#fff'; ctx.fillRect(item.pad, item.pad, item.w, item.h); ctx.restore();
    }
    const pixels = ctx.getImageData(0, 0, 900, 1200).data;
    const textElements = [...document.querySelectorAll('.text-block,.note')], blocks = textElements.map(rect);
    let photoArea = 0, textArea = 0, textOverlap = false;
    for (let y = 0; y < 1200; y++) for (let x = 0; x < 900; x++) {
      const photo = pixels[(y * 900 + x) * 4 + 3] > 127;
      const text = blocks.some(b => x >= b.x && x < b.x + b.w && y >= b.y && y < b.y + b.h);
      if (photo) photoArea++; if (text) textArea++; if (text && photo) textOverlap = true;
    }
    const journals = [...document.querySelectorAll('.journal')], journalText = journals.map(el => [...el.querySelectorAll('.hw-line')].map(line=>line.textContent).join('')).join('');
    const lines = [...document.querySelectorAll('.hw-line')];
    const overflow = lines.some(el => { const b = rect(el); return b.x < 0 || b.y < 0 || b.x + b.w > 900 || b.y + b.h > 1200; });
    const transparent = color => color === 'rgba(0, 0, 0, 0)' || color === 'transparent';
    const rectangleTextBoxCount = textElements.filter(el => { const s = getComputedStyle(el); return !transparent(s.backgroundColor) || parseFloat(s.borderLeftWidth) > 0; }).length;
    const contrast = window.__contrastAudit ?? [];
    const doodles = window.V42Doodles.auditDoodles();
    const renderedPhotos = [...document.querySelectorAll('.photo img')].map(img => {
      const style = getComputedStyle(img);
      return { width: parseFloat(style.width), height: parseFloat(style.height) };
    });
    const maxPhotoAspectRatio = Math.max(...renderedPhotos.map(p => Math.max(p.width / p.height, p.height / p.width)));
    const minPhotoEdgePx = Math.min(...renderedPhotos.flatMap(p => [p.width, p.height]));
    const recs = [...document.querySelectorAll('.rec')].map(rect);
    const recOverlapCount = recs.reduce((count, rec) => count + textElements.filter(el => intersect(rect(el), rec) > 0).length, 0);
    const blurCinemaJournalBoxCount = layout.theme === 'blur_cinema' ? document.querySelectorAll('.journal.contrast-paper').length : 0;
    const photoFrames = [...document.querySelectorAll('.photo')].map(rect);
    const skyBleedJournalPhotoOverlap = layout.theme === 'sky_bleed' && journals.some(el => photoFrames.some(photo => intersect(rect(el), photo) > 0));
    const journalBounds = journals.map(rect);
    const journalPhotoOverlapCount = journals.reduce((n,el)=>n+photoFrames.filter(photo=>intersect(rect(el),photo)>0).length,0);
    const notePhotoOverlapCount = [...document.querySelectorAll('.note')].reduce((n,el)=>n+photoFrames.filter(photo=>intersect(rect(el),photo)>0).length,0);
    const contrastPaperCount = document.querySelectorAll('.contrast-paper').length;
    const copyfitting = journals.map(el=>JSON.parse(el.dataset.copyfit));
    const cjk = text => (text.match(/[\u4e00-\u9fff]/g) ?? []).length;
    return {
      journalPhotoOverlapCount, notePhotoOverlapCount, contrastPaperCount, copyfitting,
      captionOrderPassed:[...document.querySelectorAll('.note')].every((el,i,all)=>i===0||rect(el).y>=rect(all[i-1]).y+rect(all[i-1]).h+16),
      captionReadingOrder:[...document.querySelectorAll('.note')].map(el=>({text:el.textContent,...rect(el)})),
      pageCounterSingleLine:[...document.querySelectorAll('.page-counter')].every(el=>el.getClientRects().length===1),
      metaStrip:layout.metaStrip??'',pageLabel:layout.structuredCopy?.pageLabel??'',renderedCaptionCount:document.querySelectorAll('.note').length,
      recOverlapCount, blurCinemaJournalBoxCount, skyBleedJournalPhotoOverlap, journalBounds, photoFrames,
      maxPhotoAspectRatio, minPhotoEdgePx,
      ...doodles, contrastMeasurements: contrast, minTextContrastRatio: Math.min(...contrast.map(item => item.contrastRatio)),
      minLowerDecileContrast: Math.min(...contrast.map(item => item.lowerDecileContrast)),
      mirror:!!layout.mirror,paletteVariant:layout.paletteVariant??0,variationSignature:layout.variationSignature??null,displayTitle:layout.displayTitle??null,theme: layout.theme, photoCoverage: photoArea / 1080000, textBlockAreaRate: textArea / 1080000,
      photoCoverageDefinition: 'raster union of rotated image apertures after shape and face protection; no borders or shadows',
      faceCount: faces.length, faceOcclusionRate: collisions.length / Math.max(1, faces.length), faceCollisions: collisions,
      croppedFaceCount: croppedFaces, grayBorderCount: [...document.images].filter(img => !img.complete || !img.naturalWidth || getComputedStyle(img).objectFit !== 'cover').length,
      chineseCount: cjk(document.querySelector('#page').innerText), bodyChineseCount: cjk(layout.diary), journalText,
      halfSentence: overflow || journalText !== layout.diary || !/[。！？]$/.test(journalText), kinsokuPassed: lines.every(el => !/^[。，、！？：；」』）》】]/u.test(el.textContent)),
      rectangleTextBoxCount, handArrowCount: document.querySelectorAll('[data-hand-arrow]').length,
      carrierStyles: [...document.querySelectorAll('.carrier-sticky,.carrier-receipt,.contrast-paper')].map(el => ({
        text: el.textContent, classes: el.className, background: getComputedStyle(el).backgroundColor,
        backgroundImage: getComputedStyle(el).backgroundImage,
      })),
      carrierMode: layout.carrierMode ?? 'bare',
      handwritingFonts: journals.map(el => getComputedStyle(el).fontFamily), fontStatus: document.fonts.status,
      handwritingFontLoaded: journals.every(el => document.fonts.check(getComputedStyle(el).fontSize + ' ' + getComputedStyle(el).fontFamily)),
      annotationStyles: [...document.querySelectorAll('.note')].map(el => ({ text: el.textContent, color: getComputedStyle(el).color, background: getComputedStyle(el).backgroundColor })),
      textPhotoOverlap: textOverlap, safePhotoEdgeOverlapAllowed: true, blocks, faces,
      imageApertures: [...document.images].map(img => ({ width: img.width, height: img.height, sourceWidth: img.naturalWidth, sourceHeight: img.naturalHeight, objectFit: getComputedStyle(img).objectFit })),
    };
  }, layout);
}

// Runtime boundary: reusable Chromium for server calls; owned runtime for CLI batches.
export async function createV4Runtime() {
  const options = { headless: true, args: ['--allow-file-access-from-files'] };
  let browser, launcherDirectory, launchMode = 'playwright-default';
  // An x86 Python parent can pass its architecture preference to universal Chrome.
  // Force native Chrome on Apple Silicon without changing Python or system policy.
  if (process.platform === 'darwin' && process.arch === 'arm64') {
    for (const executable of [chromium.executablePath(), '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome']) {
      try {
        await fs.access(executable);
        launcherDirectory = await fs.mkdtemp(path.join(os.tmpdir(), 'shiye-native-chrome-'));
        const launcher = path.join(launcherDirectory, 'chrome');
        const quoted = "'" + executable.replaceAll("'", "'\\''") + "'";
        await fs.writeFile(launcher, '#!/bin/sh\nexec /usr/bin/arch -arm64 ' + quoted + ' "$@"\n', { mode: 0o700 });
        browser = await chromium.launch({ ...options, executablePath: launcher });
        launchMode = 'darwin-native-arm64';
        break;
      } catch {
        if (launcherDirectory) await fs.rm(launcherDirectory, { recursive: true, force: true });
        launcherDirectory = undefined;
      }
    }
  }
  if (!browser) {
    try { browser = await chromium.launch(options); }
    catch { browser = await chromium.launch({ ...options, channel: 'chrome' }); }
  }
  const close = browser.close.bind(browser);
  browser.close = async (...args) => {
    try { await close(...args); }
    finally { if (launcherDirectory) await fs.rm(launcherDirectory, { recursive: true, force: true }); }
  };
  return { browser, launchMode, context: await browser.newContext({ viewport: { width: PAGE.width, height: PAGE.height }, deviceScaleFactor: 2 }) };
}

async function prepareLayouts(layouts) {
  const cache = new Map(), prepared = [];
  for (const input of layouts) {
    if(input.inputDeduplicated === true){
      prepared.push({...input,deduplication:input.deduplication??{kept:input.photos.map((_,i)=>i),removed:[],inputCount:input.photos.length,uniqueCount:input.photos.length}});
      continue;
    }
    const key = JSON.stringify(input.photos.map(photo => photo.path));
    if (!cache.has(key)) {
      // Keep Chromium's IPC loop responsive and deduplicate once per source set.
      const dedup = await new Promise((resolve, reject) => {
        const child = execFile(path.join(ROOT, '.venv/bin/python'),
          [path.join(ROOT, 'backend/models/plog_v4_input.py')], { encoding: 'utf8' },
          (error, stdout) => {
            if (error) return reject(error);
            try { resolve(JSON.parse(stdout)); } catch (parseError) { reject(parseError); }
          });
        child.stdin.end(key);
      });
      cache.set(key, dedup);
    }
    const dedup = cache.get(key);
    if (dedup.kept.length < 2) throw Error('至少需要两张不同的源照片');
    prepared.push({ ...input, photos: dedup.kept.map(i => input.photos[i]),
      photoLabels: dedup.kept.map(i => input.photoLabels?.[i] ?? ''),
      backgroundIndex: Math.max(0, dedup.kept.indexOf(input.backgroundIndex ?? 0)), deduplication: dedup });
  }
  return prepared;
}
export async function renderLayouts(layouts, runtime = null) {
  const owned = !runtime, results = [];
  const prepared = await prepareLayouts(layouts);
  runtime ??= await createV4Runtime();
  try {
    const limit=Math.max(1,Math.min(8,Number(process.env.SHIYE_RENDER_CONCURRENCY)||4));
    let cursor=0;
    const run=async()=>{
     while(cursor<prepared.length){
      const index=cursor++,layout=prepared[index];
      const start = performance.now(), page = await runtime.context.newPage(), errors = [];
      page.on('pageerror', error => errors.push(error.message));
      const timings = {};
      let lastMark = start;
      const mark = name => { const now = performance.now(); timings[name] = now - lastMark; lastMark = now; };
      try {
        await fs.mkdir(path.dirname(layout.output), { recursive: true });
        const htmlPath = layout.output.replace(/\.png$/, '.html');
        await fs.writeFile(htmlPath, documentHTML(layout));
        await page.goto(local(htmlPath), { waitUntil: 'load' });
        await page.evaluate(() => document.fonts.ready);
        await page.evaluate(() => Promise.all([...document.images].map(img => img.decode())));
        mark('loadAssetsMs');
        await photoGeometry(page);
        await placeHandwriting(page);
        await page.waitForFunction(() => window.V42Doodles && window.applyDepthPop);
        await page.evaluate(layout => window.V42Doodles.addEdgeNotes(layout), layout);
        await page.evaluate(layout => window.V42Doodles.decorate(layout), layout);
        mark('geometryTypographyDoodlesMs');
        await resolveContrastInk(page, layout.carrierMode ?? 'bare');
        mark('contrastSamplingMs');
        await page.evaluate(layout => window.V42Doodles.refreshArrows(layout), layout);
        const depthPop=await page.evaluate(options=>window.applyDepthPop(options),{
          mode:layout.depthPopMode,
          mattes:layout.photos.map(photo=>photo.depthMatte?{...photo.depthMatte,url:local(photo.depthMatte.path)}:null)
        });
        const report = await audit(page, layout);
        report.depthPop=depthPop;
        report.horizontalOverflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);
        report.sceneConcepts=layout.structuredCopy?.evidence?.sceneConcepts??[];
        report.roboticBlacklistHits=layout.structuredCopy?.roboticBlacklistHits??0;
        mark('auditMs');
        Object.assign(report, { pageErrors: errors, output: layout.output, sourcePhotoCount: layout.photos.length, sourcePhotoPaths: layout.photos.map(p => p.path), deduplication: layout.deduplication });
        report.foregroundSourceIndices = layout.photos.map((_, i) => i).filter(i => layout.theme !== 'sky_bleed' || i !== layout.backgroundIndex);
        report.backgroundPhotoPath = layout.theme === 'sky_bleed' ? layout.photos[layout.backgroundIndex].path : null;
        report.kinsoku = report.kinsokuPassed;
        report.textTarget = THEMES[layout.theme].diary ? [.13, .20] : [.08, .13];
        report.textTargetPassed = report.textBlockAreaRate >= report.textTarget[0] && report.textBlockAreaRate <= report.textTarget[1];
        // CDP exposes lossless fast PNG encoding; each page owns its session.
        const capture=await runtime.context.newCDPSession(page);
        try{
          const png=await capture.send('Page.captureScreenshot',{format:'png',fromSurface:true,captureBeyondViewport:false,optimizeForSpeed:true,clip:{x:0,y:0,width:PAGE.width,height:PAGE.height,scale:2}});
          await fs.writeFile(layout.output,Buffer.from(png.data,'base64'));
        }finally{await capture.detach();}
        mark('exportPngMs');
        report.renderTimings = timings;
        report.browserLaunchMode = runtime.launchMode ?? 'caller-provided';
        report.renderMs = performance.now() - start; report.htmlBytes = (await fs.stat(htmlPath)).size;
        await fs.writeFile(layout.output.replace(/\.png$/, '.json'), JSON.stringify(report, null, 2));
        results[index]=report; console.log(JSON.stringify(report));
      } finally { await page.close(); }
     }
    };
    const outcomes=await Promise.allSettled(Array.from({length:Math.min(limit,prepared.length)},()=>run()));
    const failure=outcomes.find(r=>r.status==='rejected');
    if(failure)throw failure.reason;
  } finally { if (owned) await runtime.browser.close(); }
  return results;
}
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const input = JSON.parse(await fs.readFile(process.argv[2], 'utf8'));
  await renderLayouts(Array.isArray(input) ? input : [input]);
}
