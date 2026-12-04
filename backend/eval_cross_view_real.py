"""Read-only evaluation of sealed cross-view and person models on real photos."""
from __future__ import annotations
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
import torch
import torch.nn.functional as F
from scipy.stats import rankdata
from backend.models.photo_analyzer import load_story_model, detect_faces
from backend.models.album_inference import (
    PersonEdgeGAT, load_album_model, infer_people, pixel_descriptor,
    person_feature, person_crops, crop_region,
)

SEALED = ['e2e_ca_event_net.pt', 'person_edge_gat.pt',
          'face_detection_yunet_2023mar.onnx', 'plog_v4_critic.pt', 'plog_style_layout_net.pt']
RELATIONS = ['redundant', 'popout', 'bts', 'reverse_180']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n')


def box(value):
    if len(value) != 4:
        raise ValueError('ROI must be normalized [x,y,w,h]')
    x, y, w, h = map(float, value)
    if not all(np.isfinite([x,y,w,h])) or min(x,y)<0 or min(w,h)<=0 or x+w>1.00001 or y+h>1.00001:
        raise ValueError(f'Invalid normalized ROI: {value}')
    return [x,y,w,h]


def load_data(directory, smoke):
    if smoke:
        names = ['market_stall','half_finished','friends_group','market_wide_alt','rain_cafe','oct_sunset']
        photos = [{'id':n,'path':ROOT/'public/photos'/f'{n}.jpg','event_id':None,'persons':[]} for n in names]
        return photos, [], 'unlabelled repository examples; no event or identity ground truth'
    documents = []
    for file in sorted(directory.glob('event_*/labels.json')):
        document = json.loads(file.read_text())
        if document.get('schemaVersion') != 1:
            raise ValueError(f'{file}: schemaVersion must be 1')
        documents.append((file, document))
    if not documents:
        raise ValueError(f'No event_*/labels.json in {directory}; see README.md; no real metrics generated')
    photos, explicit = [], []
    for file, document in documents:
        event = document.get('event_id',file.parent.name)
        for row in document.get('photos',[]):
            record = dict(row)
            path = (file.parent/record['file']).resolve()
            if not path.is_relative_to(directory.resolve()) or not path.is_file():
                raise ValueError(f'Photo missing or outside data directory: {path}')
            record.update(path=path,event_id=record.get('event_id',event))
            if not record.get('id') or not record.get('event_id'):
                raise ValueError('Every photo needs a globally unique id and true event_id')
            for observation in record.get('persons',[]):
                if not observation.get('id') or observation.get('role') not in ('gallery','probe','ignore'):
                    raise ValueError('Person observation needs unique id and role gallery/probe/ignore')
                if observation['role'] != 'ignore' and not observation.get('person_id'):
                    raise ValueError('Evaluated observations need a global person_id')
                observation['head_box'] = box(observation['head_box'])
                if 'torso_box' in observation:
                    observation['torso_box'] = box(observation['torso_box'])
                if observation.get('view') not in ('front','side','back','occluded'):
                    raise ValueError('view must be front/side/back/occluded')
            photos.append(record)
        explicit.extend(document.get('event_pairs',[]))
    for filename in (directory/'pairs.json',):
        if filename.exists():
            explicit.extend(json.loads(filename.read_text())['event_pairs'])
    if len({p['id'] for p in photos}) != len(photos):
        raise ValueError('Photo ids must be globally unique')
    ids = {p['id']: p for p in photos}
    seen = set()
    for pair in explicit:
        a,b = pair['a'],pair['b']
        if a not in ids or b not in ids or a==b:
            raise ValueError('Pair references missing or identical photos')
        key=tuple(sorted((a,b)))
        if key in seen:
            raise ValueError('Duplicate pair annotation')
        seen.add(key)
        expected=ids[a]['event_id']==ids[b]['event_id']
        if type(pair['same_event']) is not bool or pair['same_event'] != expected:
            raise ValueError('Pair same_event must agree with true event_id')
    observations=[o['id'] for p in photos for o in p.get('persons',[])]
    if len(set(observations))!=len(observations):
        raise ValueError('Person observation ids must be globally unique')
    if len(photos)<2:
        raise ValueError('Need at least two original photos')
    return photos, explicit, 'manual event IDs and globally consistent person IDs; no labels used as model inputs'


