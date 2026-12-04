/** Integration checks for the reserved carrier API and caller-owned runtime. */
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import { createV4Runtime, renderLayouts } from '../backend/plog_web_renderer/render_v4_html.mjs';
const directory = 'results/plog_v4/modular_v42';
const fixtures = JSON.parse(await fs.readFile('results/plog_v4/web_gallery/layouts.json', 'utf8'));
const base = fixtures.find(layout => layout.theme === 'warm_paper');
const runtime = await createV4Runtime();
const externalRequests = [], checks = [];
runtime.context.on('request', request => {
  if (/^https?:/.test(request.url())) externalRequests.push(request.url());
});
try {
  for (const carrierMode of ['bare', 'sticky_note', 'receipt']) {
    const [report] = await renderLayouts([{ ...base, carrierMode, output: `${process.cwd()}/${directory}/carrier_${carrierMode}.png` }], runtime);
    assert.equal(report.carrierMode, carrierMode);
    assert.equal(report.halfSentence, false);
    assert.equal(report.faceOcclusionRate, 0);
    assert.equal(report.croppedFaceCount, 0);
    assert.equal(report.grayBorderCount, 0);
    assert.equal(report.pageErrors.length, 0);
    assert(report.minTextContrastRatio >= 4.5);
    assert(report.handArrowCount <= 1);
    assert.equal(report.arrowTextCollisionCount, 0);
    const explicit = report.contrastMeasurements.filter(item => ['sticky_note', 'receipt'].includes(item.carrier));
    assert.equal(explicit.length, carrierMode === 'bare' ? 0 : 1);
    assert(runtime.browser.isConnected());
    checks.push({ carrierMode, minTextContrastRatio: report.minTextContrastRatio, callerRuntimeStillOpen: runtime.browser.isConnected(), explicitCarrierCount: explicit.length });
  }
  assert.equal(externalRequests.length, 0);
  await fs.writeFile(`${directory}/carrier_runtime_checks.json`, JSON.stringify({ checks, externalRequests }, null, 2));
} finally { await runtime.browser.close(); }
