"""Traceable train-reference retrieval, followed by constrained geometric repair."""
from pathlib import Path
from functools import lru_cache
import json,math
import numpy as np
from scipy.optimize import linear_sum_assignment
PATH=Path(__file__).resolve().parents[2]/'dataset/plog_exemplars_hq/layout_prototypes.json'
@lru_cache(maxsize=1)
def bank():return json.loads(PATH.read_text())['prototypes'] if PATH.is_file() else []
def retrieve(photos,style):
 n=len(photos);bucket=(3,4) if n<=4 else (5,6) if n<=6 else (7,8);query=sorted(math.log(p.ratio) for p in photos);ranked=[]
 for p in bank():
  if tuple(p['bucket'])!=bucket:continue
  b=p['boxes'];ratios=sorted(math.log(x[2]/x[3]) for x in b);q=np.interp(np.linspace(0,1,len(ratios)),np.linspace(0,1,n),query);aspect=float(np.mean((q-ratios)**2));hero=b[0];centers=np.array([[r[0]+r[2]/2,r[1]+r[3]/2] for r in b]);areas=sorted([r[2]*r[3] for r in b],reverse=True);contrast=areas[0]/max(1e-8,areas[1]);diagonal=float(abs(np.corrcoef(centers.T)[0,1])) if len(b)>2 else 0
  style_cost={'denim_cloud':hero[0]+hero[1], 'kraft_torn':1-diagonal,'editorial_magazine':max(0,2.5-contrast)/2.5,'film_polaroid':float(np.std(centers[:,0])),'dopamine_collage':1-float(np.std(centers)*2)}[style]
  ranked.append((aspect+.18*abs(n-len(b))+.25*style_cost,p))
 return [{**p,'retrievalDistance':float(d)} for d,p in sorted(ranked,key=lambda x:x[0])[:3]]
def assigned_anchors(proto,photos,hero):
 refs=proto['boxes'];order=[hero]+[i for i in range(len(photos)) if i!=hero];available=refs[1:];pairs={hero:refs[0]}
 if available:
  cost=np.array([[abs(math.log(photos[i].ratio/(b[2]/b[3]))) for b in available] for i in order[1:]])
  rr,cc=linear_sum_assignment(cost)
  for r,c in zip(rr,cc):pairs[order[r+1]]=available[c]
 for i in order:
  if i not in pairs:pairs[i]=refs[i%len(refs)]
 return {i:(40+(b[0]+b[2]/2)*640,125+(b[1]+b[3]/2)*730) for i,b in pairs.items()}
def caption_pockets(proto,count):
 boxes=[(40+b[0]*640,125+b[1]*730,b[2]*640,b[3]*730) for b in proto['boxes']];chosen=[]
 def overlap(a,b):return max(0,min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0]))*max(0,min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1]))
 candidates=[(x,y,150,100) for y in range(115,827,24) for x in range(24,551,24)]
 for _ in range(count):
  valid=[b for b in candidates if not any(overlap(b,c)>0 for c in chosen)]
  if not valid:break
  b=min(valid,key=lambda a:sum(overlap(a,b) for b in boxes)/15000+.12*min(a[0]/720,(720-a[0]-a[2])/720)+.025*abs(a[1]-470)/470)
  chosen.append(b)
 return [(x,y,w) for x,y,w,h in chosen]


def caption_pockets_v31(proto,heights,style):
 """Pack variable-height text corridors against train-reference photo regions."""
 refs=proto['boxes'] if proto else []
 boxes=[(25+b[0]*670,110+b[1]*815,b[2]*670,b[3]*815) for b in refs];chosen=[]
 def overlap(a,b):return max(0,min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0]))*max(0,min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1]))
 for j,height in enumerate(heights):
  candidates=[(x,y,150,height) for x in (20,200,370,550) for y in range(108,round(938-height),16)]
  valid=[b for b in candidates if not any(overlap((b[0]-6,b[1]-7,b[2]+12,b[3]+14),c)>0 for c in chosen)]
  if not valid:raise ValueError('Text cannot fit these safe journal pockets; shorten a note.')
  # Reward connected side corridors to leave generous connected photo surfaces.
  def cost(a):
   x,y,w,h=a;photo=sum(overlap(a,b) for b in boxes)/(w*h);side=0 if x in (20,550) else .65
   prefer=(j%2==0 and x==20) or (j%2==1 and x==550)
   spacing=sum(max(0,1-abs(y-c[1])/160)*.22 for c in chosen)
   return photo*.45+side+spacing+.10*(not prefer)+.03*abs(y-(130+((j//2)*220)))/800
  b=min(valid,key=cost);chosen.append(b)
 return [(x,y) for x,y,w,h in chosen]