def timestamp(photo, image):
    value = photo.get('timestamp')
    if value:
        return datetime.fromisoformat(value.replace('Z','+00:00')).timestamp(), 'annotation'
    value = image.getexif().get(36867)
    if value:
        return datetime.strptime(value,'%Y:%m:%d %H:%M:%S').timestamp(), 'EXIF_unspecified_timezone'
    return None, 'missing'


@torch.inference_mode()
def event_scores(model, images, device):
    """Same 224px normalization and sealed encode/forward API as album_pair_rows.

    Encode each image once; batch pair heads to avoid quadratic image duplication.
    """
    start=time.perf_counter()
    x=torch.from_numpy(np.stack([np.asarray(im.resize((224,224),Image.Resampling.BILINEAR)) for im in images])).to(device=device,dtype=torch.float32).permute(0,3,1,2)/255
    x=(x-x.new_tensor([.485,.456,.406])[None,:,None,None])/x.new_tensor([.229,.224,.225])[None,:,None,None]
    chunks=[model.encode_hierarchy(x[i:i+8]) for i in range(0,len(x),8)]
    enc=tuple(torch.cat([c[k] for c in chunks]) for k in range(3))
    if device=='mps': torch.mps.synchronize()
    encode_ms=(time.perf_counter()-start)*1000
    pairs=[(a,b) for a in range(len(images)) for b in range(a+1,len(images))]
    rows=[]
    for begin in range(0,len(pairs),32):
        batch=pairs[begin:begin+32];left,right=zip(*batch)
        start=time.perf_counter()
        affinity,relation,*_=model.forward_encoded(tuple(t[list(left)] for t in enc),tuple(t[list(right)] for t in enc),x[list(left)],x[list(right)])
        probs=affinity.sigmoid().cpu().tolist(); rel=relation.softmax(-1).cpu().tolist()
        elapsed=(time.perf_counter()-start)*1000
        for (a,b),score,r in zip(batch,probs,rel):
            rows.append({'a_index':a,'b_index':b,'score':float(score),'relationProbabilities':r,
                         'pairHeadAmortizedMs':elapsed/len(batch)})
    return rows, encode_ms


def binary_metrics(rows, threshold, labelled):
    valid=[r for r in rows if labelled and r.get('truth') is not None and r.get('value') is not None]
    if not valid:
        return {'count':0,'rocAuc':None,'precision':None,'recall':None,'f1':None,'reason':'no labelled eligible pairs'}
    y=[int(r['truth']) for r in valid];scores=[r['value'] for r in valid]
    pred=[s>=threshold for s in scores]
    tp=sum(t and p for t,p in zip(y,pred));fp=sum(not t and p for t,p in zip(y,pred));fn=sum(t and not p for t,p in zip(y,pred))
    p=tp/(tp+fp) if tp+fp else 0.;r=tp/(tp+fn) if tp+fn else 0.;f=2*p*r/(p+r) if p+r else 0.
    positives=sum(y);negatives=len(y)-positives
    auc=(sum(rankdata(scores)[np.asarray(y,dtype=bool)])-positives*(positives+1)/2)/(positives*negatives) if positives and negatives else None
    return {'count':len(y),'positiveCount':sum(y),'negativeCount':len(y)-sum(y),
            'rocAuc':float(auc) if auc is not None else None,
            'aucUnavailableReason':None if len(set(y))==2 else 'requires both positive and negative pairs',
            'precision':float(p),'recall':float(r),'f1':float(f),'threshold':threshold}


