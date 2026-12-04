"""Local V4 inference service; sealed weights + persistent Chromium worker."""
import hashlib,json,select,subprocess,threading,time,uuid,shutil
from collections import OrderedDict
from pathlib import Path
import torch
from backend.models.plog_v4_brain import ROOT,THEMES,load_brain,page_tensor
from backend.models.plog_v4_input import unique_photo_indices
from backend.models.plog_v4_copy import generate_copy,copy_allowed
from backend.models.plog_depth import depth_inputs
from backend.models.plog_v4_carrier_router import (
    compute_r_com, expand_carrier_candidates, passes_symbolic_guardrails,
    symbolic_guardrail_failures,
)

NAMES=dict(zip(THEMES,['墨绿黑板日记','黑白杂志','暖纸拼贴','模糊电影','晴日日历','天空留白']))
DIRECTORY=ROOT/'results/plog_v4/runtime'

def intent_prior(proposal, intent):
    """Explainable candidate prior only; the frozen critic remains the selector."""
    dark=any(w in intent for w in ('电影','夜晚','安静','独处','雨天'))
    paper=any(w in intent for w in ('便签','清单','记下来','票根'))
    rows=[]
    for item in proposal:
        multiplier=1.25 if dark and item['theme'] in ('blur_cinema','dark_chalkboard','bw_editorial') else 1.0
        if paper and item['theme'] in ('warm_paper','bw_editorial','sunny_calendar'):multiplier*=1.15
        rows.append(dict(item,probability=item['probability']*multiplier,intentPriorMultiplier=multiplier))
    total=sum(p['probability'] for p in rows)
    return [dict(p,probability=p['probability']/total) for p in rows] if total else rows


