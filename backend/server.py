"""Local inference, album reconstruction, and face-safe scrapbook rendering."""
from __future__ import annotations

import base64
import io
import json
import mimetypes
import os
import socket
import ssl
import subprocess
import math
from pathlib import Path
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

import numpy as np
from PIL import Image, ImageOps
import torch

ROOT_DIR=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT_DIR))

from backend.models.coop_rooms import CoopRooms
from backend.models.plog_v4_service import V4Service, DIRECTORY as V4_DIRECTORY
from backend.judge_report import build_report
from backend.models.album_inference import PersonEdgeGAT, infer_people, load_album_model
from backend.models.album_reconstruction import reconstruct
from backend.models.parametric_plog_engine import generate, select_best
from backend.models.photo_analyzer import FACE_MODEL, album_pair_rows, analyze_photo, detect_faces, load_story_model, story_roles
from backend.models.plog_aesthetic_scorer import guard_boxes, load_critic
from backend.models.saliency_layout import Box, SaliencyLayoutOptimizer, compute_iou

PUBLIC=ROOT_DIR/'public'
DIST=ROOT_DIR/'dist'
CHECKPOINTS=ROOT_DIR/'checkpoints'
EVENT_PATH=CHECKPOINTS/'e2e_ca_event_net.pt'
PERSON_PATH=CHECKPOINTS/'person_edge_gat.pt'
PLOG_PATH=CHECKPOINTS/'plog_style_layout_net.pt'
RELATIONS=('Redundant','PopOut','BTS','Reverse180')

torch.set_num_threads(3)
EVENT=load_story_model(EVENT_PATH) if EVENT_PATH.is_file() else None
PERSON=load_album_model(PERSON_PATH,PersonEdgeGAT)
CRITIC=load_critic(PLOG_PATH)
MODELS={'E2ECAEventNet':(EVENT,EVENT_PATH),'PersonEdgeGAT':(PERSON,PERSON_PATH),
        'ScrapbookAestheticLayoutNet':(CRITIC,PLOG_PATH)}
V4=V4Service()
MODELS["ShiYeV4AestheticCritic"]=(V4.critic,CHECKPOINTS/"plog_v4_critic.pt")
ROOMS=CoopRooms()
LATENCIES={}
YUNET=None


class NotReady(RuntimeError):
    pass


def ensure(*names):
    missing=[name for name in names if MODELS[name][0] is None]
    if missing:
        raise NotReady('未加载权重：'+'、'.join(missing))


def image_from(source):
    if not isinstance(source,str):
        raise ValueError('照片缺少图片地址')
    if source.startswith('data:image/'):
        header,separator,payload=source.partition(',')
        if not separator or not header.endswith(';base64'):
            raise ValueError('图片数据格式无效')
        file=io.BytesIO(base64.b64decode(payload,validate=True))
    elif source.startswith('/'):
        file=(PUBLIC/unquote(source.lstrip('/'))).resolve()
        if not file.is_relative_to(PUBLIC.resolve()) or not file.is_file():
            raise ValueError('找不到本地照片')
    else:
        raise ValueError('请上传本地图片')
    with Image.open(file) as image:
        if image.width*image.height>45_000_000:
            raise ValueError('请使用小于 4500 万像素的照片')
        result=ImageOps.exif_transpose(image).convert('RGB')
        result.thumbnail((1500,1500))
    return result