def cluster_metrics(truth, predicted):
    """ARI and arithmetic-normalized mutual information from the contingency table."""
    _,a=np.unique(truth,return_inverse=True);_,b=np.unique(predicted,return_inverse=True)
    table=np.zeros((max(a)+1,max(b)+1),dtype=np.float64)
    np.add.at(table,(a,b),1)
    row=table.sum(1);col=table.sum(0);n=table.sum()
    choose=lambda v:np.sum(v*(v-1)/2)
    expected=choose(row)*choose(col)/(n*(n-1)/2) if n>1 else 0
    denominator=(choose(row)+choose(col))/2-expected
    ari=(choose(table)-expected)/denominator if abs(denominator)>1e-12 else 1.
    joint=table/n;marginal=(row/n)[:,None]*(col/n)[None,:];nz=joint>0
    mi=np.sum(joint[nz]*np.log(joint[nz]/marginal[nz]))
    entropy=lambda p:-np.sum(p[p>0]*np.log(p[p>0]))
    total_entropy=entropy(row/n)+entropy(col/n)
    nmi=2*mi/total_entropy if total_entropy>1e-12 else 1.
    return float(ari),float(nmi)


def clustering(photos, rows, threshold, smoke):
    parents=list(range(len(photos)))
    def find(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]];i=parents[i]
        return i
    for row in rows:
        if row['score']>=threshold:
            parents[find(row['a_index'])]=find(row['b_index'])
    predicted=[find(i) for i in range(len(photos))]
    truth=[p.get('event_id') for p in photos]
    eligible=not smoke and len(set(truth))>=2
    ari,nmi=cluster_metrics(truth,predicted) if eligible else (None,None)
    return {'ari':ari,
            'nmi':nmi,
            'reason':None if eligible else 'requires real labels from at least two events',
            'assignments':dict(zip([p['id'] for p in photos],predicted)),
            'method':'connected components of all model affinity edges at the predeclared threshold'}


def iou(a,b):
    x=max(a[0],b[0]);y=max(a[1],b[1]);w=max(0,min(a[0]+a[2],b[0]+b[2])-x);h=max(0,min(a[1]+a[3],b[1]+b[3])-y)
    inter=w*h
    return inter/max(1e-12,a[2]*a[3]+b[2]*b[3]-inter)


