/** Material-only layers: no displacement or tonal filter may touch image/type. */
export const MATERIAL_CSS = `
  .grain{position:absolute;inset:0;z-index:1;pointer-events:none;opacity:.06;background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.72 .14' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E")}
  .warm_paper .grain,.sunny_calendar .grain{opacity:.035;background-size:144px 144px;mix-blend-mode:multiply}
  .dark_chalkboard:before{content:'';position:absolute;inset:0;background:radial-gradient(ellipse at 12% 70%,#b4c8b308,transparent 65%),linear-gradient(135deg,#00000008,transparent 45%,#00000012);z-index:1;pointer-events:none}
  .bleed{position:absolute;inset:0;background-position:center;background-size:cover;z-index:0}
  .blur_cinema .bleed{filter:blur(34px) brightness(.36);transform:scale(1.12)}
  .blur_cinema .bleed::after{content:"";position:absolute;inset:0;background:rgba(18,20,24,.36)}
  .gridpaper{position:absolute;left:22px;top:25px;width:575px;height:1145px;background-color:#eeeade;background-image:linear-gradient(#82938933 1px,transparent 1px),linear-gradient(90deg,#82938933 1px,transparent 1px);background-size:25px 25px;transform:rotate(-1deg)}
  .torn{position:absolute;inset:22px;background:color-mix(in srgb,var(--paper) 35%,#ece2c8);clip-path:polygon(0 0,20% .4%,40% 0,60% .5%,80% 0,100% .4%,99.6% 35%,100% 65%,99.7% 100%,75% 99.6%,50% 100%,25% 99.6%,0 100%,.4% 60%);filter:drop-shadow(1px 4px 3px #0002)}
  .photo{box-sizing:content-box;position:absolute;margin:0;z-index:3;background:#f7f4ec;line-height:0;box-shadow:0 2px 3px rgba(18,16,14,.18),0 12px 26px rgba(18,16,14,.13)}
  .photo img{display:block;object-fit:cover}
  .photo.stamp{-webkit-mask:radial-gradient(6px at 0 50%,transparent 95%,#000 100%) 0 / 100% 18px repeat-y,radial-gradient(6px at 100% 50%,transparent 95%,#000 100%) 100% / 100% 18px repeat-y;mask-composite:intersect}
  .washi-tape{position:absolute;width:105px;height:25px;opacity:.78;background:repeating-linear-gradient(45deg,#b9a68e99 0 3px,#d8c8ad99 3px 7px);clip-path:polygon(2% 0,98% 0,96% 18%,100% 35%,97% 52%,100% 78%,97% 100%,1% 100%,4% 75%,0 52%,4% 30%);filter:url(#sw-wobble)}
  .text-block.carrier-sticky,.note.carrier-sticky{background:repeating-linear-gradient(transparent 0 32px,#b8aa7844 33px 34px),#f4ebc8!important;padding:14px!important;box-shadow:0 3px 9px #332a1714}
  .carrier-sticky:before{content:'';position:absolute;top:-9px;left:35%;width:65px;height:18px;background:repeating-linear-gradient(35deg,#c2b69144 0 3px,#e3d9ba55 3px 6px);opacity:.65;transform:rotate(-3deg)}
  .text-block.carrier-receipt,.note.carrier-receipt{background:linear-gradient(90deg,transparent 49.5%,#d6d3c633 50%,transparent 50.5%),#f2f1eb!important;padding:14px!important;box-shadow:0 2px 3px #26211b12,0 6px 16px #26211b0d;-webkit-mask:radial-gradient(3px at 50% 0,transparent 95%,#000 100%) 0 / 14px 100% repeat-x,radial-gradient(3px at 50% 100%,transparent 95%,#000 100%) 0 / 14px 100% repeat-x;mask-composite:intersect;border-top:1px dashed #aaa79d;border-bottom:1px dashed #aaa79d}
  .music{position:absolute;z-index:6;left:625px;top:1060px;width:235px;height:90px;border:1px solid #ffffff22;border-radius:12px;background:#ffffff12;backdrop-filter:blur(14px);padding:14px;color:#FAF8F4;font:21px Caveat}
  .mirrored figcaption{left:auto;right:12px}
  .mirrored .gridpaper{left:303px;transform:rotate(1deg)}
  .mirrored .music{left:40px}
  .palette-1 .bleed{filter:blur(34px) brightness(.34) sepia(.12)}
  .palette-2 .bleed{filter:blur(34px) brightness(.34) hue-rotate(8deg)}
  .sky_bleed.palette-1 .bleed,.sky_bleed.palette-2 .bleed{filter:saturate(.88)}
  .track{margin-top:12px;height:2px;background:#ffffff55}.track:before{content:'▶';position:absolute;left:108px;top:53px}
`;
export function materialMarkup(theme, background) {
  return `<svg width="0" height="0" style="position:absolute"><defs>
    <filter id="sw-wobble" x="-5%" y="-5%" width="110%" height="110%">
      <feTurbulence type="fractalNoise" baseFrequency=".025" numOctaves="2" seed="7" result="noise"/>
      <feGaussianBlur in="noise" stdDeviation=".8" result="smoothNoise"/>
      <feDisplacementMap in="SourceGraphic" in2="smoothNoise" scale="2.2" xChannelSelector="R" yChannelSelector="G"/>
    </filter></defs></svg>${background}
    ${theme === 'bw_editorial' ? '<div class="gridpaper"></div>' : ''}
    ${theme === 'warm_paper' ? '<div class="torn"></div>' : ''}<div class="grain"></div>`;
}
