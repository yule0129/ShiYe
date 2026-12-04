"""Fit the person graph from observed head and torso crops."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import random
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from PIL import Image, ImageDraw, ImageEnhance, ImageOps
import torch
import torch.nn.functional as F

from backend.generate_plog_batch import EVENTS, HELD_OUT, files, fingerprint, nonduplicates
from backend.models.album_inference import (
    VERSION, PersonEdgeGAT, person_crops, person_feature,
)
from backend.models.photo_analyzer import detect_faces

REPORT=ROOT/'results/album_models_training_report.json'

def photo(path):
    with Image.open(path) as im:
        view=ImageOps.exif_transpose(im).convert('RGB')
    view.thumbnail((1000,1000))
    return view


def distort(im,rng,covered):
    w,h=im.size
    if rng.random()<.55:
        im=ImageOps.mirror(im)
    margin_x=int(rng.uniform(.03,.16)*w)
    margin_y=int(rng.uniform(.02,.14)*h)
    im=im.crop((margin_x,margin_y,max(margin_x+1,w-margin_x//2),max(margin_y+1,h-margin_y//2)))
    im=ImageEnhance.Brightness(im).enhance(rng.uniform(.68,1.3))
    im=ImageEnhance.Color(im).enhance(rng.uniform(.78,1.25))
    if covered:
        w,h=im.size
        at=int(rng.uniform(0,.3)*w)
        ImageDraw.Draw(im).rectangle((at,int(.17*h),int(at+w*.53),int(.78*h)),fill=im.getpixel((0,0)))
    return im


def person_source(split,rng,excluded=()):
    folders=[folder for folder in sorted((EVENTS/split).iterdir()) if folder.is_dir() and folder.name not in HELD_OUT]
    sources={}
    used=[]
    for folder in folders:
        candidates=files(folder)
        picks=rng.sample(candidates,min(len(candidates),10))
        keep=nonduplicates(picks,excluded)
        for path in keep:
            im=photo(path)
            boxes,_=detect_faces(im)
            if len(boxes)<2:
                continue
            crops=[person_crops(im,box) for box in boxes[:6]]
            sources[path]=crops
            used.append(fingerprint(path))
    return sources,used


def person_graphs(sources,seed,rounds):
    rng=random.Random(seed)
    descriptions={p:torch.stack([person_feature(*c) for c in crops]) for p,crops in sources.items()}
    records=[(p,i) for p,crops in sources.items() for i in range(len(crops))]
    all_features=torch.stack([descriptions[p][i] for p,i in records])
    rows=[]
    for _ in range(rounds):
        for path,crops in sources.items():
            target=rng.randrange(len(crops))
            physically_other=rng.choice([j for j in range(len(crops)) if j!=target])
            ref=descriptions[path][target]
            raw_scores=all_features[:,64:] @ ref[64:]
            hard=[j for j in raw_scores.argsort(descending=True).tolist() if records[j][0].parent!=path.parent][:12]
            other,other_id=records[rng.choice(hard)] if hard else next((p,j) for p,j in records if p!=path)
            ch,ct=crops[target]
            dh,dt=crops[physically_other]
            alt=person_feature(distort(ch,rng,True),distort(ct,rng,False))
            alt_other=person_feature(distort(dh,rng,True),distort(dt,rng,False))
            negatives=descriptions[other][other_id]
            # Original observations share a real frame. Augmented crops retain their source identities.
            x=torch.stack([ref, descriptions[path][physically_other],alt,alt_other,negatives])
            rows.append((x,torch.tensor([0,0,1,1,2]),torch.tensor([0,1,0,1,2])))
    return tuple(torch.stack(v) for v in zip(*rows))


def person_edges(views,labels):
    mask=(views[:,:,None]!=views[:,None,:]).triu(1)
    return mask,labels[:,:,None]==labels[:,None,:]


def binary_metrics(logits,target):
    p=logits>=0
    tp=int((p&target).sum()); fp=int((p&~target).sum()); fn=int((~p&target).sum())
    return {'pairCount':target.numel(),'precision':tp/max(1,tp+fp)*100,
            'recall':tp/max(1,tp+fn)*100,'f1':2*tp/max(1,2*tp+fp+fn)*100}


@torch.no_grad()
def score_people(model,test):
    x,v,y=test
    mask,truth=person_edges(v,y)
    results=[]
    for name,graph,apparel in [('仅人脸，去掉图传播',False,False),('脸与衣着，去掉图传播',False,True),
                              ('PersonEdgeGAT',True,True)]:
        logits=torch.cat([model(a,b,graph,apparel) for a,b in zip(x.split(128),v.split(128))])
        results.append({'method':name,**binary_metrics(logits[mask],truth[mask])})
    return results


def train_people(epochs,device):
    train,hashes=person_source('train',random.Random(40))
    test,_=person_source('val',random.Random(137),hashes)
    x,v,y=[a.to(device) for a in person_graphs(train,441,3)]
    validation=tuple(a.to(device) for a in person_graphs(test,1816,3))
    model=PersonEdgeGAT().to(device)
    opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.005)
    curve=[]
    for epoch in range(epochs):
        model.train()
        losses=[]
        for ids in torch.randperm(len(x)).split(80):
            ids=ids.to(device)
            a,b,c=[t.index_select(0,ids) for t in (x,v,y)]
            mask,truth=person_edges(b,c)
            out=model(a,b)
            # BCE targets stay dense to make the masked objective portable on MPS.
            loss=(F.binary_cross_entropy_with_logits(out,truth.float(),reduction='none',
                  pos_weight=out.new_tensor(3.0))*mask).sum()/mask.sum()
            opt.zero_grad(set_to_none=True);loss.backward();opt.step()
            losses.append(loss.detach())
        curve.append(float(torch.stack(losses).mean().cpu()))
    model.eval()
    ablations=score_people(model,validation)
    return model,{'trainSourcePhotos':len(train),'testSourcePhotos':len(test),'loss':curve,
                  'trainEvents':sorted({p.parent.name for p in train}),'testEvents':sorted({p.parent.name for p in test}),
                  'ablation':ablations,'latencySamplePhotos':[str(p.relative_to(ROOT)) for p in list(test)[:3]],
                  'labelProvenance':'Real YuNet/Haar head and torso crops. Positive pairs are held-out source-region repetitions after image occlusion and crop jitter. Negatives are real co-occurring people and visually similar clothing from other events. This measures occlusion robustness on proxy pairs.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--epochs',type=int,default=35)
    args=parser.parse_args()
    torch.manual_seed(517)
    torch.set_num_threads(3)
    device=torch.device('mps' if torch.backends.mps.is_available() else 'cpu')
    report={'device':str(device),'epochs':args.epochs}
    for name,fn in [('person_edge_gat',train_people)]:
        print(f'Training {name} on {device}',flush=True)
        model,metrics=fn(args.epochs,device)
        params=sum(p.numel() for p in model.parameters())
        path=ROOT/'checkpoints'/f'{name}.pt'
        temporary=path.with_suffix('.tmp')
        torch.save({'model_state_dict':{k:v.cpu() for k,v in model.state_dict().items()},
                    'featureVersion':VERSION,'parameters':params},temporary)
        temporary.replace(path)
        report[name]={'parameters':params,'weightBytes':path.stat().st_size,**metrics}
        print(name,metrics['ablation'],flush=True)
    REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
