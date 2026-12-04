"""Verify configured thumbnail use and rejection of unsupported remote concepts."""
import base64
import io
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from backend.models.plog_v4_brain import ContentAwareV4Router
from backend.models.plog_v4_copy import generate_copy

class Fixture(BaseHTTPRequestHandler):
    choice = 'coffee'
    thumbnails = []
    def do_POST(self):
        assert self.path=='/v1/chat/completions'
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        images=data['messages'][0]['content'][1:]
        for cell in images:
            data_url=cell['image_url']['url']
            with Image.open(io.BytesIO(base64.b64decode(data_url.split(',',1)[1]))) as image:
                assert max(image.size)<=384
                self.thumbnails.append(image.size)
        value={'choices':[{'message':{'content':json.dumps({'sceneId':self.choice})}}]}
        raw=json.dumps(value).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def log_message(self,*args):
        pass

def main():
    folder=Path('dataset/multiview_social_benchmark/events/train/wiki_sup_coffee')
    files=[str(folder/f'wiki_sup_coffee_{n:03}.jpg') for n in (0,4,11)]
    features,photos=ContentAwareV4Router().analyze(files)
    with ThreadingHTTPServer(('127.0.0.1',0),Fixture) as service:
        thread=threading.Thread(target=service.serve_forever,daemon=True)
        thread.start()
        try:
            with patch.dict(os.environ,{'SHIYE_VLM_API_KEY':'fixture',
                   'SHIYE_VLM_BASE_URL':f'http://127.0.0.1:{service.server_port}/v1','SHIYE_VLM_MODEL':'fixture'}):
                accepted=generate_copy({},photos,features)
                assert accepted['vlmStatus']=='remote_visual_grounded'
                Fixture.choice='unsupported_fixture'
                rejected=generate_copy({},photos,features)
                assert rejected['vlmStatus']=='remote_visual_rejected_local_fallback'
                assert rejected['displayTitle']==accepted['displayTitle']
        finally:
            service.shutdown()
            thread.join()
    assert len(Fixture.thumbnails)==6
    result={'mockEndpointOnly':True,'acceptedLocallySupportedConcept':True,
            'rejectedUnsupportedConcept':True,'thumbnailSizes':Fixture.thumbnails}
    Path('results/v6_visual_ai/vlm_fixture.json').write_text(json.dumps(result,indent=2))

if __name__=='__main__':
    main()
