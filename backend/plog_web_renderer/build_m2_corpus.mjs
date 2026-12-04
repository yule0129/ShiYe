/** Capture normal M1 DOM and controlled CSS counterfactuals without editing M1. */
import fs from 'node:fs/promises';
import {chromium} from 'playwright';
import {renderLayouts} from './render_v4_html.mjs';
const layouts=JSON.parse(await fs.readFile(process.argv[2],'utf8'));
const styles={
 white:`#page{background:#fff!important;color:#292929!important}.grain,.bleed,.torn,.gridpaper{display:none!important}.journal{background:#fff!important;color:#292929!important}.title,.note{color:#292929!important}`,
 small_photos:`.photo{scale:.52!important}#rough,#calendar{opacity:.25!important}`,
 low_contrast:`.title,.journal,.note,.rec{opacity:.18!important;filter:blur(1.4px)!important}`,
 rigid_frames:`.photo{transform:none!important;border:14px solid #fff!important;box-shadow:none!important}#rough,.tape,.pin{visibility:hidden!important}`,
 split_tone:`.photo img{filter:sepia(.4) hue-rotate(42deg) saturate(1.4)!important}.photo:nth-of-type(2n) img{filter:sepia(.3) hue-rotate(-36deg) saturate(1.5)!important}`,
 flat_material:`.grain,.torn,#rough,.tape,.pin{visibility:hidden!important}.photo{box-shadow:none!important;border:10px solid #eeeeee!important;transform:none!important}`,
};
const launch=chromium.launch.bind(chromium);
chromium.launch=async options=>{
 const browser=await launch(options),newContext=browser.newContext.bind(browser);
 browser.newContext=async config=>{
  const context=await newContext(config),newPage=context.newPage.bind(context);
  context.newPage=async()=>{
   const page=await newPage(),screenshot=page.screenshot.bind(page);
   page.screenshot=async config=>{
    const result=await screenshot(config);
    const layout=layouts.find(l=>l.output===config.path);
    if(!layout)return result;
    await fs.writeFile(config.path.replace('.png','.dom.html'),await page.content());
    const thumbnail=await page.addStyleTag({content:'#page{transform:scale(.5);transform-origin:top left}'});
    for(const kind of layout.negativeTypes){
     const tag=await page.addStyleTag({content:styles[kind]});
     await screenshot({...config,clip:{x:0,y:0,width:450,height:600},path:config.path.replace('.png',`__${kind}.png`)});
     await tag.evaluate(el=>el.remove());
    }
    await thumbnail.evaluate(el=>el.remove());
    return result;
   };return page;
  };return context;
 };return browser;
};
await renderLayouts(layouts);
