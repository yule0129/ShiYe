"""Layout-corpus-only source/style stratification with indivisible provenance groups."""
import hashlib
from collections import Counter,defaultdict
import numpy as np
from PIL import Image
import cv2
from scipy.optimize import milp,Bounds,LinearConstraint
from scipy.sparse import lil_matrix


def style_stratum(item):
    title=' '.join([str(item.get('title','')),*map(str,item.get('tags',[]))]).lower()
    for name,terms in [('kraft',('牛皮','复古','撕纸')),('denim',('丹宁','牛仔')),('film',('胶片','暗房')),('editorial',('杂志','极简')),('dopamine',('多巴胺','糖果'))]:
        if any(t in title for t in terms):return name
    with Image.open(item['path']) as image:
        image=image.convert('RGB');image.thumbnail((80,100));a=np.asarray(image)
    border=np.concatenate([a[:5].reshape(-1,3),a[-5:].reshape(-1,3),a[:,:5].reshape(-1,3),a[:,-5:].reshape(-1,3)])
    hsv=cv2.cvtColor(border[None],cv2.COLOR_RGB2HSV)[0];h,s,v=np.median(hsv,axis=0)
    return 'dark' if v<85 else 'light_neutral' if s<38 else 'warm_paper' if h<40 or h>166 else 'cool_paper' if h>78 else 'colourful'


def assign(records,metadata):
    by_id={r['id']:r for r in metadata};parent=list(range(len(records)))
    def find(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    seen={}
    for i,r in enumerate(records):
        m=by_id[r['id']];keys=[]
        for field in ('author_id','note_id','group'):
            if m.get(field):keys.append((r['source'],field,str(m[field])))
        if r.get('sha256'):keys.append(('sha256',r['sha256']))
        for key in keys:
            if key in seen:union(i,seen[key])
            else:seen[key]=i
        r['originalSplit']=r['split'];r['styleStratum']=style_stratum(m)
        r['sourceAuthorId']=m.get('author_id');r['sourceNoteId']=m.get('note_id');r['sourceGroup']=m.get('group');r['imageDHash']=m.get('dhash')
    near_pairs=[]
    for i,r in enumerate(records):
        a=by_id[r['id']]
        if not a.get('dhash'):continue
        for j in range(i):
            b=by_id[records[j]['id']]
            if not b.get('dhash'):continue
            ratio_a=a['width']/a['height'];ratio_b=b['width']/b['height']
            if abs(ratio_a/ratio_b-1)<.08 and (int(a['dhash'],16)^int(b['dhash'],16)).bit_count()<=5:
                union(i,j);near_pairs.append((i,j))
    groups=defaultdict(list)
    for i in range(len(records)):groups[find(i)].append(i)
    splits=['train','val','test'];usable=[i for i,r in enumerate(records) if r['usable']];n=len(usable)
    target_val=max(35,round(n*.15));target_test=max(40,round(n*.17));targets=np.array([n-target_val-target_test,target_val,target_test],float);ratios=targets/max(1,n)
    strata=sorted({(r['source'],r['styleStratum']) for r in records if r['usable']});si={s:i for i,s in enumerate(strata)}
    active=[ids for ids in groups.values() if any(records[i]['usable'] for i in ids)];g=len(active);k=len(strata);counts=np.zeros((g,k))
    for j,ids in enumerate(active):
        for i in ids:
            if records[i]['usable']:counts[j,si[(records[i]['source'],records[i]['styleStratum'])]]+=1
    nvar=g*3+2*k*3;A=lil_matrix((g+k*3+3,nvar));lo=np.zeros(A.shape[0]);hi=np.zeros_like(lo);cost=np.zeros(nvar)
    for j,ids in enumerate(active):
        A[j,j*3:j*3+3]=1;lo[j]=hi[j]=1
        ident='|'.join(sorted(records[i]['id'] for i in ids))
        for s in range(3):cost[j*3+s]=int(hashlib.sha256((ident+splits[s]).encode()).hexdigest()[:8],16)/2**32*1e-6
    for t in range(k):
        for s in range(3):
            row=g+t*3+s;A[row,s:g*3:3]=counts[:,t];p=g*3+2*(t*3+s);A[row,p]=-1;A[row,p+1]=1;lo[row]=hi[row]=counts[:,t].sum()*ratios[s];cost[p:p+2]=1/np.sqrt(1+counts[:,t].sum())
    for s in range(3):
        row=g+3*k+s;A[row,s:g*3:3]=counts.sum(axis=1);lo[row]=[max(1,min(n*.5,n-75)),35,40][s];hi[row]=np.inf
    integrality=np.zeros(nvar);integrality[:g*3]=1;upper=np.full(nvar,np.inf);upper[:g*3]=1
    result=milp(cost,integrality=integrality,bounds=Bounds(np.zeros(nvar),upper),constraints=LinearConstraint(A.tocsr(),lo,hi),options={'time_limit':25,'mip_rel_gap':.01})
    if result.x is None:raise RuntimeError(f'Cannot assign group-isolated val>=35/test>=40: usable={n}; {result.message}')
    labels={}
    for j,ids in enumerate(active):labels[find(ids[0])]=splits[int(np.argmax(result.x[j*3:j*3+3]))]
    for root,ids in groups.items():
        ident='|'.join(sorted(records[i]['id'] for i in ids));gid=hashlib.sha256(ident.encode()).hexdigest()[:20]
        if root not in labels:
            v=int(gid[:8],16)/2**32;labels[root]='train' if v<.68 else 'val' if v<.83 else 'test'
        for i in ids:records[i]['split']=labels[root];records[i]['splitGroup']=gid
    leakage={field:0 for field in ('author_id','note_id','group','sha256')}
    for field in leakage:
        value_splits=defaultdict(set)
        for r in records:
            val=(r.get('sha256') if field=='sha256' else by_id[r['id']].get(field))
            if val:value_splits[(r['source'] if field!='sha256' else '',str(val))].add(r['split'])
        leakage[field]=sum(len(v)>1 for v in value_splits.values())
    if any(leakage.values()):raise RuntimeError(f'Group leakage: {leakage}')
    return {'method':'MILP source × title-tags/paper-palette-style stratification; author, note, source group, exact hash and near-duplicate components kept indivisible','layoutOnly':True,'upstreamManifestOrFoldersModified':False,'styleLabelsAreAppearanceProxies':True,'groupCount':len(groups),'usableGroupCount':g,'solverStatus':int(result.status),'groupLeakageCounts':leakage,'nearDuplicatePairs':len(near_pairs),'crossSplitNearDuplicatePairs':sum(records[i]['split']!=records[j]['split'] for i,j in near_pairs),'usableBySourceStyleSplit':dict(Counter('|'.join([r['source'],r['styleStratum'],r['split']]) for r in records if r['usable']))}
