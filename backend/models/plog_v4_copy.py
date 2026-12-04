"""Explicit memories plus measured evidence; optional evidence-constrained remote enhancement."""
import base64, io, json, os, re, subprocess, urllib.request
from datetime import datetime
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from backend.models.plog_scene_tagger import tag_photo
ROOT=Path(__file__).resolve().parents[2]
PORTRAIT_TERMS=('合照','看镜头','微笑','笑脸','笑容','表情','正脸','面对镜头','镜头前','笑了','笑得','合影','这张都在笑')
CLICHE_BLACKLIST=('把喜欢的片段收好','不必急着给它们排出轻重','留给下一次见面','不用每一张都配上一个很大的故事','不替没拍到的事情编故事','下次见面接着聊','这一页先收好')
ROBOTIC_BLACKLIST=('这页共','日期记作','按加入顺序排列','依加入顺序排列，完整留下','偏暖的颜色贯穿这','细节也留下')
CATALOG={
 'craft':('手作市集与小物','市集 手作 小物 手工 陶艺 market workshop'),
 'food':('探店美食','探店 美食 咖啡 吃 brunch cafe food'),
 'beach':('海边晴空','海边 beach seaside'), 'autumn':('秋日公园','秋日 公园 autumn park'),
 'people':('同行记录','聚会 朋友 合照 people party'), 'campus':('校园','校园 毕业 campus graduation'),
 'music':('音乐','音乐 演出 电影 music concert'), 'city':('城市日常','日常 城市 city travel'),
}

def cliche_hits(value):
    text=json.dumps(value,ensure_ascii=False) if not isinstance(value,str) else value
    return [word for word in CLICHE_BLACKLIST if word in text]

def capture_metadata(photos,data):
    times=[]
    for photo in photos:
        value=photo.get('capturedAt')
        if not value:
            with Image.open(photo['path']) as image:
                exif=image.getexif();value=exif.get(36867) or exif.get(306)
        if value:
            for fmt in ('%Y:%m:%d %H:%M:%S','%Y-%m-%dT%H:%M:%S','%Y-%m-%d %H:%M:%S'):
                try:times.append(datetime.strptime(str(value)[:19],fmt));break
                except ValueError:pass
    date=min(times) if times else datetime.now()
    span=f'{min(times):%H:%M}–{max(times):%H:%M}' if times else ''
    return {'dateLabel':date.strftime('%Y.%m.%d'),'timeSpan':span,'dateSource':'exif' if times else 'current_local_date','pageIndex':data.get('pageIndex',0),'pageCount':data.get('pageCount',1)}

def evidence(photos,features):
    upper_blue=[];green=[];warm=[];brightness=[]
    for p in photos:
        with Image.open(p['path']) as im:a=np.asarray(im.convert('RGB').resize((96,128)))
        hsv=cv2.cvtColor(a,cv2.COLOR_RGB2HSV);h,s,v=hsv.transpose(2,0,1)
        upper_blue.append(float(((h[:51]>85)&(h[:51]<125)&(s[:51]>45)).mean()))
        brightness.append(float(v.mean()/255))
        green.append(float(((h>28)&(h<85)&(s>45)&(v>45)).mean()))
        warm.append(float((((h<28)|(h>170))&(s>55)&(v>55)).mean()))
    counts=[len(p.get('faces',[])) for p in photos]
    return {'totalFaces':sum(counts),'faceBearingPhotos':sum(n>0 for n in counts),'faceCounts':counts,
            'brightness':float(features[0]),'warmth':float(features[2]),'saturation':float(features[3]),
            'skyEligiblePhotoRate':float(features[11]),'upperBluePixelRate':float(np.mean(upper_blue)),
            'greenPixelRate':float(np.mean(green)),'warmColourPixelRate':float(np.mean(warm)),
            'scenePhotos':[{**tag_photo(p['path']), 'faces':counts[i], 'cues':{'upperBlue':upper_blue[i],'green':green[i],'brightness':brightness[i]}} for i,p in enumerate(photos)],
            'visualEvidenceScope':'YuNet, local ImageNet Top-5 and measured pixel cues'}


