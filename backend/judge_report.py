"""Read active models' canonical measurements and synchronize the app snapshot."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FILES={'event':'e2e_training_report.json','person':'album_models_training_report.json','plog':'plog_training_report.json'}


def build_report():
    if not all((ROOT/'results'/name).is_file() for name in FILES.values()):
        snapshot = ROOT/'src/data/scorer_report.json'
        return json.loads(snapshot.read_text(encoding='utf-8'))
    result={key:json.loads((ROOT/'results'/name).read_text()) for key,name in FILES.items()}
    result['person']=result['person']['person_edge_gat']
    return result


if __name__=='__main__':
    out=ROOT/'src/data/scorer_report.json'
    out.write_text(json.dumps(build_report(),ensure_ascii=False,indent=2)+'\n')
