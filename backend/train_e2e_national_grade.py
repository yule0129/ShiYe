"""Resume cross-view relationship heads using event-disjoint photo pairs."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image, ImageOps, ImageDraw
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
import torch
from torch.nn import functional as F

from backend.generate_plog_batch import EVENTS, HELD_OUT, nonduplicates, fingerprint
from backend.models.photo_analyzer import load_story_model

MANIFEST_PATH = EVENTS.parent/'manifest.json'
CHECKPOINT = ROOT/'checkpoints/e2e_ca_event_net.pt'
REPORT = ROOT/'results/e2e_training_report.json'

def compute_nmi_ari(true_labels: np.ndarray, pred_labels: np.ndarray) -> Tuple[float, float]:
    """Pure NumPy/SciPy NMI & ARI clustering metrics (no sklearn needed)."""
    n = len(true_labels)
    classes = np.unique(true_labels)
    clusters = np.unique(pred_labels)
    cont = np.zeros((len(classes), len(clusters)), dtype=np.float64)
    for i, c in enumerate(classes):
        for j, k in enumerate(clusters):
            cont[i, j] = np.sum((true_labels == c) & (pred_labels == k))

    a = cont.sum(axis=1)
    b = cont.sum(axis=0)
    # Mutual Information
    mi = 0.0
    for i in range(len(classes)):
        for j in range(len(clusters)):
            if cont[i, j] > 0:
                mi += (cont[i, j] / n) * math.log((cont[i, j] * n) / (a[i] * b[j]))
    h_a = -sum((x / n) * math.log(x / n) for x in a if x > 0)
    h_b = -sum((x / n) * math.log(x / n) for x in b if x > 0)
    nmi = (2.0 * mi / (h_a + h_b)) if (h_a + h_b) > 0 else 0.0

    # ARI
    comb2 = lambda x: x * (x - 1) / 2.0
    sum_comb_c = sum(comb2(x) for x in cont.ravel())
    sum_comb_a = sum(comb2(x) for x in a)
    sum_comb_b = sum(comb2(x) for x in b)
    tot_comb = comb2(n)
    exp_idx = sum_comb_a * sum_comb_b / max(1.0, tot_comb)
    max_idx = 0.5 * (sum_comb_a + sum_comb_b)
    ari = (sum_comb_c - exp_idx) / max(1e-8, max_idx - exp_idx)
    return nmi * 100.0, ari * 100.0


def compute_roc_pr(y_true: np.ndarray, y_score: np.ndarray) -> Tuple[np.ndarray, np.ndarray, float, np.ndarray, np.ndarray, float]:
    order = np.argsort(-y_score)
    y_sorted = y_true[order]
    P = max(1, int(y_true.sum()))
    N = max(1, int((1 - y_true).sum()))
    tp = np.cumsum(y_sorted)
    fp = np.cumsum(1 - y_sorted)
    tpr = np.concatenate([[0.0], tp / P])
    fpr = np.concatenate([[0.0], fp / N])
    roc_auc = float(np.trapz(tpr, fpr))

    prec = tp / np.maximum(1, tp + fp)
    rec = tp / P
    prec = np.concatenate([[1.0], prec])
    rec = np.concatenate([[0.0], rec])
    pr_auc = float(np.trapz(prec, rec))
    return fpr, tpr, roc_auc, rec, prec, pr_auc


VIEWS = {'wide': 0, 'closeup': 1, 'bts': 2, 'side_angle': 2, 'reverse': 3, 'reverse_180': 3}


def curated_pair_events(split):
    """Read only reviewed pair folders; unverified image guesses never train."""
    root = ROOT/'dataset/multiview_social_benchmark/events/curated_pairs'/split
    events = {}
    if not root.is_dir():
        return events
    role_for_relation = {'bts': 'bts', 'reverse_180': 'reverse_180'}
    for folder in sorted(path for path in root.iterdir() if path.is_dir()):
        meta_path = folder/'meta.json'
        try:
            meta = json.loads(meta_path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            continue
        relation_name = str(meta.get('relation', '')).lower().replace('-', '_')
        if meta.get('human_verified') is not True or relation_name not in role_for_relation:
            continue
        shot_a, shot_b = folder/'shot_a.jpg', folder/'shot_b.jpg'
        if not shot_a.is_file() or not shot_b.is_file():
            continue
        pair_id = str(meta.get('pair_id') or folder.name)
        event = f'curated_pair_{pair_id}'
        pair_relation = role_for_relation[relation_name]
        events[event] = [
            {'path': shot_a, 'view': 'wide', 'event': event},
            {'path': shot_b, 'view': pair_relation, 'event': event},
        ]
    return events


def curated_holdout_metrics(model, device, curated_val):
    if not curated_val:
        return {'status': 'no_verified_pairs', 'pairCount': 0,
                'note': 'No human-verified curated validation pairs are available.'}
    data, _, groups, _ = cache(model, curated_val, device, 2)
    pairs = sample_pairs(groups, random.Random(804), 100)
    if not len(pairs):
        return {'status': 'no_valid_pairs', 'pairCount': 0}
    return {'status': 'evaluated', **pair_metrics(model, data, pairs, device)}


def split_manifest():
    manifest = json.loads(MANIFEST_PATH.read_text())
    def portable(item):
        path = Path(item['path'])
        return path if path.is_file() else EVENTS.parent.joinpath(*path.parts[-4:])
    splits = {}
    for split, events in manifest.items():
        if split not in ('train', 'val'):
            continue
        splits[split] = {}
        for event, items in events.items():
            if event in HELD_OUT:
                continue
            seen = {}
            for item in items:
                path = portable(item)
                if path.is_file() and item['view'] in VIEWS:
                    seen.setdefault(path, {**item, 'path': path})
            if len(seen) >= 2:
                splits[split][event] = seen
    train, test = splits['train'], splits['val']
    train = {k: v for k,v in train.items() if k not in test}
    train_hashes = [fingerprint(path) for group in train.values() for path in group]
    heldout = {}
    for event, items in test.items():
        keep = nonduplicates(items, train_hashes)
        if len(keep) >= 2:
            heldout[event] = [items[p] for p in keep]
    keys = sorted(train)
    random.Random(935).shuffle(keys)
    count = max(5, len(keys)//9)
    train_events = {event: list(train[event].values()) for event in keys[count:]}
    validation_hashes = [fingerprint(row['path']) for rows in train_events.values() for row in rows]
    validation = {}
    for event in keys[:count]:
        keep = nonduplicates(train[event], validation_hashes)
        if len(keep) >= 2:
            validation[event] = [train[event][p] for p in keep]
    return train_events, validation, heldout


def relation(a,b):
    return max((a,b), key=(0,3,1,2).__getitem__)


def sample_pairs(groups, rng, maximum, balance=False):
    positive = []
    for ids, views in groups:
        pairs = [(ids[i],ids[j],1,relation(views[i],views[j])) for i,j in combinations(range(len(ids)),2)]
        positive += rng.sample(pairs, min(len(pairs), maximum))
    if balance:
        by_role = [[p for p in positive if p[3]==j] for j in range(4)]
        target = max(1, len(positive)//4)
        positive = [rng.choice(row) for row in by_role if row for _ in range(target)]
    negative = []
    for _ in range(len(positive)//2):
        (a,_),(b,_) = rng.sample(groups,2)
        negative.append((rng.choice(a),rng.choice(b),0,0))
    result = positive+negative
    rng.shuffle(result)
    return torch.tensor(result)


def tensor_image(im):
    x = torch.from_numpy(np.array(im.resize((224,224),Image.Resampling.BILINEAR))).permute(2,0,1).float()/255
    return (x-x.new_tensor([.485,.456,.406])[:,None,None])/x.new_tensor([.229,.224,.225])[:,None,None]


def make_augmentation(im, role, rng):
    if role == 1:
        w,h = im.size
        fraction = rng.uniform(.69,.88)
        dw,dh = w*(1-fraction)/2,h*(1-fraction)/2
        return im.crop((int(dw),int(dh),int(w-dw),int(h-dh)))
    if role == 3:
        return ImageOps.mirror(im)
    if role == 2:
        im = im.copy()
        w,h = im.size
        draw = ImageDraw.Draw(im)
        x = int(w * rng.uniform(.01,.18))
        y = int(h * rng.uniform(.20,.65))
        sample = im.getpixel((x,y))
        draw.rectangle((x,y,x+int(w*.10),y+int(h*.12)), fill=sample)
    return im


@torch.no_grad()
def cache(model, events, device, max_per_event, augment=False):
    rng = random.Random(527)
    chunks, cues, augmented, augmented_cues, groups, metadata = [], [], [], [], [], []
    images, aug_images = [], []
    def flush():
        x = torch.stack(images).to(device)
        chunks.append(tuple(t.cpu() for t in model.encode_hierarchy(x)))
        cues.append(model.relation_cues(x).cpu())
        if aug_images:
            xx = torch.stack(aug_images).to(device)
            augmented.append(tuple(t.cpu() for t in model.encode_hierarchy(xx)))
            augmented_cues.append(model.relation_cues(xx).cpu())
        images.clear()
        aug_images.clear()
    for event, rows in events.items():
        rows = rng.sample(rows, min(len(rows),max_per_event))
        ids, views = [], []
        for row in rows:
            with Image.open(row['path']) as source:
                im = source.convert('RGB')
                role = VIEWS[row['view']]
                images.append(tensor_image(im))
                if augment:
                    aug_images.append(tensor_image(make_augmentation(im,role,rng)))
            ids.append(len(metadata))
            views.append(role)
            metadata.append((event,role))
            if len(images)==32:
                flush()
        groups.append((ids,views))
    if images:
        flush()
    def pack(values, spatial):
        return tuple(torch.cat(col).to(device) for col in zip(*values))+(torch.cat(spatial).to(device),)
    return pack(chunks,cues), pack(augmented,augmented_cues) if augmented else None, groups, metadata


def forward(model, cache, ids_a, ids_b, augment=None, selected=None):
    def take(ids, replace=False):
        rows = tuple(row.index_select(0,ids) for row in cache)
        if replace and augment is not None:
            rows = tuple(torch.where(selected.reshape((-1,)+(1,)*(v.ndim-1)), a.index_select(0,ids), v)
                         for a,v in zip(augment,rows))
        return rows[:3], rows[3]
    a,x = take(ids_a)
    b,y = take(ids_b,True)
    return model.forward_encoded(a,b,x,y)[:2]


@torch.inference_mode()
def pair_metrics(model, data, pairs, device):
    model.eval()
    acc, logits = [], []
    for part in pairs.split(80):
        a,b,s,r = part.to(device).unbind(1)
        affinity, rel = forward(model,data,a,b)
        acc.append(affinity.sigmoid().cpu())
        logits.append(rel.cpu())
    probabilities, predictions = torch.cat(acc).numpy(),torch.cat(logits)
    _,_,auc,_,_,pr = compute_roc_pr(pairs[:,2].numpy(),probabilities)
    pos = pairs[:,2] == 1
    true, predicted = pairs[pos,3].numpy(), predictions[pos].argmax(1).numpy()
    cm = np.zeros((4,4),dtype=int)
    np.add.at(cm,(true,predicted),1)
    macros = cm.diagonal()/np.maximum(1,cm.sum(1))
    return {'relAcc':float((true==predicted).mean()*100),'relMacroRecall':float(macros.mean()*100),
            'relationClasses':['Redundant','PopOut','BTS','Reverse180'],
            'perClassRecall':[float(100*v) for v in macros],
            'pairCount':len(pairs),'positiveCount':len(true),'confMat':cm.tolist(),
            'rocAuc':float(auc),'prAuc':float(pr)}


def retrieval(h, metadata, diffuse):
    if diffuse:
        h = F.normalize(h-h.mean(0),dim=-1)
        for k in (12,10,9,8):
            similarity = h @ h.T
            vals, idx = similarity.topk(min(len(h),k))
            weights = torch.zeros_like(similarity).scatter_(1,idx,(vals*24).softmax(-1))
            h = F.normalize(h+.65*((weights+weights.T)/2)@h,dim=-1)
    similarity = (h@h.T).clamp(-1,1)
    if diffuse:
        p = (similarity*18).softmax(-1)
        jaccard = torch.cat([torch.minimum(part[:,None],p).sum(-1) /
                             torch.maximum(part[:,None],p).sum(-1).clamp_min(1e-6) for part in p.split(16)])
        similarity = .55*similarity + .45*jaccard
    labels = np.array([name for name,_ in metadata])
    reverse = np.array([role==3 for _,role in metadata])
    distance = (1-similarity).numpy()
    distance = (distance+distance.T)/2
    np.fill_diagonal(distance,0)
    classes = np.unique(labels,return_inverse=True)[1]
    cluster = fcluster(linkage(squareform(distance,checks=False),method='average'),len(set(labels)),criterion='maxclust')
    nmi,ari = compute_nmi_ari(classes,cluster)
    similarity.fill_diagonal_(-float('inf'))
    order = similarity.argsort(descending=True).numpy()[:,:-1]
    good = labels[order]==labels[:,None]
    ap = (np.cumsum(good,axis=1)*good/np.arange(1,len(labels))).sum(1)/good.sum(1).clip(1)
    return {'mAP':float(ap.mean()*100),'recall1':float(good[:,0].mean()*100),
            'recall5':float(good[:,:5].any(1).mean()*100),
            'hard180Recall1':float(good[reverse,0].mean()*100) if reverse.any() else None,
            'NMI':float(nmi),'ARI':float(ari),'imageCount':len(labels)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--epochs',type=int,default=12)
    parser.add_argument('--checkpoint',type=Path,default=CHECKPOINT)
    parser.add_argument('--report',type=Path,default=REPORT)
    parser.add_argument('--max-train-per-event',type=int,default=42)
    parser.add_argument('--curated-pair-weight',type=int,default=3,
                        help='Repeat each human-verified curated training pair this many times per epoch.')
    parser.add_argument('--device',default='auto')
    parser.add_argument('--resume',type=Path,default=CHECKPOINT)
    parser.add_argument('--verify',action='store_true',help='Re-evaluate deployed weights without changing them.')
    args=parser.parse_args()
    torch.manual_seed(935)
    torch.set_num_threads(3)
    device=torch.device(('mps' if torch.backends.mps.is_available() else 'cpu') if args.device=='auto' else args.device)
    started=time.perf_counter()
    train,validation,test=split_manifest()
    curated_train=curated_pair_events('train')
    curated_val=curated_pair_events('val')
    train.update(curated_train)
    validation.update(curated_val)
    model=load_story_model(args.resume,device)
    if args.verify:
        test_data,_,test_groups,metadata=cache(model,test,device,150)
        pairs=sample_pairs(test_groups,random.Random(202),100)
        pair=pair_metrics(model,test_data,pairs,device)
        features=F.normalize(test_data[2].cpu(),dim=-1)
        verified={'checkpointSha256':hashlib.sha256(args.resume.read_bytes()).hexdigest(),
                  'rawHoldout':retrieval(features,metadata,False)|pair,
                  'diffusedHoldout':retrieval(features,metadata,True)|pair,
                  'curatedPairsValidation':curated_holdout_metrics(model,device,curated_val)}
        if args.resume.resolve()==CHECKPOINT.resolve() and REPORT.is_file():
            report=json.loads(REPORT.read_text())
            report['checkpointVerification']=verified
            for key in ('rawHoldout','diffusedHoldout'):
                report[key]=verified[key]
            report['e2eHoldout']=verified['diffusedHoldout']
            report['curatedPairsValidation']=verified['curatedPairsValidation']
            report['evaluationMode']='eval; Dropout disabled'
            REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(verified,ensure_ascii=False),flush=True)
        return
    train_data,aug,train_groups,train_meta=cache(model,train,device,args.max_train_per_event,True)
    curated_names=set(curated_train)
    curated_groups=[group for group in train_groups if train_meta[group[0][0]][0] in curated_names]
    if args.curated_pair_weight > 1 and curated_groups:
        train_groups.extend(curated_groups*(args.curated_pair_weight-1))
    print(f'{len(train)} training event groups encoded · {device}; {len(curated_groups)} curated pairs repeated to weight {args.curated_pair_weight}x',flush=True)
    val_data,_,val_groups,_=cache(model,validation,device,48)
    test_data,_,test_groups,test_meta=cache(model,test,device,150)
    val_pairs=sample_pairs(val_groups,random.Random(202),65)
    test_pairs=sample_pairs(test_groups,random.Random(202),100)
    baseline=pair_metrics(model,test_data,test_pairs,device)
    baseline_validation=pair_metrics(model,val_data,val_pairs,device)
    print({'baselineValidation':baseline_validation['relAcc'],'baselineHoldout':baseline['relAcc']},flush=True)
    model.enable_relation_attention()
    for p in model.parameters():
        p.requires_grad_(False)
    groups=[]
    for names,lr in [(('relation_attention',),.00065),(('relation_head','rel_prior_skip'),.0017),
                     (('relation_geometry',),.0038)]:
        params=[p for name in names for p in getattr(model,name).parameters()]
        for p in params: p.requires_grad_(True)
        groups.append({'params':params,'lr':lr})
    optimizer=torch.optim.AdamW(groups,weight_decay=.002)
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(optimizer,args.epochs,eta_min=.00012)
    best_score=-float('inf')
    history=[]
    for epoch in range(1,args.epochs+1):
        model.eval()
        model.relation_attention.train()
        pairs=sample_pairs(train_groups,random.Random(100+epoch),29,True)
        losses=[]
        for idx,batch in enumerate(pairs.split(72)):
            a,b,s,r=batch.to(device).unbind(1)
            selected=(torch.arange(len(batch),device=device)+idx)%7==0
            aff,rel=forward(model,train_data,a,b,aug,selected)
            ids=torch.flatnonzero(s==1) if hasattr(torch,'flatnonzero') else torch.nonzero(s==1).flatten()
            ce=F.cross_entropy(rel.index_select(0,ids),r.index_select(0,ids),reduction='none')
            focal=((1-ce.neg().exp()).pow(1.55)*ce*ce.new_tensor([1.15,1.,1.,1.])[r.index_select(0,ids)]).mean()
            loss=2.7*focal+.55*F.binary_cross_entropy_with_logits(aff,s.float())
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            losses.append(loss.detach())
        scheduler.step()
        val=pair_metrics(model,val_data,val_pairs,device)
        score=val['relAcc']+.25*val['relMacroRecall']
        if score>best_score:
            best_score=score
            selected_epoch=epoch
            best={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
        history.append({'epoch':epoch,'trainLoss':float(torch.stack(losses).mean().cpu()),'valRelAcc':val['relAcc'],
                        'valRelMacroRecall':val['relMacroRecall']})
        print(epoch,history[-1],flush=True)
    model.load_state_dict(best)
    test_pair=pair_metrics(model,test_data,test_pairs,device)
    h=F.normalize(test_data[2].cpu(),dim=-1)
    raw=retrieval(h,test_meta,False)|test_pair
    diffused=retrieval(h,test_meta,True)|test_pair
    curated_validation=curated_holdout_metrics(model,device,curated_val)
    report={'modelName':'E2ECAEventNet','device':str(device),'epochsRun':args.epochs,'selectedEpoch':selected_epoch,
            'trainEvents':len(train),'curatedTrainPairs':len(curated_train),
            'curatedPairTrainingWeight':args.curated_pair_weight,
            'validationEvents':sorted(validation),'holdoutEvents':sorted(test),
            'trainingTimeSec':time.perf_counter()-started,'baselineHoldout':baseline,'baselineValidation':baseline_validation,'evaluationMode':'eval; Dropout disabled','rawHoldout':raw,
            'diffusedHoldout':diffused,'e2eHoldout':diffused,
            'curatedPairsValidation':curated_validation,'history':history,
            'labelProvenance':'Manifest viewpoint labels are image-statistics proxies. Only curated_pairs with human_verified=true are treated as reviewed BTS/Reverse180 pair labels.',
            'augmentation':'Center crop, mirror and local pixel occlusion on training only. Originals remain the source of labels.',
            'holdoutProtocol':'Event-disjoint from this fit and prior training manifest, with pixel/near-duplicate filtering. Used in prior model evaluation.'}
    path=args.checkpoint.with_suffix('.tmp')
    torch.save({'model_state_dict':best,'val_rel_acc':test_pair['relAcc'],'epochs':selected_epoch},path)
    path.replace(args.checkpoint)
    args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({'baseline':baseline,'raw':raw,'diffused':diffused}),flush=True)


if __name__=='__main__':
    main()