def copy_allowed(value,ev):
    if any(word in value for word in ROBOTIC_BLACKLIST):
        return False
    return ev['totalFaces']>=2 or not any(word in value for word in PORTRAIT_TERMS)


def local_copy(payload):
    code = '''
import {structuredCopy} from './shared/plogCopy.mjs';
import catalog from './shared/sceneConcepts.mjs';
import {albumObservations,sceneObservations} from './shared/sceneEvidence.mjs';
let input='';
for await (const chunk of process.stdin) input+=chunk;
const payload=JSON.parse(input), ev=payload.evidence;
ev.scenePhotos=ev.scenePhotos.map(photo=>({...photo,observations:sceneObservations(photo.top,photo.faces,photo.cues,catalog)}));
ev.sceneConcepts=albumObservations(ev.scenePhotos);
if(payload.preferredConcept){
 const index=ev.sceneConcepts.findIndex(row=>row.id===payload.preferredConcept);
 if(index>0)ev.sceneConcepts.unshift(...ev.sceneConcepts.splice(index,1));
}
console.log(JSON.stringify({copy:structuredCopy(payload),evidence:ev}));
'''
    run = subprocess.run(['node','--input-type=module','-e',code], input=json.dumps(payload,ensure_ascii=False),
                         capture_output=True,text=True,cwd=ROOT,timeout=10,check=True)
    return json.loads(run.stdout)