def album_entries(data,minimum,maximum):
    entries=data.get('photos')
    if not isinstance(entries,list) or not minimum<=len(entries)<=maximum:
        raise ValueError(f'请选择 {minimum} 至 {maximum} 张照片')
    ids=set()
    result=[]
    for item in entries:
        if not isinstance(item,dict):
            raise ValueError('照片资料格式无效')
        ident=item.get('id')
        if not isinstance(ident,str) or not ident or len(ident)>250 or ident in ids:
            raise ValueError('每张照片需要不同的有效 ID')
        ids.add(ident)
        metadata={key:str(item.get(key) or '')[:250] for key in ('id','uploaderId','memberName','caption')}
        metadata['preferred']=item.get('preferred') is True
        captured=item.get('capturedAt')
        if isinstance(captured,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})?',captured):
            metadata['capturedAt']=captured
        color=item.get('memberColor')
        metadata['memberColor']=color if isinstance(color,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',color) else ''
        try:
            result.append((image_from(item.get('imageBase64') or item.get('url')),metadata))
        except (OSError,ValueError,Image.DecompressionBombError) as error:
            raise ValueError(f'照片 {ident} 无法读取：{error}') from error
    return result


def mark(name,start,count,scope):
    value=round((time.perf_counter()-start)*1000,3)
    LATENCIES[name]={'inferenceMs':value,'inputCount':count,'scope':scope}
    return value


def health():
    result={name:{'loaded':model is not None,'checkpoint':path.name,
                  'parameterCount':sum(p.numel() for p in model.parameters()) if model is not None else 0,
                  'weightBytes':path.stat().st_size if model is not None else 0}
            for name,(model,path) in MODELS.items()}
    result['YuNet']=YUNET or {'loaded':False,'checkpoint':FACE_MODEL.name,'parameterCount':0,'weightBytes':0}
    for name,values in result.items():
        values['latestInference']=LATENCIES.get(name)
    from backend.models.plog_foreground import foreground_model_info
    optional={'U2NetP':foreground_model_info()}
    size=sum(v['weightBytes'] for v in result.values())
    return {'status':'ok' if all(v['loaded'] for v in result.values()) else 'degraded',
            'device':'cpu','models':result,'optionalModels':optional,'paramCount':sum(v['parameterCount'] for v in result.values()),
            'weightBytes':size,'weightMB':size/1_000_000,
            'modelLoaded':EVENT is not None,'plogCriticLoaded':CRITIC is not None}


def legacy_generate_plog(data):
    ensure('E2ECAEventNet','ScrapbookAestheticLayoutNet')
    started=time.perf_counter()
    photos=[analyze_photo(image,meta) for image,meta in album_entries(data,3,9)]
    raw=data.get('perspective')
    perspective=None
    if isinstance(raw,dict) and isinstance(raw.get('name'),str):
        perspective={k:str(raw.get(k) or '')[:64] for k in ('name','member','tone','portraitPhoto')}
    overrides=data.get('copyOverrides',{})
    if isinstance(overrides,dict):
        perspective={**(perspective or {}),'copyOverrides':{str(k)[:100]:v[:500] for k,v in overrides.items() if isinstance(v,str)}}
    cutout_overrides=data.get('cutoutOverrides',{})
    if isinstance(cutout_overrides,dict):perspective={**(perspective or {}),'cutoutOverrides':{str(k):v for k,v in cutout_overrides.items() if isinstance(v,bool)}}
    perspective={**(perspective or {}),'userIntent':str(data.get('userIntent') or '')[:120],'density':data.get('density') if data.get('density') in ('airy','balanced','rich') else 'balanced'}
    roles=story_roles(photos,EVENT)
    ranked,renders=generate(photos,roles,str(data.get('title') or '')[:80],str(data.get('subtitle') or '')[:150],
                            CRITIC,perspective=perspective)
    for layout in ranked:
        layout['protectedBoxes']=[box for frame in layout['photos'] for box in guard_boxes(frame,photos[frame['index']])]
    return {'candidates':select_best(ranked),'styleCandidates':ranked,'criticLoaded':True,
            'photos':[photo.metadata() for photo in photos],
            'generatedCandidateCount':len(renders),'qualifiedCandidateCount':len(ranked),
            'inferenceMs':mark('ScrapbookAestheticLayoutNet',started,len(photos),'照片解析、排版与 Critic 前向')}


def generate_plog(data):
    started=time.perf_counter()
    result=V4.generate(album_entries(data,2,20),data)
    mark('ShiYeV4AestheticCritic',started,len(result['candidates']),'V4路由、常驻Chromium和真实Critic前向')
    return result


def reconstruct_album(data):
    ensure('E2ECAEventNet','PersonEdgeGAT')
    started=time.perf_counter()
    photos=[analyze_photo(image,meta) for image,meta in album_entries(data,3,20)]
    result=reconstruct(photos,data['photos'],EVENT,PERSON)
    return result|{'photos':[p.metadata() for p in photos],
                   'inferenceMs':round((time.perf_counter()-started)*1000,3)}


def person_inference(data):
    ensure('PersonEdgeGAT')
    started=time.perf_counter()
    photos=album_entries(data,1,20)
    result=infer_people(PERSON,photos)
    ran=bool(result['detections'])
    elapsed=(mark('PersonEdgeGAT',started,len(photos),'检测、区域特征与图注意力') if ran
             else round((time.perf_counter()-started)*1000,3))
    return result|{'model':'PersonEdgeGAT','modelForwardRan':ran,'inferenceMs':elapsed}


def relationship_inference(data):
    ensure('E2ECAEventNet')
    pairs=data.get('pairs')
    if not isinstance(pairs,list) or len(pairs)>40:
        raise ValueError('需要照片对数组')
    started=time.perf_counter()
    result=[]
    for pair in pairs:
        if not isinstance(pair,dict) or not all(isinstance(pair.get(k),dict) for k in ('photoA','photoB')):
            raise ValueError('照片对资料格式无效')
        entries=[pair['photoA']|{'id':'a'},pair['photoB']|{'id':'b'}]
        photos=[analyze_photo(im,meta) for im,meta in album_entries({'photos':entries},2,2)]
        _,affinity,probabilities=album_pair_rows(photos,EVENT)[0]
        kind=int(np.argmax(probabilities))
        result.append({'evidenceId':pair.get('evidenceId'),'affinityScore':affinity,
                       'predictedRelation':RELATIONS[kind],'relationConfidence':probabilities[kind]})
    ms=mark('E2ECAEventNet',started,len(pairs),'照片预处理及跨视角前向') if pairs else 0
    return {'modelLoaded':True,'pixelBased':True,'results':result,'inferenceMs':ms}


def sticker_inference(data):
    def to_box(raw):
        return Box(*(float(raw[key]) for key in 'xywh'))
    try:
        s=to_box(data['sticker'])
        faces=[to_box(f) for f in data.get('faceBoxes',[])]
    except (KeyError,ValueError,TypeError) as error:
        raise ValueError('贴纸和保护区坐标无效') from error
    algorithm=SaliencyLayoutOptimizer()
    target,trajectory=algorithm.optimize_position(s,faces,[])
    return {'intruded':any(compute_iou(s,f)>0 for f in faces),
            'initIoU':sum(compute_iou(s,f) for f in faces),
            'finalIoU':sum(compute_iou(target,f) for f in faces),
            'safePoint':{'x':target.x,'y':target.y},'steps':len(trajectory)}


def analyze_single(data):
    ensure('E2ECAEventNet')
    start=time.perf_counter()
    image,meta=album_entries({'photos':[data|{'id':'input'}]},1,1)[0]
    return {'meta':analyze_photo(image,meta).metadata(),'inferenceMs':(time.perf_counter()-start)*1000}


POST_ROUTES={'/api/plog_v4':generate_plog,'/api/reconstruct_album':reconstruct_album,'/api/generate_plog_candidates':generate_plog,
             '/api/propagate_persons':person_inference,'/api/infer_relations':relationship_inference,
             '/api/optimize_sticker':sticker_inference,'/api/analyze_photo':analyze_single}


def profile_startup():
    global YUNET
    sample_names=('craft_tools','painting_detail','finished_charm')
    entries=[{'id':name,'url':f'/photos/{name}.jpg'} for name in sample_names]
    images=album_entries({'photos':entries},3,3)
    if FACE_MODEL.is_file():
        try:
            import cv2
        except ImportError:
            cv2=None
        if cv2 is not None:
            started=time.perf_counter()
            detect_faces(images[0][0])
            mark('YuNet',started,1,'本地人脸检测预热')
            net=cv2.dnn.readNetFromONNX(str(FACE_MODEL))
            count=sum(blob.size for name in net.getLayerNames() for blob in net.getLayer(name).blobs)
            YUNET={'loaded':True,'checkpoint':FACE_MODEL.name,'parameterCount':count,
                   'weightBytes':FACE_MODEL.stat().st_size}
    if EVENT is not None:
        relationship_inference({'pairs':[{'photoA':entries[0],'photoB':entries[1]}]})
    if PERSON is not None:
        report=build_report()['person']
        paths=report.get('latencySamplePhotos',[])[:3]
        scope='真实照片预热：检测和图传播'
        if not paths or not all((ROOT_DIR/path).is_file() for path in paths):
            paths=['public/photos/friends_group.jpg', 'public/photos/market_wide_alt.jpg', 'public/photos/market_stall.jpg']
            scope='示例照片预热：检测和图传播'
        people=[]
        for path in paths:
            with Image.open(ROOT_DIR/path) as image:
                people.append((ImageOps.exif_transpose(image).convert('RGB'),{'id':path}))
        start=time.perf_counter()
        if people and infer_people(PERSON,people)['detections']:
            mark('PersonEdgeGAT',start,len(people),scope)
    if EVENT is not None and CRITIC is not None:
        pass  # V4 browser starts lazily; recognition startup profiling stays independent.


def network_info():
    host=os.environ.get('SHIYE_HOST','127.0.0.1');port=int(os.environ.get('SHIYE_PORT',8000));addresses=[]
    try:
        addresses=[row[4][0] for row in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET)]
    except OSError:pass
    if sys.platform=='darwin':
        for interface in ['en0','en1']:
            try:
                value=subprocess.check_output(['/usr/sbin/ipconfig','getifaddr',interface],stderr=subprocess.DEVNULL,timeout=1,text=True).strip()
                socket.inet_aton(value);addresses.append(value)
            except (OSError,subprocess.SubprocessError):pass
    addresses=list(dict.fromkeys(ip for ip in addresses if not ip.startswith('127.')))
    selected=addresses[0] if host=='0.0.0.0' and addresses else '127.0.0.1'
    scheme='https' if os.environ.get('SHIYE_TLS_CERT') and os.environ.get('SHIYE_TLS_KEY') else 'http'
    return {'host':host,'port':port,'addresses':addresses,'lanEnabled':host!='127.0.0.1','origin':f'{scheme}://{selected}:{port}'}


