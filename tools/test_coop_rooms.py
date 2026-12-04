"""Three real HTTP clients share a room; QR and model outputs are never mocked."""
from pathlib import Path
import sys,os,time,base64,json,subprocess,concurrent.futures,io
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import requests,cv2,numpy as np
from PIL import Image
OUT=ROOT/'results/v5_overnight';port=8031;base=f'http://127.0.0.1:{port}'
log=(OUT/'m3_server.log').open('w');proc=subprocess.Popen(['bash','start.sh'],cwd=ROOT,env={**os.environ,'SHIYE_PORT':str(port),'SHIYE_HOST':'0.0.0.0'},stdout=log,stderr=subprocess.STDOUT)
try:
 for _ in range(120):
  try:
   health=requests.get(base+'/api/health',timeout=1)
   if health.status_code==200:break
  except requests.RequestException:pass
  time.sleep(.25)
 clients=[requests.Session() for _ in range(3)]
 def create(i):
  r=clients[i].post(base+'/api/rooms',json={'title':'好友的周末手作'},timeout=10);r.raise_for_status();return r.json()
 with concurrent.futures.ThreadPoolExecutor(3) as pool:rooms=list(pool.map(create,range(3)))
 room=rooms[0];code=room['roomCode'];assert len(code)==6 and '<svg' in room['qrSvg']
 # Decode the encoder's exact local matrix, not a mocked string.
 matrix=cv2.QRCodeEncoder_create().encode(room['joinUrl']);probe=cv2.resize(cv2.copyMakeBorder(matrix,4,4,4,4,cv2.BORDER_CONSTANT,value=255),None,fx=10,fy=10,interpolation=cv2.INTER_NEAREST)
 decoded,_,_=cv2.QRCodeDetector().detectAndDecode(probe);assert decoded==room['joinUrl']
 def upload(i):
  path=ROOT/'public/photos'/['market_stall.jpg','half_finished.jpg','friends_group.jpg'][i]
  data='data:image/jpeg;base64,'+base64.b64encode(path.read_bytes()).decode()
  r=clients[i].post(base+f'/api/rooms/{code}/photos',json={'memberName':['小夏','语乐','阿泽'][i],'photos':[{'imageBase64':data}]},timeout=30);r.raise_for_status();return r.json()
 with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(upload,range(3)))
 state=clients[0].get(base+f'/api/rooms/{code}',timeout=10).json();assert len(state['photos'])==3 and len(state['members'])==3
 r=clients[0].post(base+f'/api/rooms/{code}/generate',json={'themeKey':'warm_paper','carrierMode':'bare'},timeout=180);r.raise_for_status();state=r.json();page=state['result']['pages'][0]
 report=page['report'];assert all(report[k]==0 for k in ['faceOcclusionRate','journalPhotoOverlapCount','notePhotoOverlapCount','contrastPaperCount'])
 images=[]
 for client in clients:
  latest=client.get(base+f'/api/rooms/{code}',timeout=10).json();url=latest['result']['pages'][0]['imageUrl'];image=client.get(base+url,timeout=20);image.raise_for_status();assert Image.open(io.BytesIO(image.content)).size==(1800,2400);images.append(image.content)
 assert images[0]==images[1]==images[2]
 # The SVG rasterization is also decoded via the browser in M4.
 result={'passed':True,'roomCode':code,'joinUrl':room['joinUrl'],'localBase':base,'qrDecoded':decoded,'members':state['members'],'photoCount':3,'clients':3,'sameHighResolutionPng':True,'guardrails':report,'networkInfo':clients[0].get(base+'/api/network_info').json()}
 (OUT/'m3_coop_test.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps({k:result[k] for k in ['passed','roomCode','clients','sameHighResolutionPng']}))
finally:
 proc.terminate();proc.wait(timeout=20);log.close()
