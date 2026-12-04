"""Reproducible v2 training: real rasters, all-element labels, isolated references."""
from __future__ import annotations
import argparse,collections,hashlib,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from scipy.stats import pearsonr,spearmanr
from backend.generate_plog_batch import OUT
from backend.models.plog_aesthetic_scorer import ScrapbookAestheticLayoutNet,FEATURE_VERSION,SCORE_MAXIMA,VISUAL_SIZE

def correlations(a,b):
    a,b=np.asarray(a),np.asarray(b)
    if len(a)<3 or np.ptp(a)<1e-8 or np.ptp(b)<1e-8:return {'pearson':None,'spearman':None,'sampleCount':len(a)}
    return {'pearson':float(pearsonr(a,b).statistic),'spearman':float(spearmanr(a,b).statistic),'sampleCount':len(a)}

def batch(data,ids,device):
    keys=('pixels','elements','elementMask','elementTypes','style','carrier','dimensions','objective','rejected')
    return {k:torch.as_tensor(data[k][ids],device=device,dtype=torch.int64 if k in ('style','carrier','elementTypes') else torch.uint8 if k=='pixels' else torch.float32) for k in keys}

def supervised(out,b):
    mask=b['elementMask'];target=b['elements'];denom=mask.sum().clamp_min(1)
    geom=(F.smooth_l1_loss(out['elementGeometry'],target[:,:,:5],beta=.08,reduction='none')*mask[:,:,None]).sum()/(denom*5)
    attrs=(F.binary_cross_entropy_with_logits(out['attributes'],target[:,:,5:],reduction='none')*mask[:,:,None]).sum()/(denom*3)
    types=F.cross_entropy(out['elementTypes'].transpose(1,2),b['elementTypes'])
    ce=F.cross_entropy(out['style'],b['style'])+F.cross_entropy(out['carrier'],b['carrier'])
    design=F.mse_loss(out['design'],b['dimensions']/out['design'].new_tensor(SCORE_MAXIMA))
    absolute=F.smooth_l1_loss(out['critic'],b['objective']/100,beta=.08)
    risk=F.binary_cross_entropy_with_logits(out['risk'],b['rejected'])
    return geom,attrs,types,ce,design,absolute,risk

@torch.inference_mode()
def evaluate(model,data,ids,pairs,metadata,device,calibration=None):
    model.eval();results=[]
    for start in range(0,len(ids),48):
        b=batch(data,ids[start:start+48],device);out=model(b['pixels'].float()/255)
        results.append({k:v.cpu().numpy() for k,v in out.items()})
    out={k:np.concatenate([r[k] for r in results]) for k in results[0]};raw=out['critic']
    pred=raw if calibration is None else np.clip(raw*calibration[0]+calibration[1],0,100)
    lookup={int(i):j for j,i in enumerate(ids)};delta=np.asarray([raw[lookup[int(w)]]-raw[lookup[int(l)]] for w,l in pairs])
    safe=np.asarray([metadata[i]['negative'] is None and not metadata[i]['rejected'] and metadata[i]['maxProtectedRegionOcclusion']==0 for i in ids]);target=data['objective'][ids]
    groups=np.asarray([metadata[i]['group'] for i in ids]);aa=[];bb=[]
    for g in set(groups):
        s=groups==g;aa.extend(pred[s]-pred[s].mean());bb.extend(target[s]-target[s].mean())
    em=data['elementMask'][ids,:,None];denom=max(1.,em.sum())
    return {'critic_head':{**correlations(pred,target),'safeCandidates':correlations(pred[safe],target[safe]),'withinSource':correlations(aa,bb),
            'pairAccuracy':float((delta>0).mean()),'pairCount':len(delta),'rankingLoss':float(np.logaddexp(0,-6*delta).mean())},
            'elementGeometryMAE':float((np.abs(out['elements'][:,:,:5]-data['elements'][ids,:,:5])*em).sum()/(5*denom)),
            'elementAttributeAccuracy':float((((out['elements'][:,:,5:]>.5)==(data['elements'][ids,:,5:]>.5))*em).sum()/(3*denom)),
            'elementTypeAccuracy':float(((out['elementTypes'].argmax(-1)==data['elementTypes'][ids])*em[:,:,0]).sum()/denom),
            'styleAccuracy':float((out['style'].argmax(1)==data['style'][ids]).mean()),
            'dimensionMAE':np.abs(out['design']*SCORE_MAXIMA-data['dimensions'][ids]).mean(0).tolist()},raw

