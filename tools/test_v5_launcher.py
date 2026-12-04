"""Validate isolated HTTP/HTTPS startup and SIGINT cleanup using existing local tools."""
from pathlib import Path
import os,sys,json,subprocess,time,signal,tempfile,shutil
import requests
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/v5_overnight'


def run(port,extra=None,ca=None):
    log=(OUT/f'm5_start_{port}.log').open('w');proc=subprocess.Popen(['bash','start.sh'],cwd=ROOT,env={**os.environ,'SHIYE_PORT':str(port),**(extra or {})},stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    base=('https' if ca else 'http')+f'://127.0.0.1:{port}';owned=[]
    try:
        for _ in range(120):
            try:
                r=requests.get(base+'/api/health',verify=ca or True,timeout=1)
                if r.status_code==200:break
            except requests.RequestException:pass
            if proc.poll() is not None:raise RuntimeError('Launcher exited before health')
            time.sleep(.25)
        r.raise_for_status();health=r.json();assert health['status']=='ok' and len(health['models'])==5 and 'U2NetP' in health['optionalModels']
        body=json.loads((ROOT/'results/plog_v4/stage1_v44/browser_acceptance.json').read_text())['frontend']['requests'][0];body.update(themeKey='warm_paper',carrierMode='bare')
        response=requests.post(base+'/api/plog_v4',json=body,verify=ca or True,timeout=120);response.raise_for_status();report=response.json()['selected']['report'];assert report['journalPhotoOverlapCount']==0 and report['faceOcclusionRate']==0
        net=requests.get(base+'/api/network_info',verify=ca or True,timeout=10).json();assert net['origin'].startswith('https:' if ca else 'http:')
        tree=[tuple(map(int,line.split())) for line in subprocess.check_output(['ps','-axo','pid=,ppid='],text=True).splitlines()];parents={proc.pid}
        while True:
            new={pid for pid,ppid in tree if ppid in parents}-parents
            if not new:break
            parents|=new
        owned=sorted(parents-{proc.pid})
    finally:
        proc.send_signal(signal.SIGINT);code=proc.wait(timeout=20);log.close()
    time.sleep(.5);remaining=[]
    for pid in owned:
        try:os.kill(pid,0);remaining.append(pid)
        except ProcessLookupError:pass
    assert not remaining and code==130
    return {'url':base,'status':'ok','requiredModels':5,'optionalModels':list(health['optionalModels']),'ownedChildCount':len(owned),'remainingChildPids':remaining,'sigintExitCode':code,'realPlogGenerated':True,'certificateVerificationEnabled':bool(ca)}


records=[run(8033)]
openssl=shutil.which('openssl')
if not openssl:raise RuntimeError('Existing local OpenSSL unavailable for HTTPS fixture; no install attempted')
with tempfile.TemporaryDirectory(prefix='shiye-tls-test-') as folder:
    folder=Path(folder);key=folder/'key.pem';cert=folder/'cert.pem';config=folder/'openssl.cnf'
    config.write_text('[req]\ndistinguished_name=dn\nx509_extensions=v3\nprompt=no\n[dn]\nCN=localhost\n[v3]\nsubjectAltName=IP:127.0.0.1,DNS:localhost\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,digitalSignature,keyCertSign\nextendedKeyUsage=serverAuth\n')
    subprocess.run([openssl,'req','-new','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes','-keyout',str(key),'-out',str(cert),'-days','1','-config',str(config)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    records.append(run(8034,{'SHIYE_TLS_CERT':str(cert),'SHIYE_TLS_KEY':str(key),'SHIYE_TLS_CA':str(cert)},str(cert)))
(OUT/'m5_launcher_checks.json').write_text(json.dumps({'passed':True,'runs':records,'tlsFixtureOnly':True,'fixturePrivateKeysDeleted':True,'noTrustStoreModified':True},ensure_ascii=False,indent=2));print('Isolated HTTP and verified HTTPS, real generation and clean SIGINT passed.')
