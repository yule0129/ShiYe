/** Local font resources plus the shared design contract. */
import {FONT_NAMES} from '../../shared/plogLayout.mjs';
export {PAGE,TYPE_SCALE,DESIGN_BUDGET,THEMES} from '../../shared/plogLayout.mjs';
export function fontDeclarations(fontURL) {
  return FONT_NAMES.map(name => `@font-face{font-family:'${name.replace('-Regular', '')}';src:url('${fontURL(name)}');font-display:block}`).join('\n');
}
export function escapeHTML(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
