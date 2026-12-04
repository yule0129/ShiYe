"""M2 whole-page ordinal training with source-isolated validation certification.

Tier labels and CSS degradations are weak supervision, not human judgements.
All test rows remain inaccessible to training, certification and calibration.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import math
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from scipy.optimize import minimize_scalar
from scipy.special import expit
from scipy.stats import rankdata
from torch import nn

from backend.models.plog_v4_brain import (ROOT, THEMES, PRETRAINED, VISUAL_SIZE,
    ContentAwareV4Router, ShiYeV4AestheticCritic, cluster_bootstrap_gate, page_tensor, load_brain)
from backend.render_plog_v4_web_gallery import STORIES
STORIES=dict(STORIES)
STORIES['music']=('听到喜欢的旋律就停了下来，本来只想拍一张，后来连手机也忘了举。照片留得住光，却录不全那一点心动。回去路上还在想刚才的声音，想把节奏记住，也把这个临时遇见的小插曲留在这一页。', '听到喜欢的旋律，就站着多听了一会儿。原本只想拍张照片，后来连手机都忘了举，回去路上还在想刚才那段声音。', ['再听一首吧','这段好好听'])

OUT=ROOT/'results/plog_v4/m2'
CHECKPOINT=ROOT/'checkpoints/plog_v4_critic.pt'
KINDS=['white','small_photos','low_contrast','rigid_frames','split_tone','flat_material']
TEST_EVENTS=['val_autumn_park','val_brunch_cafe','val_graduation_ceremony','val_live_acoustic']
GATE_EVENTS=['val_flea_market','wiki_sup_library','wiki_sup_boardgame']
CAL_EVENTS=['val_botanical_garden','val_sushi_bar']


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,value):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2))


def protected():
    files=list((ROOT/'backend/models').glob('*.py'))+list((ROOT/'backend').glob('train*.py'))
    files += [ROOT/'checkpoints'/n for n in ['e2e_ca_event_net.pt','person_edge_gat.pt','face_detection_yunet_2023mar.onnx','plog_style_layout_net.pt']]
    files += [ROOT/'backend/plog_web_renderer/render_v4_html.mjs']
    return {str(p):digest(p) for p in files if p.name not in ['plog_v4_brain.py','train_plog_v4_critic.py']}


def reference_rows():
    records=[r for r in json.loads((ROOT/'dataset/plog_exemplars_hq/clean_manifest.json').read_text())['images'] if r.get('trainingApproved')]
    leakage={}
    for field in ['author_id','note_id','group','sha256']:
        values=defaultdict(set)
        for r in records:
            if r.get(field):values[(r['source'] if field!='sha256' else '',r[field])].add(r['split'])
        leakage[field]=sum(len(s)>1 for s in values.values())
    if any(leakage.values()):raise RuntimeError(f'Reference split leakage: {leakage}')
    result=[]
    for r in records:
        if digest(r['path'])!=r['sha256']:raise RuntimeError(f'Changed reference {r["id"]}')
        group=r['source']+':'+str(r.get('author_id') or r.get('note_id') or r['group'])
        result.append({'path':r['path'],'split':r['split'],'group':group,'tier':2,
                       'kind':'real','likes':r.get('likes'),'source':r['source'],'id':r['id']})
    return result,leakage


def prepare():
    OUT.mkdir(parents=True,exist_ok=True)
    refs,leakage=reference_rows()
    if (OUT/'corpus.json').exists():
        saved=json.loads((OUT/'corpus.json').read_text())
        if all(Path(r['path']).exists() for r in saved['rows']):return saved
    manifest=json.loads((ROOT/'dataset/multiview_social_benchmark/manifest.json').read_text())
    train_keys=[k for k in manifest['train'] if k.startswith('wiki_') and not k.startswith('wiki_people')][:12]
    if len(train_keys)<12:raise RuntimeError('Need 12 independent training albums')
    jobs=[('train',k,manifest['train'][k]) for k in train_keys]
    jobs += [('gate',k,manifest['val'][k]) for k in GATE_EVENTS]
    jobs += [('calibration',k,manifest['val'][k]) for k in CAL_EVENTS]
    jobs += [('test',k,manifest['val'][k]) for k in TEST_EVENTS]
    seen={r['sha256'] for r in json.loads((ROOT/'dataset/plog_exemplars_hq/clean_manifest.json').read_text())['images']}
    seen_dhash=[];router=ContentAwareV4Router();albums=[];layouts=[];rows=list(refs)
    for index,(split,event,items) in enumerate(jobs):
        paths=[]
        for item in items:
            p=Path(item['path'])
            if not p.exists():continue
            sha=digest(p)
            if sha in seen:continue
            with Image.open(p) as im:
                if min(im.size)<120:continue
                a=np.asarray(im.convert('L').resize((9,8)))
                dh=int(''.join('1' if b else '0' for b in (a[:,1:]>a[:,:-1]).flat),2)
            if any((dh-h).bit_count()<=5 for h in seen_dhash):continue
            seen.add(sha);seen_dhash.append(dh);paths.append(str(p))
            if len(paths)==3+index%4:break
        if len(paths)<3:raise RuntimeError(f'Not enough disjoint images in {event}')
        features,photos=router.analyze(paths)
        eligible=[t for t in THEMES if t!='sky_bleed' or features[11]>0]
        rng=np.random.default_rng(4702+index)
        names=list(rng.choice(eligible,4,replace=False))
        album={'event':event,'split':split,'paths':paths,'features':features.tolist(),'photos':photos,'themes':names}
        albums.append(album)
        scene='food' if any(s in event for s in ['food','cafe','brunch','dinner','sushi']) else 'beach' if 'beach' in event else 'autumn' if 'park' in event else 'music' if 'acoustic' in event else 'people'
        for j,theme in enumerate(names):
            output=OUT/'renders'/f'{split}_{event}_{theme}.png'
            negatives=[KINDS[(index+j+k)%len(KINDS)] for k in range(4)]
            layout={'theme':theme,'photos':photos,'backgroundIndex':next((i for i,p in enumerate(photos) if p['skyEligible']),0),
                    'diary':STORIES[scene][0 if theme in ['dark_chalkboard','bw_editorial','warm_paper'] else 1],
                    'notes':STORIES[scene][2],'photoLabels':[f'今日片段 · {i+1:02d}' for i in range(len(photos))],
                    'output':str(output),'negativeTypes':negatives}
            layouts.append(layout)
            rows.append({'path':str(output),'split':split,'group':event,'tier':1,'kind':'v4','theme':theme,'normal':str(output)})
            for kind in negatives:
                rows.append({'path':str(output).replace('.png',f'__{kind}.png'),'split':split,'group':event,'tier':0,'kind':kind,'theme':theme,'normal':str(output)})
    write(OUT/'layouts.json',layouts)
    print(f'Rendering {len(layouts)} genuine V4 pages and {sum(len(l["negativeTypes"]) for l in layouts)} CSS counterfactuals; train negatives=192',flush=True)
    remaining=[l for l in layouts if not Path(l['output']).exists() or any(not Path(l['output'].replace('.png',f'__{k}.png')).exists() for k in l['negativeTypes'])]
    write(OUT/'pending_layouts.json',remaining)
    if remaining:
        with (OUT/'render.log').open('w') as stream:
            subprocess.run(['node',str(ROOT/'backend/plog_web_renderer/build_m2_corpus.mjs'),str(OUT/'pending_layouts.json')],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,check=True)
    for row in rows:
        if not Path(row['path']).is_file():raise RuntimeError(f'Missing actual rendered image {row["path"]}')
    audit={'referenceLeakage':leakage,'referenceSplitCounts':dict(Counter(r['split'] for r in refs)),
           'sampleCounts':dict(Counter(r['split']+':'+('real' if r['tier']==2 else 'normal' if r['tier']==1 else 'negative') for r in rows)),
           'rawAlbumSplits':{a['event']:a['split'] for a in albums},'rawImagesExactAndDHashIsolated':True,
           'tierDefinition':'weak ordinal assumption: real curated reference >= normal V4 > controlled CSS degradation; not human scores',
           'sourcePool':'all 653 trainingApproved references, original splits unchanged',
           'nativeRaster':'normal 1800x2400, counterfactual 900x1200; all encoder inputs resized identically to192x256'}
    data={'rows':rows,'albums':albums,'audit':audit}
    write(OUT/'corpus.json',data)
    # Actual-image contact sheet for inspecting every degradation family before interpreting metrics.
    examples=[r for r in rows if r['split']=='train' and r['tier']<2][:30]
    sheet=Image.new('RGB',(900,6*235),(225,223,215));draw=ImageDraw.Draw(sheet)
    for i,r in enumerate(examples):
        with Image.open(r['path']) as im:sheet.paste(im.convert('RGB').resize((180,210)),(i%5*180,i//5*235))
        draw.text((i%5*180+4,i//5*235+213),r['kind'],fill=(25,25,25))
    sheet.save(OUT/'training_corpus_preview.jpg',quality=92)
    return data


def auc(labels,scores):
    y=np.asarray(labels,bool);r=rankdata(scores)
    return float((r[y].sum()-y.sum()*(y.sum()+1)/2)/(y.sum()*(~y).sum()))


def pairs(rows,indices,include_real=False):
    lookup={r['path']:i for i,r in enumerate(rows)};result=[]
    real=[i for i in indices if rows[i]['tier']==2]
    for i in indices:
        r=rows[i]
        if r['tier']==0:
            result.append((lookup[r['normal']],i,r['group']))
            if include_real and real:result.append((real[len(result)%len(real)],i,r['group']))
    return result


def evaluation(raw,rows,indices):
    pp=pairs(rows,indices);wins=[float(raw[w]>raw[l])+.5*float(raw[w]==raw[l]) for w,l,g in pp]
    real=[i for i in indices if rows[i]['tier']==2];neg=[i for i in indices if rows[i]['tier']==0]
    real_wins=[float(raw[real[k%len(real)]]>raw[j]) for k,j in enumerate(neg)]
    positive=[i for i in indices if rows[i]['tier']>0]
    return {'v4VsDegradedPairAccuracy':float(np.mean(wins)),'v4VsDegradedPairCount':len(wins),
            'realVsDegradedPairAccuracy':float(np.mean(real_wins)) if real else None,'realVsDegradedPairCount':len(real_wins),
            'rocAuc':auc([1]*len(positive)+[0]*len(neg),[raw[i] for i in positive+neg]),
            'negativeTypePairCounts':{kind:sum(rows[l]['kind']==kind for w,l,g in pp) for kind in KINDS},
            'negativeTypeAccuracy':{kind:float(np.mean([raw[w]>raw[l] for w,l,g in pp if rows[l]['kind']==kind])) for kind in KINDS if any(rows[l]['kind']==kind for w,l,g in pp)}}


def train(data,epochs):
    torch.manual_seed(4702);np.random.seed(4702);torch.set_num_threads(4)
    rows=data['rows'];model=ShiYeV4AestheticCritic();model.eval()
    cache=OUT/'visual_features.pt';fingerprint=hashlib.sha256('|'.join(r['path']+':'+digest(r['path']) for r in rows).encode()).hexdigest()
    if cache.exists() and torch.load(cache,weights_only=False)['fingerprint']==fingerprint:
        features=torch.load(cache,weights_only=False)['features']
    else:
        chunks=[]
        with torch.inference_mode():
            for i in range(0,len(rows),16):
                chunks.append(model.encode(torch.stack([page_tensor(r['path']) for r in rows[i:i+16]])))
                if i%160==0:print(f'Encoded actual whole pages {i}/{len(rows)}',flush=True)
        features=torch.cat(chunks);torch.save({'fingerprint':fingerprint,'features':features},cache)
    split={s:[i for i,r in enumerate(rows) if r['split']==s] for s in ['train','val','gate','calibration','test']}
    train_ids=split['train'];gate_pairs=pairs(rows,split['gate']);cal_pairs=pairs(rows,split['calibration'])
    y=torch.tensor([r['tier']/2 for r in rows],dtype=torch.float32)
    train_pairs=pairs(rows,train_ids,include_real=True)
    weights=torch.tensor([1+math.log1p(max(0,float(r.get('likes') or 0)))/10 if r['tier']==2 else 1 for r in rows])
    optimizer=torch.optim.AdamW(model.head.parameters(),lr=.001,weight_decay=.02)
    def predict(include_test=False):
        model.eval()
        ids=list(range(len(rows))) if include_test else [i for i,r in enumerate(rows) if r['split']!='test']
        values=np.full(len(rows),np.nan,dtype=np.float32)
        with torch.inference_mode():values[ids]=model.from_features(features[ids]).numpy()
        return values
    baseline=predict();incumbent=baseline.copy();certified=None;history=[];gate_log=[]
    rng=np.random.default_rng(4702)
    for epoch in range(1,epochs+1):
        model.train();losses=[]
        for start in range(0,len(train_ids),64):
            ids=torch.tensor(rng.choice(train_ids,min(64,len(train_ids)),replace=False))
            selected=rng.choice(len(train_pairs),64,replace=True)
            w=torch.tensor([train_pairs[j][0] for j in selected]);l=torch.tensor([train_pairs[j][1] for j in selected])
            pred=model.from_features(features[ids]);winner=model.from_features(features[w]);loser=model.from_features(features[l])
            regression=((pred-y[ids])**2*weights[ids]).mean()
            rank=torch.nn.functional.softplus(-(winner-loser)*3).mean()
            difference=((winner-loser)-(y[w]-y[l]))**2
            loss=regression+rank*.7+difference.mean()*.3
            optimizer.zero_grad();loss.backward();optimizer.step();losses.append(float(loss.detach()))
        raw=predict();gate_acc=float(np.mean([raw[w]>raw[l] for w,l,g in gate_pairs]))
        history.append({'epoch':epoch,'loss':float(np.mean(losses)),'validationV4PairAccuracy':gate_acc})
        print('epoch',epoch,'loss',round(history[-1]['loss'],4),'gate pair',round(gate_acc,4),flush=True)
        if epoch in [epochs//3,epochs*2//3,epochs]:
            gate=cluster_bootstrap_gate([raw[w]>raw[l] for w,l,g in gate_pairs],
                    [incumbent[w]>incumbent[l] for w,l,g in gate_pairs],[g for w,l,g in gate_pairs],seed=4702+epoch)
            gate['epoch']=epoch;gate_log.append(gate)
            if gate['accepted']:
                certified=copy.deepcopy(model.state_dict());incumbent=raw.copy()
    if certified is None:
        write(OUT/'gate_failure.json',{'gateLog':gate_log,'history':history})
        raise RuntimeError('No validation-certified candidate; checkpoint not published')
    model.load_state_dict(certified);raw=predict(include_test=True)
    center=float(raw[train_ids].mean());scale=max(.01,float(raw[train_ids].std()))
    delta=np.array([(raw[w]-raw[l])/scale for w,l,g in cal_pairs])
    objective=lambda logt:float(np.logaddexp(0,-delta/np.exp(logt)).mean())
    fitted=minimize_scalar(objective,bounds=(-2.3,3),method='bounded');temperature=float(np.exp(fitted.x))
    model.center.fill_(center);model.scale.fill_(scale);model.temperature.fill_(temperature)
    router=ContentAwareV4Router();train_albums=[a for a in data['albums'] if a['split']=='train'];utilities=[]
    for album in train_albums:
        utility=np.full(len(THEMES),np.nan)
        for i,r in enumerate(rows):
            if r['tier']==1 and r['group']==album['event']:utility[THEMES.index(r['theme'])]=raw[i]
        utilities.append(utility)
    router_report=router.fit_rankings([a['features'] for a in train_albums],utilities)
    checkpoint={'critic':model.state_dict(),'router':router.state_dict(),'version':'M2',
                'visualSize':VISUAL_SIZE,'gateLog':gate_log,'temperature':temperature,
                'referenceSplitsUnchanged':True,'trainingFeatureFingerprint':fingerprint}
    torch.save(checkpoint,CHECKPOINT)
    # Only now open the independent test scores for final evaluation.
    test_metrics=evaluation(raw,rows,split['test'])
    latency=[];image=page_tensor(rows[split['test'][0]]['path'])[None]
    with torch.inference_mode():
        for _ in range(5):model(image)
        for _ in range(30):
            start=time.perf_counter();model(image);latency.append((time.perf_counter()-start)*1000)
    ablation,chosen=ablate(data,router,model,raw,rows)
    report={'version':'M2','parameterCount':sum(p.numel() for p in model.parameters()),'routerParameterCount':sum(p.numel() for p in router.parameters()),
            'weightBytes':CHECKPOINT.stat().st_size,'visualSize':VISUAL_SIZE,'pretrainedSha256':digest(PRETRAINED),
            'backboneTraining':'ImageNet encoder frozen; actual whole-page features cached; ordinal/ranking head trained',
            'dataAudit':data['audit'],'epochs':epochs,'trainingCurve':history,'certifiedGateLog':gate_log,
            'certifiedEpoch':next(g['epoch'] for g in reversed(gate_log) if g['accepted']),
            'calibration':{'T_cal':temperature,'source':'two independent calibration albums; no gate/test images',
                           'pairCount':len(cal_pairs),'nllBefore':objective(0),'nllAfter':objective(float(fitted.x))},
            'test':test_metrics,'inference':{'device':'cpu','torchThreads':4,'batchSize':1,'meanMs':float(np.mean(latency)),
                                          'p95Ms':float(np.quantile(latency,.95)),'excludesImageDecode':True},
            'routerFit':router_report,'ablation':ablation,'selectedGallery':chosen,
            'limitations':['Tier labels encode requested design assumptions, not measured human preferences.',
                          '653 approved references include 417 Canva previews and 236 XHS images; likes are not universal or comparable across sources.',
                          'Choosing a candidate with the same critic used to report its score is a surrogate-selection experiment, not independent aesthetic validation.',
                          'Bootstrap certificate is empirical, fixed-look, and limited to validation degradation ordering.']}
    write(ROOT/'results/plog_v4/m2_critic_report.json',report)
    plot_curve(history)
    return report


def ablate(data,router,model,raw,rows):
    samples=[];panels=[];lookup={(r['group'],r.get('theme')):i for i,r in enumerate(rows) if r['tier']==1}
    random_scores=[];expected_scores=[];picked_scores=[];random_styles=[];picked_styles=[]
    layouts=json.loads((OUT/'layouts.json').read_text())
    def score(value):return float(model.score(torch.tensor(float(value))))
    for index,album in enumerate(a for a in data['albums'] if a['split']=='test'):
        eligible=[t for t in THEMES if t!='sky_bleed' or album['features'][11]>0]
        candidates={}
        for theme in eligible:
            key=(album['event'],theme)
            if key in lookup:
                row=rows[lookup[key]];path=row['path'];value=float(raw[lookup[key]])
            else:
                base=next(l for l in layouts if l['output'].endswith(album['event']+'_'+album['themes'][0]+'.png'))
                base=copy.deepcopy(base);base['theme']=theme;base['output']=str(OUT/'test_candidates'/f'{album["event"]}_{theme}.png')
                scene='food' if 'brunch' in album['event'] else 'autumn' if 'park' in album['event'] else 'music' if 'acoustic' in album['event'] else 'people'
                base['diary']=STORIES[scene][0 if theme in ['dark_chalkboard','bw_editorial','warm_paper'] else 1]
                write(OUT/'one_layout.json',[base])
                if not Path(base['output']).exists():
                    with (OUT/'extra_render.log').open('a') as log:
                        subprocess.run(['node',str(ROOT/'backend/plog_web_renderer/render_v4_html.mjs'),str(OUT/'one_layout.json')],stdout=log,stderr=subprocess.STDOUT,cwd=ROOT,check=True)
                path=base['output']
                with torch.inference_mode():value=float(model(page_tensor(path)[None])[0])
            candidates[theme]={'theme':theme,'path':path,'raw':value,'score':score(value)}
        proposals=router.candidates(album['features'],album['event'],seed=8702+index)
        proposals=[dict(candidates[p['theme']],probability=p['probability']) for p in proposals]
        top=max(proposals,key=lambda r:r['score']);bottom=min(proposals,key=lambda r:r['score'])
        random_theme=str(np.random.default_rng(6702+index).choice(eligible))
        random_choice=candidates[random_theme]
        random_scores.append(random_choice['score']);random_styles.append(random_theme)
        expected_scores.append(float(np.mean([p['score'] for p in candidates.values()])))
        picked_scores.append(top['score']);picked_styles.append(top['theme'])
        samples.append({'event':album['event'],'top':top,'lowest':bottom,'proposals':proposals,
                        'randomBaseline':random_choice,'allEligibleCandidates':list(candidates.values()),
                        'baselineUniformExpectedScore':expected_scores[-1]})
        panels.extend([top,bottom])
    def diversity(styles):
        counts=Counter(styles);return {'unique_styles':len(counts),'top1_frac':max(counts.values())/len(styles),'counts':dict(counts)}
    sheet=Image.new('RGB',(1000,4*710),(226,222,213));d=ImageDraw.Draw(sheet)
    font=ImageFont.truetype(str(ROOT/'public/fonts/LXGWWenKai-Regular.ttf'),19)
    for i,p in enumerate(panels):
        x=i%2*500;y=i//2*710
        with Image.open(p['path']) as im:sheet.paste(im.convert('RGB').resize((490,653)),(x+5,y))
        d.text((x+10,y+654),('Top-1' if i%2==0 else 'Lowest')+f" · {p['score']:.2f} · P={p['probability']:.3f}",font=font,fill=(30,30,30))
        d.text((x+10,y+680),p['theme'],font=font,fill=(30,30,30))
    sheet.save(ROOT/'results/plog_v4/m2_ai_picked_gallery.jpg',quality=94)
    return {'metric':'same-critic relative preference score; not independent human judgement',
            'random':{'meanScore':float(np.mean(random_scores)),'expectedUniformMeanScore':float(np.mean(expected_scores)),
                      **diversity(random_styles),'selection':'one actual uniform draw per album from all eligible themes; seeds6702+i'},
            'routerCritic4to1':{'meanScore':float(np.mean(picked_scores)),**diversity(picked_styles)},
            'testAlbumCount':len(samples),'comparisonCaveat':'Best-of-four necessarily benefits from selecting with its own evaluation critic.'},samples


def plot_curve(history):
    # Standalone real loss curve, avoiding a dependency on plotting packages.
    image=Image.new('RGB',(900,400),'#edeae1');draw=ImageDraw.Draw(image)
    values=[r['loss'] for r in history];lo,hi=min(values),max(values)
    points=[(50+i*800/max(1,len(values)-1),350-(v-lo)/max(.001,hi-lo)*300) for i,v in enumerate(values)]
    draw.line(points,fill='#294e43',width=3);draw.text((50,15),'M2 observed training loss',fill='#252a25')
    image.save(OUT/'training_curve.png')


def verify_checkpoint(report):
    router,critic=load_brain();errors=[]
    with torch.inference_mode():
        for case in report['selectedGallery']:
            for label in ['top','lowest']:
                selected=case[label]
                actual=float(critic.score(critic(page_tensor(selected['path'])[None]))[0])
                errors.append(abs(actual-selected['score']))
    result={'maxGalleryScoreAbsoluteDifference':max(errors),'routerFitted':bool(router.fitted),
            'checkpointSha256':digest(CHECKPOINT)}
    if max(errors)>.001 or not bool(router.fitted):raise RuntimeError('Saved brain verification failed')
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--epochs',type=int,default=30);args=parser.parse_args()
    before=protected();write(OUT/'protected_before.json',before)
    started=time.perf_counter();data=prepare();report=train(data,args.epochs)
    after=protected();changed=[p for p,h in before.items() if after.get(p)!=h]
    report['protectedFilesChanged']=changed;report['elapsedSeconds']=time.perf_counter()-started
    report['checkpointReloadVerification']=verify_checkpoint(report)
    report['sealedVerification']={'unchanged':not changed,'changedFiles':changed,
        'sha256':{p:h for p,h in before.items() if '/checkpoints/' in p or p.endswith('render_v4_html.mjs')}}
    write(ROOT/'results/plog_v4/m2_critic_report.json',report)
    print(json.dumps({k:report[k] for k in ['parameterCount','test','inference','calibration','ablation','protectedFilesChanged']},ensure_ascii=False,indent=2))
    if changed:raise RuntimeError('Protected artifact changed')


if __name__=='__main__':main()
