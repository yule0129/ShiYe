"""M1 unit and integration checks; mock affinities test linkage only, not model quality."""
from pathlib import Path
import sys,json
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from PIL import Image
from backend.models.photo_analyzer import analyze_photo
from backend.models import album_reconstruction as album
photos=[analyze_photo(Image.open(ROOT/'public/photos'/name).convert('RGB'),{'id':str(i),'memberName':str(i)}) for i,name in enumerate(['market_stall.jpg','friends_group.jpg','oct_sunset.jpg'])]
rows=[((0,1),.9,[0,1,0,0]),((1,2),.8,[0,1,0,0]),((0,2),.1,[0,1,0,0])]
with patch.object(album,'album_pair_rows',return_value=rows),patch.object(album,'infer_people',return_value={'detections':[],'matches':[]}) as inference:
 result=album.reconstruct(photos,[{}]*3,None,None)
 assert sorted(sorted(g['photoIds']) for g in result['groups'])==[['0','1'],['2']]
 assert 'precomputed_faces' in inference.call_args.kwargs
record={'averageLinkageBridgeRejected':True,'precomputedFacesReused':True,'unitTestUsesSyntheticAffinitiesOnly':True,'notAModelAccuracyEvaluation':True}
(ROOT/'results/v5_overnight/m1_unit_checks.json').write_text(json.dumps(record,indent=2));print(json.dumps(record))
