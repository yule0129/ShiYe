/** Browser and server consume the same pure geometry contract. */
import {escapeHTML} from './tokens.mjs';
import {smartAperture} from '../../shared/plogLayout.mjs';
export {blueprint,smartAperture,pocket} from '../../shared/plogLayout.mjs';
export function renderPhoto({ photo, sourceIndex }, slot, index, layout, local) {
  const polaroid = index === 0 || index === 4;
  const stamp = index === 2 && !(photo.faces ?? []).length;
  const border = stamp ? 12 : polaroid ? 9 : index % 2 ? 2 : 0;
  const footer = polaroid ? 35 : border, aperture = smartAperture(photo, slot, border, footer);
  // Mirroring frames does not mirror faces inside the source. Reserve a small
  // inset for asymmetric face positions while preserving the aperture aspect.
  const inset = layout.mirror && photo.faces?.length
    ? Math.min(1,Math.max(.96,150.5/Math.min(aperture.w,aperture.h))) : 1;
  aperture.w*=inset;aperture.h*=inset;
  const x = slot.x + (slot.w - aperture.w - border * 2) / 2;
  const y = slot.y + (slot.h - aperture.h - border - footer) / 2;
  const angle = [-2, 2, -1.5, 2.5, -2, 1.5][index]*(layout.mirror?-1:1);
  return `<figure class="photo ${stamp ? 'stamp' : ''}" data-index="${sourceIndex}" style="left:${x}px;top:${y}px;transform:rotate(${angle}deg);padding:${border}px ${border}px ${footer}px;width:${aperture.w}px;height:${aperture.h}px">
    <img src="${local(photo.path)}" data-faces='${escapeHTML(JSON.stringify(photo.faces ?? []))}' style="width:${aperture.w}px;height:${aperture.h}px;object-position:${aperture.position}">
    ${polaroid ? `<figcaption>${escapeHTML(layout.photoLabels?.[sourceIndex] ?? '')}</figcaption>` : ''}</figure>`;
}