def main():
    if '--v3' in sys.argv:
        from backend.plog_v3_training import main as train_v3
        return train_v3()
    p=argparse.ArgumentParser();p.add_argument('--epochs',type=int,default=60);p.add_argument('--warmup-epochs',type=int,default=5)
    p.add_argument('--initialize',type=Path,default=ROOT/'results/plog_v21/before/checkpoints/plog_style_layout_net.pt')
    p.add_argument('--patience',type=int,default=10);p.add_argument('--batch-size',type=int,default=32);p.add_argument('--pairs-per-epoch',type=int,default=1280)
    p.add_argument('--dataset',type=Path,default=OUT);p.add_argument('--checkpoint',type=Path,default=ROOT/'checkpoints/plog_style_layout_net.pt')
    p.add_argument('--report',type=Path,default=ROOT/'results/plog_training_report.json');p.add_argument('--device',default='auto');args=p.parse_args()
    start=time.perf_counter();torch.set_num_threads(3);torch.manual_seed(7046);rng=np.random.default_rng(7046)
    device=torch.device('mps' if args.device=='auto' and torch.backends.mps.is_available() else 'cpu' if args.device=='auto' else args.device)
    meta=json.loads((args.dataset/'manifest.json').read_text());metadata=meta['candidates'];data=dict(np.load(args.dataset/'tensors.npz'))
    if tuple(data['pixels'].shape[-2:][::-1])!=VISUAL_SIZE or 'elements' not in data:raise ValueError('Generate v2 all-element rasters first')
    data['rejected']=np.asarray([r['rejected'] for r in metadata],np.float32);splits=np.asarray([r['split'] for r in metadata])
    indices={s:np.flatnonzero(splits==s) for s in ('train','validation','test')};pairs={s:data['pairs'][splits[data['pairs'][:,0]]==s] for s in indices}
    for s in indices:
        if not len(pairs[s]) or not len(indices[s]):raise ValueError('Every split requires same-source preference pairs')
        if any(splits[l]!=s for w,l in pairs[s]):raise ValueError('Cross-split preference pair')
    model=ScrapbookAestheticLayoutNet(version=FEATURE_VERSION,pretrained=False).to(device)
    initial=torch.load(args.initialize,map_location='cpu',weights_only=True)
    restored=model.load_state_dict(initial['model_state_dict'],strict=False)
    if restored.unexpected_keys or any(not k.startswith('critic_refinement.') for k in restored.missing_keys):raise ValueError(str(restored))
    if FEATURE_VERSION>=7:
        for param in model.critic_head.parameters():param.requires_grad=False
    teacher=ScrapbookAestheticLayoutNet(version=initial['feature_version'],pretrained=False).to(device);teacher.load_state_dict(initial['model_state_dict']);teacher.eval()
    for param in teacher.parameters():param.requires_grad=False
    baseline_validation,_=evaluate(teacher,data,indices['validation'],pairs['validation'],metadata,device)
    print('Warm-start validation under current labels: '+json.dumps(baseline_validation['critic_head']),flush=True)
    natural_train=[i for i in indices['train'] if metadata[i]['negative'] is None and not metadata[i]['rejected'] and metadata[i]['maxProtectedRegionOcclusion']==0]
    safe_sigma=max(.025,float(np.std(data['objective'][natural_train]/100)))
    backbone=list(model.encoder.parameters());bbids={id(p) for p in backbone}
    optimizer=torch.optim.AdamW([{'params':backbone,'lr':.00001},{'params':[p for p in model.parameters() if id(p) not in bbids],'lr':.0002}],weight_decay=.02)
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(optimizer,args.epochs,eta_min=.00001)
    best=-float('inf');best_state=None;best_epoch=0;history=[];exemplars=data['exemplars'];weights=data.get('exemplarWeights',np.ones(len(exemplars)))
    negatives=[i for i in indices['train'] if metadata[i]['negative'] in ('grid','fullbar','sparse')]
    print(f'v2.1 warm start from {args.initialize}: {sum(p.numel() for p in model.parameters()):,} parameters on {device}; {len(metadata)} rasters',flush=True)
    for epoch in range(1,args.epochs+1):
        model.freeze_backbone(warmup=epoch<=args.warmup_epochs);model.train();stats=[]
        pool=pairs['train'];safe_pair=np.asarray([not metadata[w]['rejected'] and not metadata[l]['rejected'] and metadata[w]['maxProtectedRegionOcclusion']==0 and metadata[l]['maxProtectedRegionOcclusion']==0 for w,l in pool])
        natural=np.asarray([metadata[w]['negative'] is None and metadata[l]['negative'] is None for w,l in pool])
        safe_ids=np.flatnonzero(safe_pair);natural_ids=np.flatnonzero(natural&safe_pair)
        if not len(safe_ids) or not len(natural_ids):raise ValueError('Need real qualified and natural candidate pairs')
        n=args.pairs_per_epoch;order=np.concatenate((rng.choice(natural_ids,n//3),rng.choice(safe_ids,n//3),rng.choice(len(pool),n-2*(n//3))));rng.shuffle(order)
        for step,offset in enumerate(range(0,len(order),args.batch_size)):
            pair=pairs['train'][order[offset:offset+args.batch_size]];ids=pair.T.copy().reshape(-1);b=batch(data,ids,device)
            out=model(b['pixels'].float()/255)
            # The preferred page supplies repair targets for both source-matched candidates.
            for key in ('elements','elementMask','elementTypes'):b[key]=torch.cat((b[key][:len(pair)],b[key][:len(pair)]))
            components=supervised(out,b);wins,losers=out['critic'].chunk(2)
            gap=(b['objective'][:len(pair)]-b['objective'][len(pair):])/100
            safe_weights=torch.tensor([4. if not metadata[w]['rejected'] and not metadata[l]['rejected'] else 1. for w,l in pair],device=device)
            fine_pair=torch.tensor([metadata[w]['negative'] is None and metadata[l]['negative'] is None and not metadata[w]['rejected'] and not metadata[l]['rejected'] for w,l in pair],device=device)
            rank_scale=torch.where(fine_pair,2/safe_sigma**2,40.)
            score_gap_regression=((wins-losers-gap).square()*safe_weights*rank_scale).mean()
            # Match pair confidence to measured design-score separation. A 2-point
            # difference must not demand the same unbounded margin as a 60-point defect.
            temperature=torch.where(fine_pair,4/safe_sigma,8.)
            preference_target=torch.sigmoid(temperature*gap)
            ranking=(F.binary_cross_entropy_with_logits(temperature*(wins-losers),preference_target,reduction='none')*safe_weights).mean()
            ref_loss=wins.new_zeros(())
            if step%4==0 and len(exemplars):
                chosen=rng.integers(len(exemplars),size=6);real=torch.as_tensor(exemplars[chosen].reshape(-1,*exemplars.shape[2:]),device=device,dtype=torch.float32)/255
                values=model(real)['critic'].reshape(-1,2);likes=torch.as_tensor(weights[chosen],device=device);likes=likes/likes.mean().clamp_min(1)
                ref_loss=(F.softplus(-6*(values[:,0]-values[:,1]))*likes).mean()
                bad=torch.as_tensor(data['pixels'][rng.choice(negatives,size=len(chosen))],device=device,dtype=torch.float32)/255
                ref_loss+=.5*(F.softplus(-6*(values[:,0]-model(bad)['critic']))*likes).mean()
            geom,attrs,types,ce,design,absolute,risk=components
            with torch.inference_mode():old_score=teacher(b['pixels'].float()/255)['critic']
            coarse=torch.tensor([metadata[int(i)]['rejected'] for i in ids],device=device,dtype=torch.float32)
            retention=((out['critic']-old_score).square()*coarse).mean()
            uniform_ids=rng.choice(indices['train'],size=16)
            uniform=batch(data,uniform_ids,device);point=model(uniform['pixels'].float()/255)
            uniform_absolute=F.smooth_l1_loss(point['critic'],uniform['objective']/100,beta=.08)
            uniform_design=F.mse_loss(point['design'],uniform['dimensions']/point['design'].new_tensor(SCORE_MAXIMA))
            uniform_risk=F.binary_cross_entropy_with_logits(point['risk'],uniform['rejected'])
            natural_mask=torch.tensor([metadata[int(i)]['negative'] is None and not metadata[int(i)]['rejected'] and metadata[int(i)]['maxProtectedRegionOcclusion']==0 for i in ids],device=device,dtype=torch.float32)
            safe_fit=(((out['critic']-b['objective']/100)/safe_sigma).square()*natural_mask).sum()/natural_mask.sum().clamp_min(1)
            loss=geom+.2*attrs+.2*types+.15*ce+3*(design+uniform_design)+30*absolute+20*uniform_absolute+score_gap_regression+ranking+safe_fit+.4*ref_loss+.5*(risk+uniform_risk)+3*retention
            if not torch.isfinite(loss):raise FloatingPointError('Nonfinite loss; no checkpoint published')
            optimizer.zero_grad(set_to_none=True);loss.backward();nn.utils.clip_grad_norm_(model.parameters(),2.);optimizer.step()
            stats.append([float(t.detach().cpu()) for t in (loss,geom,attrs,types,ce,design,absolute,score_gap_regression,ranking,ref_loss)])
        val,_=evaluate(model,data,indices['validation'],pairs['validation'],metadata,device);c=val['critic_head'];criterion=.4*(c['pearson'] or 0)+.3*(c['safeCandidates']['pearson'] or 0)+.2*(c['safeCandidates']['spearman'] or 0)+.1*c['pairAccuracy']
        criterion-=2*max(0,.70-(c['pearson'] or 0))+2*max(0,.84-c['pairAccuracy'])
        means=np.mean(stats,axis=0)
        if criterion>best+.0001:
            best,best_epoch=criterion,epoch;best_state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
            progress_path=ROOT/'results/plog_v21/validation_best.pt';progress_tmp=progress_path.with_suffix('.tmp')
            torch.save({'feature_version':FEATURE_VERSION,'model_state_dict':best_state,'selected_epoch':epoch,'selectionSplit':'validation','testNotEvaluated':True},progress_tmp);progress_tmp.replace(progress_path)
        history.append(dict(epoch=epoch,phase='warmup' if epoch<=args.warmup_epochs else 'finetune',trainLoss=float(means[0]),geometryLoss=float(means[1]),attributeBCE=float(means[2]),typeCE=float(means[3]),styleCarrierCE=float(means[4]),designMSE=float(means[5]),objectiveLoss=float(means[6]),rankGapMSE=float(means[7]),preferenceLoss=float(means[8]),likesWeightedReferenceLoss=float(means[9]),validationPearson=c['pearson'],validationSpearman=c['spearman'],validationPairAccuracy=c['pairAccuracy'],validationSafePearson=c['safeCandidates']['pearson'],validationSafeSpearman=c['safeCandidates']['spearman']))
        args.report.parent.mkdir(parents=True,exist_ok=True);(args.report.parent/'plog_training_v2_progress.json').write_text(json.dumps({'history':history,'bestEpoch':best_epoch,'testNotEvaluated':True},indent=2))
        print(f"epoch {epoch:02d} {history[-1]['phase']} loss {means[0]:.4f} val Pearson {c['pearson']:.4f} pair {c['pairAccuracy']:.4f} safe {c['safeCandidates']['pearson']:.4f}/{c['safeCandidates']['spearman']:.4f}",flush=True);scheduler.step()
        if epoch>args.warmup_epochs+5 and epoch-best_epoch>=args.patience:break
    model.load_state_dict(best_state);validation,raw=evaluate(model,data,indices['validation'],pairs['validation'],metadata,device)
    target=data['objective'][indices['validation']];slope=max(.001,float(np.cov(raw,target)[0,1]/max(1e-8,np.var(raw,ddof=1))));calibration=[slope,float(target.mean()-raw.mean()*slope)]
    test,_=evaluate(model,data,indices['test'],pairs['test'],metadata,device,calibration)
    baseline_test,_=evaluate(teacher,data,indices['test'],pairs['test'],metadata,device)
    corpus=json.loads((ROOT/'dataset/plog_exemplars_hq/clean_manifest.json').read_text());sealed=json.loads((ROOT/'results/plog_v2/sealed_models_sha256.json').read_text())
    if any(hashlib.sha256((ROOT/f).read_bytes()).hexdigest()!=sha for f,sha in sealed.items()):raise RuntimeError('Sealed artifact changed')
    full_seal=json.loads((ROOT/'results/plog_v21/sealed_before.json').read_text())
    if any(hashlib.sha256((ROOT/f).read_bytes()).hexdigest()!=sha for f,sha in full_seal.items()):raise RuntimeError('Sealed core or YuNet changed')
    result={'model':'ScrapbookAestheticLayoutNet v2.1','featureVersion':FEATURE_VERSION,'visualSize':list(VISUAL_SIZE),'parameterCount':sum(p.numel() for p in model.parameters()),'architecture':{'encoder':'ImageNet-pretrained MobileNetV3-Small','fpnLevels':[4,8,12],'decoderLayers':4,'parentSlots':16,'decorationChildren':'retained in full layer JSON'},'pretrainedWeights':'MobileNet_V3_Small_Weights.IMAGENET1K_V1','device':str(device),'epochsRun':len(history),'selectedEpoch':best_epoch,'warmupEpochs':args.warmup_epochs,'trainingSeconds':time.perf_counter()-start,'candidateCount':len(metadata),'splitCandidateCounts':dict(collections.Counter(splits)),'splitEvents':{s:sorted({metadata[i]['event'] for i in indices[s]}) for s in indices},'holdoutRenderEvents':meta['heldOutEvents'],'referenceCount':len(exemplars),'referenceSplitsUsed':['train'],'cleanCorpusSplitCounts':corpus['splitCounts'],'preferenceSupervision':{'generated':'Same-source measured score gaps; all-element labels from rendered layers.','references':'Training authors only. Log(1+source-reported likes) weighted original-vs-degraded/grid preferences; constructed labels, not human preference annotations.','missingLikes':'Canva uses neutral weight 1; no fabricated engagement.','score_gap_regression':'Score-gap regression based on relative preference differences.'},'critic_head':test['critic_head'],'validation':validation,'test':test,'calibration':{'scale':slope,'offset':calibration[1],'fitSplit':'validation'},'history':history,'acceptance':{'pearsonAtLeast070':(test['critic_head']['pearson'] or 0)>=.70,'pairAccuracyAtLeast084':test['critic_head']['pairAccuracy']>=.84,'safePearsonAtLeast035':(test['critic_head']['safeCandidates']['pearson'] or 0)>=.35,'safeSpearmanAtLeast035':(test['critic_head']['safeCandidates']['spearman'] or 0)>=.35},'sealedArtifactsUnchanged':True}
    args.checkpoint.parent.mkdir(parents=True,exist_ok=True);tmp=args.checkpoint.with_suffix('.tmp');torch.save({'feature_version':FEATURE_VERSION,'model_state_dict':best_state,'critic_calibration':calibration,'selected_epoch':best_epoch,'architecture':result['architecture']},tmp);tmp.replace(args.checkpoint)
    result['initializeCheckpointSha256']=hashlib.sha256(args.initialize.read_bytes()).hexdigest()
    result['warmStartBaselineCurrentProtocol']={'validation':baseline_validation,'test':baseline_test,'testEvaluatedAfterEpochSelection':True}
    result['sealedCoreAndYuNetUnchanged']=True
    result['samplingProtocol']='One third natural same-source safe pairs, one third all qualified pairs, one third whole training pool; validation only selects epochs.'
    result['regressionProtocol']={'uniformTrainingImagesPerStep':16,'absoluteWeights':[30,20],'coarsescore_gap_regressionWeight':40,'naturalSafescore_gap_regressionWeight':2/safe_sigma**2,'qualifiedPairWeight':4,'safeScoreStdFromTrainingOnly':safe_sigma,'pairTargets':'sigmoid(temperature*measured_gap); natural safe temperature=4/train_sigma, others=8; constructed design targets, not human probabilities.'}
    result['architecture']['criticRefinement']='160->48->1 zero-initialized residual; image only, no safety flags or design labels at inference'
    result['stagedTrainingProtocol']='Residual stage precommitted using validation only before previous stage test. Previous-stage test output was not inspected for model or hyperparameter selection.'
    result['selectionProtocol']='Validation-only weighted overall/safe correlations and pair accuracy, penalizing validation Pearson below .70 or pair accuracy below .84; test evaluated once after selection.'
    result['safeCohortDefinition']='negative is None, not rejected, exactly zero measured protected-region occlusion; hard variants reported separately in corpus.'
    args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(test['critic_head']),flush=True)
    from PIL import Image,ImageDraw
    curve=Image.new('RGB',(1000,430),'white');draw=ImageDraw.Draw(curve)
    for j,(key,color) in enumerate([('validationPearson','#2866a3'),('validationPairAccuracy','#c05a38'),('validationSafePearson','#347d4a'),('validationSafeSpearman','#8256aa')]):
        pts=[(35+i*930/max(1,len(history)-1),395-350*max(0,r[key] or 0)) for i,r in enumerate(history)]
        if len(pts)>1:draw.line(pts,fill=color,width=3)
        draw.text((40,15+20*j),key,fill=color)
    curve.save(args.report.parent/'plog_training_curve.png')
    from backend.eval_unseen_plogs import run_eval
    run_eval(args.checkpoint,dataset=args.dataset)

if __name__=='__main__':main()