@torch.inference_mode()
def people_scores(model, photos, images, threshold, smoke):
    # Production detector + model graph, including genuine missed detections.
    start=time.perf_counter()
    automatic=infer_people(model,[(im,{'id':p['id']}) for p,im in zip(photos,images)])
    auto_ms=(time.perf_counter()-start)*1000
    nodes=[]
    for idx,(photo,image) in enumerate(zip(photos,images)):
        for o in photo.get('persons',[]):
            if o['role']=='ignore':continue
            head,torso=person_crops(image,o['head_box'])
            if o.get('torso_box'):torso=crop_region(image,o['torso_box'])
            nodes.append({**o,'photo_index':idx,'photoId':photo['id'],'feature':person_feature(head,torso)})
    region_count=len(nodes)
    start=time.perf_counter()
    logits=None
    if nodes:
        logits=model(torch.stack([n['feature'] for n in nodes])[None],torch.tensor([[n['photo_index'] for n in nodes]])).sigmoid()[0]
    roi_ms=(time.perf_counter()-start)*1000
    predictions=[]
    # Match detector regions to annotation ROIs without using identity labels.
    assigned={};used=set()
    candidates=sorted([(iou(n['head_box'],list(d['box'].values())),i,j) for i,n in enumerate(nodes) for j,d in enumerate(automatic['detections']) if n['photoId']==d['photoId']],reverse=True)
    for overlap,i,j in candidates:
        if overlap>=.3 and i not in assigned and j not in used:
            assigned[i]=automatic['detections'][j];used.add(j)
    for i,node in enumerate(nodes):
        if node['role']!='probe':continue
        gallery=[j for j,g in enumerate(nodes) if g['role']=='gallery' and g['photo_index']!=node['photo_index']]
        if not gallery:
            predictions.append({'id':node['id'],'view':node['view'],'eligible':False,'reason':'no gallery in another photo'})
            continue
        best=max(gallery,key=lambda j:float(logits[min(i,j),max(i,j)]))
        score=float(logits[min(i,best),max(i,best)])
        predicted=nodes[best]['person_id'] if score>=threshold else None
        track=assigned.get(i,{}).get('trackId')
        linked=[j for j in gallery if track is not None and assigned.get(j,{}).get('trackId')==track]
        identities={nodes[j]['person_id'] for j in linked}
        auto_identity=next(iter(identities)) if len(identities)==1 else None
        predictions.append({'id':node['id'],'photoId':node['photoId'],'view':node['view'],'eligible':True,
                            'truth':node['person_id'],'roiPredicted':predicted,'roiCorrect':predicted==node['person_id'],
                            'confidence':score,'galleryObservation':nodes[best]['id'],
                            'autoDetected':i in assigned,'autoPredicted':auto_identity,
                            'autoCorrect':auto_identity==node['person_id']})
    def accuracy(rows,key):
        return sum(r[key] for r in rows)/len(rows) if rows else None
    eligible=[r for r in predictions if r['eligible']]
    difficult=[r for r in eligible if r['view'] in ('back','occluded','side')]
    return {'automaticPipeline':automatic,'automaticPipelineMs':auto_ms,'roiGraphForwardMs':roi_ms,
            'annotatedRegionCount':region_count,
            'manualObservations':[{k:v for k,v in n.items() if k!='feature'} for n in nodes],
            'automaticModelForwardRan':bool(automatic['detections']), 'roiModelForwardRan':logits is not None,
            'eligibleProbeCount':len(eligible),'difficultProbeCount':len(difficult),
            'automaticIdentityAccuracy':accuracy(eligible,'autoCorrect'),
            'backOccludedSideAccuracy':accuracy(difficult,'autoCorrect'),
            'roiAssistedIdentityAccuracy':accuracy(eligible,'roiCorrect'),
            'roiAssistedBackOccludedSideAccuracy':accuracy(difficult,'roiCorrect'),
            'automaticDetectionRecallOnEligibleProbes':accuracy(eligible,'autoDetected'),
            'predictions':predictions,'threshold':threshold,
            'notes':'ROI-assisted scores require manual head/torso regions. Automatic accuracy includes missed detections, rejected matches and ambiguous tracks as failures. Graph cannot-link policy and automatic link threshold 0.5 are unchanged from infer_people. No identities are input to either graph.'}, nodes


