"""Run the HQ-gated 5,000+ render, critic training and unseen-image pipeline."""
from pathlib import Path
import argparse,json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--epochs',type=int,default=60)
    a=p.parse_args()
    reference=ROOT/'dataset/plog_exemplars_hq/manifest.json'
    rows=json.loads(reference.read_text()).get('images',[]) if reference.is_file() else []
    output=ROOT/'results/plog_hq_training';output.mkdir(exist_ok=True)
    status={'referenceCount':len(rows),'minimumReferences':200,'status':'blocked_missing_verified_hq_references',
            'renderedCandidateCount':0,'trained':False,
            'reason':'Huaban returned 405 abnormal access in the browser. Local HQ inbox has no verified references.'}
    if len(rows)<200:
        (output/'pipeline_status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2))
        print(json.dumps(status,ensure_ascii=False,indent=2));return
    corpus=output/'corpus';checkpoint=output/'plog_style_layout_net.pt';report=output/'training_report.json'
    def run(script,*args):subprocess.run([sys.executable,str(ROOT/'backend'/script),*map(str,args)],cwd=ROOT,check=True)
    run('generate_plog_batch.py','--train-groups',270,'--groups-per-test-event',4,'--output',corpus,'--exemplars',reference.parent)
    metadata=json.loads((corpus/'manifest.json').read_text())
    if metadata['candidateCount']<5000:raise RuntimeError('Render corpus is smaller than the required 5,000 images.')
    run('train_plog_style_layout_net.py','--dataset',corpus,'--epochs',a.epochs,'--checkpoint',checkpoint,'--report',report)
    run('eval_unseen_plogs.py','--checkpoint',checkpoint,'--dataset',corpus)
    status.update(status='completed',renderedCandidateCount=metadata['candidateCount'],trained=True,reason=None,
                  checkpoint=str(checkpoint),report=str(report))
    (output/'pipeline_status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