def visual_preference(photos, concepts, key, base, model):
    ids = [row['id'] for row in concepts]
    content = [{'type':'text','text':f'Select the best supported scene from these IDs: {ids}. Return JSON with only sceneId. Use null if uncertain.'}]
    for photo in photos:
        with Image.open(photo['path']) as image:
            image.thumbnail((384,384),Image.Resampling.LANCZOS)
            buffer=io.BytesIO()
            image.convert('RGB').save(buffer,'JPEG',quality=74)
        content.append({'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(buffer.getvalue()).decode()}})
    request=urllib.request.Request(base.rstrip('/')+'/chat/completions',
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},
        data=json.dumps({'model':model,'temperature':0,'max_tokens':50,
                         'response_format':{'type':'json_object'},'messages':[{'role':'user','content':content}]}).encode())
    with urllib.request.urlopen(request,timeout=5) as response:
        proposal=json.loads(json.loads(response.read(200_000))['choices'][0]['message']['content'])
    if isinstance(proposal,dict) and set(proposal)=={'sceneId'} and proposal['sceneId'] in ids:
        return proposal['sceneId']
    return None


def validate_remote(proposal,ev,intent,local):
    if not isinstance(proposal,dict) or set(proposal)!={'displayTitle','lead','photoCaptions','metaTags'}:return False
    if not all(isinstance(proposal[k],str) for k in ('displayTitle','lead')):return False
    if not all(isinstance(proposal[k],list) and all(isinstance(t,str) for t in proposal[k]) for k in ('photoCaptions','metaTags')):return False
    text=json.dumps(proposal,ensure_ascii=False)
    if not copy_allowed(text,ev) or cliche_hits(text):return False
    if len(proposal['displayTitle'])+len(proposal['lead'])+len(local['body'])+sum(map(len,proposal['photoCaptions']))+len(local['metaStrip'])>120:return False
    if not 28<=len(proposal['lead'])<=48 or not 2<=len(proposal['photoCaptions'])<=3:return False
    # Conservative lexical gate: a remote writer cannot add new content characters
    # beyond explicit context, measured local prose and ordinary joining words.
    allowed=set(re.findall(r'[\u4e00-\u9fff]',intent+json.dumps(local,ensure_ascii=False)+'与和也在的了是这次今天'))
    if any(c not in allowed for c in re.findall(r'[\u4e00-\u9fff]',text)):return False
    return all(tag in intent for tag in proposal['metaTags'])

def generate_copy(data,photos,features,vlm_hook=None):
    ev=evidence(photos,features);intent=str(data.get('userIntent') or '').strip()
    if len(intent)>110:raise ValueError('背景请控制在110字内')
    dates=capture_metadata(photos,data)
    payload={'intent':intent,'photoCount':len(photos),'evidence':ev,**{k:dates[k] for k in ('dateLabel','timeSpan','pageIndex','pageCount')}}
    draft=local_copy(payload)
    local, ev=draft['copy'], draft['evidence']
    status='local_no_key'
    visual_key=os.environ.get('SHIYE_VLM_API_KEY')
    if visual_key:
        try:
            base=os.environ.get('SHIYE_VLM_BASE_URL','https://api.openai.com/v1')
            model=os.environ.get('SHIYE_VLM_MODEL','gpt-4o-mini')
            preferred=visual_preference(photos,ev['sceneConcepts'],visual_key,base,model)
            if preferred:
                revised=local_copy({**payload,'preferredConcept':preferred})
                local,ev=revised['copy'],revised['evidence']
                status='remote_visual_grounded'
            else:status='remote_visual_rejected_local_fallback'
        except Exception:status='remote_visual_failed_local_fallback'
    key=os.environ.get('SHIYE_LLM_API_KEY');model=os.environ.get('SHIYE_LLM_MODEL');base=os.environ.get('SHIYE_LLM_BASE_URL')
    if key and model and base and not visual_key:
        try:
            # Only text and objective evidence leave the device; never image data.
            message={'userIntent':intent,'evidence':ev,'photoCount':len(photos),'captureMetadata':dates}
            request=urllib.request.Request(base.rstrip('/')+'/chat/completions',headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},data=json.dumps({'model':model,'temperature':.3,'response_format':{'type':'json_object'},'messages':[{'role':'system','content':'Return exactly JSON {displayTitle,lead,photoCaptions,metaTags}. Use only explicit user facts and supplied evidence. No invented expressions or objects. Lead 28–48 Chinese characters; 2–3 captions of 6–12 characters.'},{'role':'user','content':json.dumps(message,ensure_ascii=False)}]}).encode())
            with urllib.request.urlopen(request,timeout=3) as response:proposal=json.loads(json.loads(response.read())['choices'][0]['message']['content'])
            if validate_remote(proposal,ev,intent,local):
                local.update(displayTitle=proposal['displayTitle'],lead={'long':proposal['lead'],'short':proposal['lead'] if len(proposal['lead'])<=32 else local['lead']['short']},photoCaptions=proposal['photoCaptions'],metaTags=proposal['metaTags']);status='remote_grounded'
            else:status='remote_rejected_local_fallback'
        except Exception:status='remote_failed_local_fallback'
    metadata=' '.join(str(data.get(k) or '') for k in ('title','event','tags','userIntent')).lower()
    eligible=[(sum(word in metadata for word in entry[1].split()),scene) for scene,entry in CATALOG.items() if scene!='people' or ev['totalFaces']>=2]
    visual=ev['sceneConcepts'][0]['id'] if ev['sceneConcepts'] else ''
    scene=max(eligible)[1] if max(eligible)[0] else {'group':'people','graduation':'campus','pottery':'craft','craft':'craft','coffee':'food','dining':'food','dessert':'food','coast':'beach','green':'autumn'}.get(visual,'city')
    # Keep the old long/short contract; the new renderer receives the explicit schema.
    long=local['lead']['long']+local['body'];short=local['lead']['short']+local['body']
    rendered=[local['displayTitle'],long,short,*local['photoCaptions'],local['metaStrip']]
    if cliche_hits(rendered) or not all(copy_allowed(t,ev) for t in rendered):raise RuntimeError('文案没有通过本地证据与措辞检查')
    return {**local,'long':long,'short':short,'notes':local['photoCaptions'],'scene':scene,'sceneName':CATALOG[scene][0],'evidence':ev,'captureMetadata':dates,'userIntentAccepted':bool(intent),'userIntentRejected':bool(local['rejectedClauses']),'portraitLanguageAllowed':ev['totalFaces']>=2,'vlmStatus':status,'explicitUserContext':intent,'clicheBlacklistHits':len(cliche_hits(rendered))}
