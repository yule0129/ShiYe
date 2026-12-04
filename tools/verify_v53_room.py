"""Two actual local clients upload nine real photos and share balanced pages."""
import base64,json,time,requests
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];base='http://127.0.0.1:8032';a=requests.Session();b=requests.Session();started=time.perf_counter()
def post(client,path,data):
 response=client.post(base+path,json=data,timeout=120);response.raise_for_status();return response.json()
room=post(a,'/api/rooms',{'title':'九张照片的同行记录'});code=room['roomCode'];assert '<svg' in room['qrSvg']
names=['market_stall','craft_tools','painting_detail','half_finished','finished_charm','friends_group','rain_walk','rain_cafe','campus_library']
for client,member,batch in [(a,'小夏',names[:6]),(b,'语乐',names[6:])]:
 photos=[{'imageBase64':'data:image/jpeg;base64,'+base64.b64encode((ROOT/f'public/photos/{name}.jpg').read_bytes()).decode()} for name in batch];room=post(client,f'/api/rooms/{code}/photos',{'memberName':member,'photos':photos})
assert len(room['photos'])==9 and len(room['members'])==2
room=post(a,f'/api/rooms/{code}/generate',{'userIntent':'和室友的一天','carrierMode':'auto'});pages=room['result']['pages'];assert [p['sourcePhotoCount'] for p in pages]==[5,4];assert [p['pageLabel'] for p in pages]==['01 / 02','02 / 02']
for p in pages:
 for key in ('journalPhotoOverlapCount','notePhotoOverlapCount','contrastPaperCount','faceOcclusionRate','croppedFaceCount'):assert p['report'][key]==0
 assert p['report']['minLowerDecileContrast']>=7 and p['report']['minPhotoEdgePx']>=150
seen=b.get(base+f'/api/rooms/{code}',timeout=15).json();assert len(seen['result']['pages'])==2
out={'twoClients':True,'memberCount':len(room['members']),'sourcePhotoCount':9,'pageSizes':[5,4],'pageLabels':[p['pageLabel'] for p in pages],'sharedResultSeenBySecondClient':True,'elapsedMs':(time.perf_counter()-started)*1000,'pages':pages};(ROOT/'results/v5_overnight/v53/room_acceptance.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print('Room clients, 9 sources, 5+4 pages, geometry and contrast: passed.')
