"""Plot recorded curriculum/loss/validation/gate values; no invented observations."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from PIL import Image,ImageDraw
from backend.models.parametric_plog_engine import font
r=json.loads((ROOT/'results/plog_training_report.json').read_text());h=r['curriculumSchedule'];g=r['certifiedGateLog']
panels=[('Curriculum weights',[('base',[x['weights'][0] for x in h]),('fine',[x['weights'][1] for x in h]),('preference',[x['weights'][2] for x in h])],0,1),('Validation correlations',[('overall',[x['validation']['pearson'] for x in h]),('safe',[x['validation']['safeCandidates']['pearson'] for x in h])],0,1),('Actual component loss',[('base',[x['baseLoss'] for x in h]),('fine',[x['fineLoss'] for x in h]),('preference',[x['preferenceLoss'] for x in h])],0,None),('Paired-bootstrap delta lower bounds',[('Pearson LCB',[x['deltaPearsonLCB'] for x in g]),('Win-rate LCB',[x['deltaWinRateLCB'] for x in g])],None,.02)]
im=Image.new('RGB',(1280,800),'#fafaf7');d=ImageDraw.Draw(im)
for j,(title,series,low,high) in enumerate(panels):
 x=60+j%2*620;y=60+j//2*370;w=530;hh=245;values=[v for _,v in series];lo=min(min(a) for a in values)*1.1 if low is None else low;hi=max(max(a) for a in values)*1.1 if high is None else high
 d.text((x,y-30),title,font=font(20),fill='#262626');d.rectangle((x,y,x+w,y+hh),outline='#bbb')
 for tick in range(5):
  yy=y+hh-tick/4*hh;d.line((x,yy,x+w,yy),fill='#e2e2dc');d.text((x-48,yy-6),f'{lo+(hi-lo)*tick/4:.2f}',font=font(11),fill='#555')
 for k,(label,arr) in enumerate(series):
  color=['#365f87','#b06235','#56834e'][k];pts=[(x+((g[i]['epoch']-1)/29 if j==3 else i/(len(arr)-1))*w,y+hh-(v-lo)/(hi-lo)*hh) for i,v in enumerate(arr)];d.line(pts,fill=color,width=2);d.text((x+k*160,y+hh+18),label,font=font(13),fill=color)
 for t in (0,7,19,29):d.text((x+t/29*w-7,y+hh+43),str(t+1),font=font(11),fill='#666')
 d.text((x+210,y+hh+58),'epoch',font=font(11),fill='#666')
im.save(ROOT/'results/plog_v3/curriculum_and_gate_curves.png')
