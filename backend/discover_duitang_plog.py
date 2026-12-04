"""Read public, login-free Plog search listings and retain original source links."""
import json,time,html
from pathlib import Path
from html.parser import HTMLParser
from urllib.request import Request,urlopen
from urllib.parse import urlencode
ROOT=Path(__file__).resolve().parents[1];HQ=ROOT/'dataset/plog_exemplars_hq'
class Parser(HTMLParser):
 def __init__(self):super().__init__();self.rows=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='img' and a.get('data-rootid') and '/uploads/blog/' in a.get('src',''):
   self.rows.append({'templateId':'duitang_'+a['data-rootid'],'imageUrl':a['src'].split('?')[0],
                    'sourceUrl':'https://www.duitang.com/blog/?id='+a['data-rootid'],
                    'title':a.get('alt',''),'sourceKind':'public_plog_post','usage':'visual_review_only','trainingApproved':False})
rows={};errors=[]
for start in range(0,720,24):
 url='https://www.duitang.com/search/?'+urlencode({'kw':'plog','type':'feed','start':start,'after_id':start,'limit':24})
 try:
  with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=18) as response:data=response.read().decode()
  p=Parser();p.feed(data)
  if not p.rows:errors.append({'url':url,'reason':'no_public_image_records'});break
  for r in p.rows:rows.setdefault(r['templateId'],{**r,'listingUrl':url})
  print(start,len(p.rows),'unique',len(rows),flush=True)
 except Exception as e:errors.append({'url':url,'error':str(e)});print('stopped',e,flush=True);break
 time.sleep(.25)
(HQ/'additional_public_sources.json').write_text(json.dumps({'images':list(rows.values()),'errors':errors},ensure_ascii=False,indent=2))
print('unique',len(rows),flush=True)