def assign_variations(proposal, seed, excluded, page_mirror=None):
    for index,p in enumerate(proposal):
        for offset in range(6):
            variant=(seed+index+offset)%6
            if page_mirror is not None:variant=(variant//2)*2+page_mirror
            signature=f"{p['theme']}:{p['carrierMode']}:{variant%2}:{variant//2}"
            if signature not in excluded:break
        else:continue
        yield dict(p,mirror=bool(variant%2),paletteVariant=variant//2,variationSignature=signature)


class V4Service:
    def __init__(self,vlm_hook=None):
        self.router,self.critic=load_brain();self.lock=threading.RLock();self.worker=None
        self.log=None;self.last_ms=None;self.cache=OrderedDict();self.vlm_hook=vlm_hook

    def render(self,layouts):
        if self.worker is None or self.worker.poll() is not None:
            DIRECTORY.mkdir(parents=True,exist_ok=True)
            self.log=(DIRECTORY/'worker.log').open('a')
            self.worker=subprocess.Popen(['node',str(ROOT/'backend/plog_web_renderer/v4_worker.mjs')],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,text=True,bufsize=1)
        self.worker.stdin.write(json.dumps({'layouts':layouts},ensure_ascii=False)+'\n');self.worker.stdin.flush()
        if not select.select([self.worker.stdout],[],[],240)[0]:
            self.worker.kill();self.worker.wait();raise RuntimeError('V4 浏览器渲染超时，请重试')
        line=self.worker.stdout.readline()
        if not line:raise RuntimeError('V4 浏览器进程提前退出')
        response=json.loads(line)
        if response.get('error'):raise RuntimeError(response['error'])
        return response['reports']

    def maintain_artifacts(self,candidates):
        while len(self.cache)>64:self.cache.popitem(last=False)
        for row in candidates:Path(row['report']['output']).parent.touch()
        jobs=sorted((DIRECTORY/'jobs').iterdir(),key=lambda p:p.stat().st_mtime,reverse=True)
        for old in jobs[25:]:
            if old.is_dir():shutil.rmtree(old)
        for key,row in list(self.cache.items()):
            if not Path(row['report']['output']).is_file():del self.cache[key]

    def generate(self,entries,data):
        if len(entries)>6:
            album_started=time.perf_counter()
            # Execute exactly the browser's pure pagination function, not a port.
            records=[{'index':i,'capturedAt':m.get('capturedAt') or self.capture_time(image)} for i,(image,m) in enumerate(entries)]
            code="import {balancedPages} from './shared/plogLayout.mjs';let s='';for await(const c of process.stdin)s+=c;console.log(JSON.stringify(balancedPages(JSON.parse(s))));"
            pages=json.loads(subprocess.run(['node','--input-type=module','-e',code],input=json.dumps(records),capture_output=True,text=True,check=True,cwd=ROOT).stdout)
            results=[]
            for index,page in enumerate(pages):
                result=self.generate([entries[r['index']] for r in page],{**data,'pageIndex':index,'pageCount':len(pages),'variationSeed':data.get('variationSeed',0)+index*3})
                results.append(result)
            return {**results[0],'pages':[r['selected'] for r in results],'pageCopies':[r['copyGate'] for r in results],'pagination':[len(page) for page in pages],'albumPhotoCount':len(entries),'renderMs':(time.perf_counter()-album_started)*1000}
        return self._generate_page(entries,data)

    @staticmethod
    def capture_time(image):
        value=image.getexif().get(36867) or image.getexif().get(306)
        return str(value).replace(':','-',2).replace(' ','T') if value else None

    def _generate_page(self,entries,data):
        with self.lock:
            started=time.perf_counter()
            seed=data.get('variationSeed',0)
            if isinstance(seed,bool) or not isinstance(seed,int) or not 0<=seed<2**32:raise ValueError('variationSeed must be a nonnegative 32-bit integer')
            signatures=data.get('excludeSignatures',[])
            if not isinstance(signatures,list) or len(signatures)>100 or any(not isinstance(v,str) or len(v)>120 for v in signatures):raise ValueError('excludeSignatures must contain at most 100 short strings')
            source=DIRECTORY/'sources';source.mkdir(parents=True,exist_ok=True)
            paths=[];metadata=[]
            # Hero moves to slot zero, with every source included at most once.
            entries=sorted(entries,key=lambda pair:not pair[1].get('preferred',False))
            for image,meta in entries:
                key=hashlib.sha256(image.tobytes()+str(image.size).encode()).hexdigest()
                path=source/f'{key}.jpg'
                if not path.exists():image.save(path,quality=96)
                paths.append(str(path));metadata.append({**meta,'capturedAt':meta.get('capturedAt') or self.capture_time(image)})
            dedup=unique_photo_indices(paths);paths=[paths[i] for i in dedup['kept']];metadata=[metadata[i] for i in dedup['kept']]
            if len(paths)<2:raise ValueError('去重后不足两张不同照片，请再选一张')
            features,photos=self.router.analyze(paths)
            for photo,meta in zip(photos,metadata):photo['capturedAt']=meta.get('capturedAt')
            album=hashlib.sha256('|'.join(paths).encode()).hexdigest()
            excluded=[x for x in data.get('excludeThemes',[]) if x in THEMES]
            proposal=self.router.candidates(features,album,excludeThemes=excluded,seed=seed)
            requested=data.get('themeKey')
            if requested in THEMES:
                if requested=='sky_bleed' and features[11]<=0:raise ValueError('这组照片没有适合铺底的天空或净空区')
                proposal=[{'theme':requested,'probability':next((p['probability'] for p in proposal if p['theme']==requested),float(torch.softmax(self.router(torch.tensor(features)),0)[THEMES.index(requested)]))}]
            history_relaxed=False
            if requested not in THEMES and len(proposal)<3:
                # Keep the current theme excluded, but relax older history so
                # automatic requests retain a four-theme candidate budget.
                proposal=self.router.candidates(features,album,excludeThemes=excluded[:1],seed=seed)
                history_relaxed=True
            proposal=intent_prior(proposal,str(data.get('userIntent') or ''))
            carrier_mode=data.get('carrierMode','auto')
            proposal=expand_carrier_candidates(proposal,features,carrier_mode)
            pair_history=data.get('excludeThemeCarrierPairs',[])
            if not isinstance(pair_history,list) or any(not isinstance(v,str) for v in pair_history):raise ValueError('excludeThemeCarrierPairs must be a string list')
            if pair_history:
                eligible=proposal
                if requested not in THEMES:
                    with torch.inference_mode():probabilities=torch.softmax(self.router(torch.tensor(features)),0).tolist()
                    all_themes=[{'theme':theme,'probability':probabilities[i]} for i,theme in enumerate(THEMES) if (theme!='sky_bleed' or features[11]>0) and theme not in excluded]
                    all_modes=[carrier_mode] if carrier_mode!='auto' else ['bare','sticky_note','receipt']
                    eligible=[dict(row,carrierMode=mode) for row in all_themes for mode in all_modes if mode=='bare' or row['theme'] not in ('blur_cinema','sky_bleed')]
                fresh=[p for p in eligible if f"{p['theme']}:{p['carrierMode']}" not in pair_history]
                if fresh:proposal=sorted(fresh,key=lambda p:-p['probability'])[:5]

            intent_text=str(data.get('userIntent') or '')
            for candidate in proposal:
                prefers=(candidate['carrierMode']=='sticky_note' and any(w in intent_text for w in ('便签','清单','记下来'))) or (candidate['carrierMode']=='receipt' and any(w in intent_text for w in ('票根','清单')))
                candidate['carrierPriorMultiplier']=1.15 if prefers else 1.0
                candidate['probability']*=candidate['carrierPriorMultiplier']
            probability_total=sum(c['probability'] for c in proposal)
            for candidate in proposal:candidate['probability']/=probability_total
            proposal=list(assign_variations(proposal,seed,set(signatures),data.get('pageIndex',0)%2 if data.get('pageCount',1)>1 else None))
            if not proposal:raise ValueError('已展示全部变体，请清空历史后再试')
            r_com=sum(compute_r_com(p) for p in paths)/len(paths)
            job=uuid.uuid4().hex;folder=DIRECTORY/'jobs'/job;folder.mkdir(parents=True)
            copy=generate_copy(data,photos,features,vlm_hook=self.vlm_hook)
            depth_mode=data.get('depthPopMode','auto')
            if depth_mode not in ('auto','on','off'):
                raise ValueError('主体破框选项无效')
            photos=depth_inputs(photos,depth_mode)
            cache_key=hashlib.sha256(json.dumps({'rendererVersion':'V6.1','depthPopMode':depth_mode,'pageIndex':data.get('pageIndex',0),'pageCount':data.get('pageCount',1),'carrierMode':carrier_mode,'paths':paths,'metadata':metadata,'title':data.get('title'),'intent':data.get('userIntent'),'perspective':data.get('perspective'),'copy':{k:copy[k] for k in ['scene','long','short','notes','displayTitle','metaStrip']}},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            layouts=[]
            for p in proposal:
                theme=p['theme'];diary=copy['long' if theme in ['dark_chalkboard','bw_editorial','warm_paper'] else 'short']
                intent=copy['userIntentAccepted']
                person=data.get('perspective') or {}
                if not copy.get('lead') and person.get('name') and not intent and copy_allowed(str(person['name']),copy['evidence']):diary=f"我是{person['name']}。"+diary
                layouts.append({'theme':theme,'photos':photos,'depthPopMode':depth_mode,'photoLabels':[(str(m.get('memberName') or '今天') if copy_allowed(str(m.get('memberName') or ''),copy['evidence']) else '今天')+f' · {i+1:02d}' for i,m in enumerate(metadata)],
                    'backgroundIndex':next((i for i,p in enumerate(photos) if p['skyEligible']),0),'diary':diary,
                    'decorationSeed':max(1,int(hashlib.sha256(f"{album}:{p['variationSignature']}".encode()).hexdigest()[:8],16)&0x7fffffff),
                    'notes':copy['notes'],'displayTitle':copy['displayTitle'],'structuredCopy':copy,'metaStrip':copy['metaStrip'],
                    'mirror':p['mirror'],'paletteVariant':p['paletteVariant'],'variationSignature':p['variationSignature'],'carrierMode':p['carrierMode'],'inputDeduplicated':True,'output':str(folder/f"{theme}__{p['carrierMode']}__{p['variationSignature'].split(':')[-2]}_{p['paletteVariant']}.png")})
            (folder/"layouts.json").write_text(json.dumps(layouts,ensure_ascii=False,indent=2))
            pending=[l for l in layouts if (cache_key,l['variationSignature']) not in self.cache or not Path(self.cache[(cache_key,l['variationSignature'])]['report']['output']).is_file()]
            reports=self.render(pending) if pending else []
            accepted=[r for r in reports if passes_symbolic_guardrails(r)]
            rejected=[{'theme':l['theme'],'carrierMode':l['carrierMode'],
                       'failures':symbolic_guardrail_failures(r),'report':r}
                      for l,r in zip(pending,reports) if not passes_symbolic_guardrails(r)]
            with torch.inference_mode():
                scores=self.critic.score(self.critic(torch.stack([page_tensor(r['output']) for r in accepted]))).tolist() if accepted else []
            for report,score in zip(accepted,scores):
                layout=next(l for l in pending if l['output']==report['output'])
                theme=layout['theme'];mode=layout['carrierMode']
                self.cache[(cache_key,layout['variationSignature'])]={
                    'themeKey':theme,'theme':NAMES[theme],'carrierMode':mode,
                    'mirror':layout['mirror'],'paletteVariant':layout['paletteVariant'],'variationSignature':layout['variationSignature'],
                    'rCom':r_com,'guardrailsPassed':passes_symbolic_guardrails(report),
                    'criticScore':score,'photoCoverage':report['photoCoverage'],
                    'faceOcclusionRate':report['faceOcclusionRate'],'sourcePhotoCount':len(paths),
                    'photoIds':[m['id'] for m in metadata],
                    'imageUrl':f"/api/plog_v4_assets/{job}/{Path(report['output']).name}",
                    'width':1800,'height':2400,'metaStrip':copy['metaStrip'],'pageLabel':copy['pageLabel'],'copy':copy,'report':report}
            candidates=[]
            pending_keys={l['variationSignature'] for l in pending}
            for p in proposal:
                cached=self.cache.get((cache_key,p['variationSignature']))
                if cached and Path(cached['report']['output']).is_file() and passes_symbolic_guardrails(cached['report']):
                    self.cache.move_to_end((cache_key,p['variationSignature']))
                    candidates.append({**cached,'routerProbability':p['probability'],
                                       'intentPriorMultiplier':p.get('intentPriorMultiplier',1.0),'carrierPriorMultiplier':p.get('carrierPriorMultiplier',1.0),'cached':p['variationSignature'] not in pending_keys})
            (folder/'guardrail_log.json').write_text(json.dumps(rejected,ensure_ascii=False,indent=2))
            if not candidates:raise RuntimeError('候选未通过人脸安全或完整文字检查，请换照片重试')
            candidates.sort(key=lambda r:-r['criticScore']);result={'version':'V4','selected':candidates[0],'candidates':candidates,'deduplication':dedup,
                'copyGate':copy,'criticLoaded':True,'carrierModeRequested':carrier_mode,'rCom':r_com,
                'proposedCandidateCount':len(proposal),'guardrailsPassRate':len(candidates)/len(proposal),
                'rejectedCandidates':rejected,'renderMs':(time.perf_counter()-started)*1000,'historyReset':history_relaxed or all(t in excluded for t in THEMES if t!='sky_bleed' or features[11]>0)}
            self.maintain_artifacts(candidates)
            self.last_ms=result['renderMs'];(folder/'response.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
            return result
