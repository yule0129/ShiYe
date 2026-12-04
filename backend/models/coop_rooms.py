"""Bounded local room storage. Room codes grant access; share on a trusted LAN only."""
from pathlib import Path
import base64,io,json,re,secrets,shutil,threading,time
from PIL import Image,ImageOps
from backend.models.qr_svg import qr_svg

ROOT=Path(__file__).resolve().parents[2]/'results/plog_v4/runtime/rooms'
PATTERN=re.compile(r'^[A-Z0-9]{6}$')


class CoopRooms:
    def __init__(self,directory=ROOT):
        self.root=Path(directory);self.root.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.rooms={};self.generating=set();self._stopping=threading.Event();self._janitor=None
        for path in self.root.glob('*/room.json'):
            try:
                value=json.loads(path.read_text())
                if PATTERN.fullmatch(path.parent.name):self.rooms[path.parent.name]=value
            except (OSError,ValueError):pass
        self.clean()

    def start_cleanup(self):
        if self._janitor is not None and self._janitor.is_alive():return
        self._stopping.clear()
        def sweep():
            while not self._stopping.wait(60):self.clean()
        self._janitor=threading.Thread(target=sweep,name='shiye-room-expiry',daemon=True);self._janitor.start()

    def close(self):
        self._stopping.set()
        if self._janitor is not None:self._janitor.join(timeout=2)

    def clean(self):
        with self.lock:
            ordered=sorted(self.rooms,key=lambda k:self.rooms[k]['updatedAt'],reverse=True)
            for code in ordered:
                room=self.rooms[code]
                if code not in self.generating and (time.time()-room['updatedAt']>86400 or code in ordered[20:]):
                    shutil.rmtree(self.root/code,ignore_errors=True);del self.rooms[code]

    def save(self,room):
        folder=self.root/room['roomCode'];folder.mkdir(exist_ok=True)
        temporary=folder/'room.tmp';temporary.write_text(json.dumps(room,ensure_ascii=False));temporary.replace(folder/'room.json')

    def room(self,code):
        if not PATTERN.fullmatch(code):raise ValueError('房间口令无效')
        self.clean()
        if code not in self.rooms:raise ValueError('房间不存在或已过期')
        return self.rooms[code]

    def create(self,title,origin):
        with self.lock:
            self.clean()
            if len(self.rooms)>=20:
                available=[k for k in self.rooms if k not in self.generating]
                if not available:raise ValueError('房间正在使用，请稍后再试')
                oldest=min(available,key=lambda k:self.rooms[k]['updatedAt']);shutil.rmtree(self.root/oldest);del self.rooms[oldest]
            code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
            while code in self.rooms:code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
            url=origin+'/?room='+code
            room={'roomCode':code,'title':str(title or '今天的同行记')[:80],'joinUrl':url,'qrSvg':qr_svg(url),
                  'members':[],'photos':[],'result':None,'createdAt':time.time(),'updatedAt':time.time(),'revision':0}
            self.rooms[code]=room;self.save(room);return self.snapshot(room)

    @staticmethod
    def snapshot(room):return json.loads(json.dumps(room))

    def get(self,code):
        with self.lock:return self.snapshot(self.room(code))

    def upload(self,code,name,photos):
        name=str(name or '').strip()[:32]
        if not name:raise ValueError('请先填写昵称')
        if not isinstance(photos,list) or not 1<=len(photos)<=6:raise ValueError('每次请选择 1–6 张照片')
        decoded=[]
        for value in photos:
            data=value.get('imageBase64') or value.get('url') if isinstance(value,dict) else value
            if not isinstance(data,str) or not data.startswith('data:image/') or ';base64,' not in data:raise ValueError('请上传本地图片数据')
            if len(data)>20*1024*1024:raise ValueError('单张图片数据过大')
            try:
                raw=base64.b64decode(data.split(',',1)[1],validate=True)
                with Image.open(io.BytesIO(raw)) as source:
                    if source.width*source.height>45_000_000:raise ValueError('图片像素过大')
                    image=ImageOps.exif_transpose(source).convert('RGB');image.thumbnail((1800,1800));decoded.append(image)
            except (OSError,ValueError) as error:raise ValueError('无法读取上传图片') from error
        with self.lock:
            room=self.room(code)
            if len(room['photos'])+len(decoded)>20:raise ValueError('单房间最多 20 张照片')
            if name not in room['members']:room['members'].append(name)
            for image in decoded:
                ident=secrets.token_hex(12);image.save(self.root/code/(ident+'.jpg'),quality=94)
                thumb=image.copy();thumb.thumbnail((320,320));thumb.save(self.root/code/(ident+'_thumb.jpg'),quality=82)
                room['photos'].append({'id':ident,'memberName':name,'url':f'/api/rooms/{code}/media/{ident}.jpg','thumbnailUrl':f'/api/rooms/{code}/media/{ident}_thumb.jpg'})
            room['updatedAt']=time.time();room['revision']+=1;self.save(room);return self.snapshot(room)

    def media(self,code,name):
        with self.lock:
            self.room(code)
            if not re.fullmatch(r'[a-f0-9]{24}(?:_thumb)?\.jpg|result_[a-f0-9]{24}_\d+\.png',name):raise ValueError('媒体路径无效')
            path=self.root/code/name
            if not path.is_file():raise ValueError('媒体不存在')
            return path.read_bytes()

    def generate(self,code,callback,data):
        with self.lock:
            room=self.room(code)
            if len(room['photos'])<3:raise ValueError('至少三张照片才能合编多人手账')
            if code in self.generating:raise ValueError('房间正在生成，请稍后查看')
            self.generating.add(code);snapshot=self.snapshot(room)
        try:
            entries=[]
            for row in snapshot['photos']:
                with Image.open(self.root/code/(row['id']+'.jpg')) as image:
                    entries.append((image.convert('RGB'),{'id':row['id'],'memberName':row['memberName'],'uploaderId':row['memberName']}))
            result=callback(entries,{**data,'title':snapshot['title']})
            with self.lock:
                room=self.room(code);token=secrets.token_hex(12)
                for i,page in enumerate(result['pages']):
                    name=f'result_{token}_{i}.png';shutil.copyfile(page['report']['output'],self.root/code/name)
                    page['imageUrl']=f'/api/rooms/{code}/media/{name}'
                room['result']=result;room['updatedAt']=time.time();room['generatedFromRevision']=snapshot['revision'];self.save(room)
                return self.snapshot(room)
        finally:
            with self.lock:self.generating.discard(code)