def sheet(output, photos, images, events, people, nodes, smoke):
    font_path=ROOT/'public/fonts/LXGWWenKai-Regular.ttf'
    font=ImageFont.truetype(str(font_path),20)
    title_font=ImageFont.truetype(str(font_path),26)
    panels=[]
    if smoke:
        picks=sorted(events,key=lambda r:-r['score'])[:4]
    else:
        good=[r for r in events if r.get('evaluated') and r['correct']]
        bad=[r for r in events if r.get('evaluated') and not r['correct']]
        picks=sorted(good,key=lambda r:-r['score'])[:3]+sorted(bad,key=lambda r:-abs(r['score']-.5))[:3]
    byid={p['id']:i for i,p in enumerate(photos)}
    for r in picks:
        label='未标注，仅验证推理' if smoke else ('成功' if r['correct'] else '失败')
        panels.append((r['a_index'],r['b_index'],None,None,f"事件 {label} | 模型概率 {r['score']:.4f}",f"{r['a']} ↔ {r['b']} | 真值 {r.get('truth')}"))
    lookup={n['id']:n for n in nodes}
    for r in people['predictions']:
        if not r['eligible']:continue
        a=lookup[r['id']];b=lookup[r['galleryObservation']]
        panels.append((a['photo_index'],b['photo_index'],a['head_box'],b['head_box'],
                       f"身份 {r['view']} | ROI概率 {r['confidence']:.4f}",
                       f"自动 {'正确' if r['autoCorrect'] else '失败/漏检'} | ROI {'正确' if r['roiCorrect'] else '失败'}"))
        if len(panels)>=11:break
    if smoke:
        # Show actual detector graph nodes even though their identities are unknown.
        detections=people['automaticPipeline']['detections']
        for a in detections:
            b=next((d for d in detections if d['photoId']!=a['photoId']),None)
            if b:
                edge=next((m for m in people['automaticPipeline']['matches'] if {m['from'],m['to']}=={a['boxId'],b['boxId']}),None)
                panels.append((byid[a['photoId']],byid[b['photoId']],list(a['box'].values()),list(b['box'].values()),
                               '真实检测节点；身份未标注',f"图匹配概率 {edge['confidence']:.4f}" if edge else '未形成图匹配边；不编造匹配置信度'))
                break
    height=100+max(1,len(panels))*390
    canvas=Image.new('RGB',(1240,height),'#f5f5f2');draw=ImageDraw.Draw(canvas)
    draw.text((24,18),'冒烟测试 · 非真机指标' if smoke else '真实跨视角与身份评测 · 成功及失败案例',font=title_font,fill='#222222')
    for row,(a,b,ba,bb,label,detail) in enumerate(panels):
        y=92+row*390
        for col,(index,roi) in enumerate([(a,ba),(b,bb)]):
            image=ImageOps.contain(images[index],(580,285));x=25+col*620+(580-image.width)//2
            canvas.paste(image,(x,y))
            if roi:
                xx,yy,w,h=roi;draw.rectangle((x+xx*image.width,y+yy*image.height,x+(xx+w)*image.width,y+(yy+h)*image.height),outline='#db6b45',width=3)
        if ba and bb and not smoke:draw.line((540,y+145,700,y+145),fill='#db6b45',width=3)
        draw.text((25,y+292),label,font=font,fill='#242424');draw.text((25,y+323),detail,font=font,fill='#555555')
    if not panels:draw.text((25,110),'没有可展示的标注配对；请补充 labels.json。',font=font,fill='#333333')
    canvas.save(output,quality=92)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,default=ROOT/'dataset/real_cross_view_eval')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'results/cross_view_real')
    parser.add_argument('--smoke-test',action='store_true')
    parser.add_argument('--device',choices=['cpu','mps'],default='cpu')
    parser.add_argument('--event-threshold',type=float,default=.55)
    parser.add_argument('--person-threshold',type=float,default=.5)
    parser.add_argument('--visual-threshold',type=float,default=.8)
    parser.add_argument('--time-window-seconds',type=float,default=30)
    args=parser.parse_args()
    if not all(0<=v<=1 for v in [args.event_threshold,args.person_threshold,args.visual_threshold]) or args.time_window_seconds<=0:
        parser.error('Invalid predeclared threshold')
    torch.set_num_threads(3)
    output=args.output_dir/ 'smoke_test' if args.smoke_test else args.output_dir
    output.mkdir(parents=True,exist_ok=True)
    sealed={name:sha(ROOT/'checkpoints'/name) for name in SEALED}
    dump(output/'sealed_before.json',sealed)
    try:
        start=time.perf_counter()
        photos,explicit,source=load_data(args.data_dir,args.smoke_test)
        images=[];times=[];provenance=[]
        for p in photos:
            with Image.open(p['path']) as im:
                times.append(timestamp(p,im));images.append(ImageOps.exif_transpose(im).convert('RGB'))
            provenance.append({'id':p['id'],'file':str(p['path']),'sha256':sha(p['path']),'event_id':p.get('event_id'),'timestampSource':times[-1][1]})
        if not args.smoke_test and len({p['sha256'] for p in provenance})!=len(provenance):
            raise ValueError('Identical source files found under multiple photo IDs; remove duplicate copies before evaluation')
        model_start=time.perf_counter()
        event=load_story_model(ROOT/'checkpoints/e2e_ca_event_net.pt',args.device)
        person=load_album_model(ROOT/'checkpoints/person_edge_gat.pt',PersonEdgeGAT)
        if person is None:raise RuntimeError('Sealed person checkpoint incompatible or unavailable')
        loading_ms=(time.perf_counter()-model_start)*1000
        rows,encode_ms=event_scores(event,images,args.device)
        visuals=[pixel_descriptor(im) for im in images]
        specified={tuple(sorted((p['a'],p['b']))):p for p in explicit}
        event_rows=[];visual_rows=[];time_rows=[]
        for row in rows:
            a,b=row['a_index'],row['b_index'];pa,pb=photos[a],photos[b];key=tuple(sorted((pa['id'],pb['id'])))
            truth=None if args.smoke_test else pa['event_id']==pb['event_id']
            evaluated=not args.smoke_test and (not specified or key in specified)
            row.update(a=pa['id'],b=pb['id'],truth=truth,evaluated=evaluated,
                       correct=(row['score']>=args.event_threshold)==truth if evaluated else None,
                       predictedRelation=RELATIONS[int(np.argmax(row['relationProbabilities']))])
            event_rows.append({'truth':truth if evaluated else None,'value':row['score']})
            visual_rows.append({'truth':truth if evaluated else None,'value':float(F.cosine_similarity(visuals[a],visuals[b],dim=0))})
            available=times[a][0] is not None and times[b][0] is not None and times[a][1]==times[b][1]
            time_rows.append({'truth':truth if evaluated else None,'value':float(np.exp(-abs(times[a][0]-times[b][0])/args.time_window_seconds)) if available else None})
        people,nodes=people_scores(person,photos,images,args.person_threshold,args.smoke_test)
        total_inference=encode_ms+sum(r['pairHeadAmortizedMs'] for r in rows)
        report={'mode':'smoke_test_not_real_eval' if args.smoke_test else 'real_cross_view_eval',
                'status':'smoke_passed_no_accuracy_claim' if args.smoke_test else 'evaluated',
                'dataSource':source,'photoCount':len(photos),'allInferencePairCount':len(rows),
                'labelledEvaluationPairCount':sum(r['evaluated'] for r in rows),
                'eventMetrics':binary_metrics(event_rows,args.event_threshold,not args.smoke_test),
                'baselines':{'pureVisualPixelDescriptorCosine':binary_metrics(visual_rows,args.visual_threshold,not args.smoke_test),
                             'pureTime':binary_metrics(time_rows,float(np.exp(-1)),not args.smoke_test)},
                'clustering':clustering(photos,rows,args.event_threshold,args.smoke_test),
                'personMetrics':people,'pairs':rows,'inputProvenance':provenance,
                'timing':{'device':args.device,'modelLoadMs':loading_ms,'eventEncodingMs':encode_ms,
                          'eventInferenceTotalMs':total_inference,'amortizedEventPairMs':total_inference/len(rows),
                          'automaticPersonPipelineMs':people['automaticPipelineMs'],
                          'roiGraphForwardMs':people['roiGraphForwardMs']},
                'metricPolicy':'Thresholds declared before evaluation; never optimized on these labels. All event pairs are inferred for clustering; explicit pair lists restrict binary metrics only. Sigmoid outputs are uncalibrated model probabilities. Smoke metrics remain null, not fabricated labels.'}
        sheet(output/'cross_view_matches_sheet.jpg',photos,images,rows,people,nodes,args.smoke_test)
        report['timing']['totalWallMs']=(time.perf_counter()-start)*1000
        report['sealedModelsUnchanged']=all(sha(ROOT/'checkpoints'/name)==value for name,value in sealed.items())
        assert report['sealedModelsUnchanged']
        dump(output/'eval_report.json',report)
        print(json.dumps({'mode':report['mode'],'photoCount':len(photos),'pairs':len(rows),
                          'eventMetrics':report['eventMetrics'],'timing':report['timing'],
                          'personForwardRan':people['automaticModelForwardRan'] or people['roiModelForwardRan'],
                          'sealedModelsUnchanged':report['sealedModelsUnchanged'],'output':str(output)},ensure_ascii=False,indent=2))
    finally:
        after={name:sha(ROOT/'checkpoints'/name) for name in SEALED}
        dump(output/'sealed_after.json',after)
        if sealed!=after:raise RuntimeError('Sealed model checksum changed')


if __name__=='__main__':
    main()