def generate_room(entries,data):
    photos=[analyze_photo(image,meta) for image,meta in entries]
    reconstruction=reconstruct(photos,[meta for _,meta in entries],EVENT,PERSON)
    album=V4.generate(entries,data)
    return {'pages':album.get('pages',[album['selected']]),'reconstruction':reconstruction,'sourcePhotoCount':len(entries)}



class Handler(BaseHTTPRequestHandler):
    def reply(self,status,payload):
        body=json.dumps(payload,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/api/network_info':
            self.reply(200,network_info());return
        match=re.fullmatch(r'/api/rooms/([A-Z0-9]{6})(?:/media/([^/]+))?',path)
        if match:
            try:
                if match.group(2):
                    content=ROOMS.media(match.group(1),match.group(2));self.send_response(200)
                    self.send_header('Content-Type','image/png' if match.group(2).endswith('.png') else 'image/jpeg')
                    self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
                else:self.reply(200,ROOMS.get(match.group(1)))
            except ValueError as error:self.reply(404,{'error':str(error)})
            return
        if path=='/api/health':
            self.reply(200,health())
            return
        if path=='/api/model_reports':
            try:
                self.reply(200,build_report())
            except OSError:
                self.reply(503,{'error':'本地训练报告不可读'})
            return
        if path.startswith('/api/plog_v4_assets/'):
            relative=unquote(path.removeprefix('/api/plog_v4_assets/'))
            file=(V4_DIRECTORY/'jobs'/relative).resolve()
            if file.is_relative_to((V4_DIRECTORY/'jobs').resolve()) and file.is_file() and file.suffix=='.png':
                content=file.read_bytes();self.send_response(200);self.send_header('Content-Type','image/png');self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
            else:self.reply(404,{'error':'生成图片不存在'})
            return
        if path.startswith('/api/'):
            self.reply(404,{'error':'接口不存在'})
            return
        relative=unquote(path.lstrip('/')) or 'index.html'
        for directory in (DIST,PUBLIC):
            file=(directory/relative).resolve()
            if file.is_relative_to(directory.resolve()) and file.is_file():
                content=file.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type',mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
                self.send_header('Content-Length',str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return
        self.reply(404,{'error':'文件不存在'})

    def do_POST(self):
        path=urlsplit(self.path).path
        if path=='/api/track_object_states':
            self.reply(410,{'error':'物件阶段模型已下线'})
            return
        callback=POST_ROUTES.get(path)
        if path=='/api/rooms':callback=lambda data:ROOMS.create(data.get('title'),network_info()['origin'])
        match=re.fullmatch(r'/api/rooms/([A-Z0-9]{6})/(photos|generate)',path)
        if match:
            code,action=match.groups()
            callback=(lambda data:ROOMS.upload(code,data.get('memberName'),data.get('photos'))) if action=='photos' else (lambda data:ROOMS.generate(code,generate_room,data))
        if callback is None:
            self.reply(404,{'error':'接口不存在'})
            return
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=120*1024*1024:
                self.reply(413,{'error':'照片总大小超出限制，或请求体为空'})
                return
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict):
                raise ValueError('请求须为 JSON 对象')
            self.reply(200,callback(data))
        except ValueError as error:
            self.reply(400,{'error':str(error)})
        except NotReady as error:
            self.reply(503,{'error':str(error)})
        except RuntimeError as error:
            self.log_error('Inference failed: %s',error)
            self.reply(500,{'error':'本地推理暂时无法完成'})


def main():
    port=int(os.environ.get('SHIYE_PORT',8000))
    host=os.environ.get('SHIYE_HOST','127.0.0.1')
    server=ThreadingHTTPServer((host,port),Handler)
    cert,key=os.environ.get('SHIYE_TLS_CERT'),os.environ.get('SHIYE_TLS_KEY')
    if bool(cert)!=bool(key):raise ValueError('HTTPS 需要同时配置证书与私钥')
    if cert and key:
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert,key);server.socket=context.wrap_socket(server.socket,server_side=True)
    try:
        profile_startup()
    except (OSError, ValueError, RuntimeError) as error:
        print(f'Startup profile: {error}',file=sys.stderr)
    scheme='https' if cert and key else 'http'
    print(f'ShiYe local inference at {scheme}://127.0.0.1:{port}',flush=True)
    ROOMS.start_cleanup()
    try:server.serve_forever()
    finally:
        ROOMS.close();server.server_close()


if __name__=='__main__':
    main()
