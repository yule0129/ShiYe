"""Reconstruct album groups and reversible photo folds from model evidence."""
from __future__ import annotations

from PIL import Image
import numpy as np

from backend.models.album_inference import infer_people
from backend.models.photo_analyzer import album_pair_rows


def visual_signature(image):
    gray=np.asarray(image.convert('L').resize((9,8),Image.Resampling.BILINEAR))
    return gray[:,1:]>gray[:,:-1], image.resize((24,24),Image.Resampling.BILINEAR)


def reconstruct(photos, entries, event_model, person_model):
    kinds=('duplicate','closeup','bts','reverse')
    people=infer_people(person_model,[(p.image,{'id':p.id}) for p in photos],
                        precomputed_faces=[(p.faces if p.face_source=='detector' else [],p.face_source) for p in photos])
    rows=album_pair_rows(photos,event_model)
    affinities={tuple(sorted((a,b))):score for (a,b),score,_ in rows}
    groups=[{i} for i in range(len(photos))]
    sigs=[visual_signature(p.image) for p in photos]
    folded={}
    links=[]
    for (a,b),affinity,probs in sorted(rows,key=lambda row:row[1],reverse=True):
        kind=int(np.argmax(probs))
        ha,ia=sigs[a];hb,ib=sigs[b]
        difference=float(np.abs(np.asarray(ia,dtype=np.float32)-np.asarray(ib,dtype=np.float32)).mean())
        same_shape=abs(photos[a].ratio/photos[b].ratio-1)<.08
        duplicate=same_shape and (difference==0 or (kind==0 and affinity>=.58 and
                             np.count_nonzero(ha!=hb)<=4 and difference<12))
        cross=[affinities.get(tuple(sorted((i,j))),0.) for i in groups[a] for j in groups[b] if i!=j]
        average=sum(cross)/len(cross) if cross else 1.
        if (affinity>=.55 or duplicate) and average>=.48:
            combined=groups[a]|groups[b]
            for i in combined:
                groups[i]=combined
        if duplicate and len(photos)-len(folded)>3 and a not in folded and b not in folded:
            order=sorted((a,b),key=lambda i:(bool(entries[i].get('keep')),photos[i].sharpness),reverse=True)
            keep,drop=order
            if not entries[drop].get('keep'):
                folded[drop]=keep
                # Redirect earlier folds if their former anchor is folded into a sharper copy.
                folded={key:keep if old==drop else old for key,old in folded.items()}
        if kind and affinity>=.50 and photos[a].member!=photos[b].member:
            links.append({'from':photos[a].id,'to':photos[b].id,'kind':kinds[kind],
                          'affinity':affinity,'confidence':float(probs[kind])})

    distinct=sorted({tuple(sorted(group)) for group in groups},key=lambda part:part[0])
    return {
        'groups':[{'id':f'event-{i+1}','photoIds':[photos[j].id for j in group]}
                  for i,group in enumerate(distinct)],
        'folds':[{'photoId':photos[drop].id,'keeperId':photos[keep].id} for drop,keep in folded.items()],
        'links':sorted(links,key=lambda x:x['affinity']*x['confidence'],reverse=True),
        'people':people,
    }
