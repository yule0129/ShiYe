"""Project v2 all-element proposals through measured face and readability guards."""
import copy
import numpy as np
import torch
from backend.models.plog_aesthetic_scorer import area,bounds,guard_boxes,intersection,score_layout,visual_input

@torch.inference_mode()
def refine_candidates(layouts,renders,photos,critic,render):
    if critic is None or getattr(critic,'version',0)<5:return [],[]
    device=next(critic.parameters()).device
    winners=[]
    for style in dict.fromkeys(l['style'] for l in layouts):
        choices=[(i,l) for i,l in enumerate(layouts) if l['style']==style and not l['scores']['rejected']]
        if choices:winners.append(max(choices,key=lambda v:v[1]['scores']['objective']))
    if not winners:return [],[]
    px=torch.tensor(np.stack([visual_input(renders[i]) for i,l in winners]),device=device,dtype=torch.float32)/255
    out=critic(px);elements=out['elements'].cpu().numpy();types=out['elementTypes'].softmax(-1).cpu().numpy()
    refined=[];images=[]
    for k,(i,original) in enumerate(winners):
        proposal=copy.deepcopy(original);changes=0;w,h=proposal['width'],proposal['height']
        # Only confident slots propose motion. Local projection keeps story order.
        for j,frame in enumerate(proposal['photos']):
            if j >= min(types.shape[1], elements.shape[1]):break
            if max(types[k,j])<.5 or types[k,j].argmax() not in (1,2):continue
            cx,cy,bw,bh,theta,*_=elements[k,j];x,y,fw,fh=frame['box']
            dx=int(np.clip((cx*w-fw/2-x)*.18,-12,12));dy=int(np.clip((cy*h-fh/2-y)*.18,-12,12))
            from backend.models.plog_hard_negatives import move_frame
            move_frame(frame,dx=dx,dy=dy)
            frame['rotation']=float(np.clip(.85*frame['rotation']+.15*(theta-.5)*12,-6,6));changes+=bool(dx or dy)
        for j,text in enumerate(proposal['texts'],len(proposal['photos'])):
            # The sealed decoder has a finite slot budget. Extra handwritten
            # annotations retain the geometry engine's measured safe placement.
            if j >= min(types.shape[1], elements.shape[1]):break
            if max(types[k,j])<.5 or types[k,j].argmax()!=3:continue
            cx,cy,*_=elements[k,j];x,y,bw,bh=text['box'];dx=int(np.clip((cx*w-bw/2-x)*.12,-8,8));dy=int(np.clip((cy*h-bh/2-y)*.12,-8,8))
            text['box']=(x+dx,y+dy,bw,bh);changes+=bool(dx or dy)
        # Re-routing after any displacement is required: retain old links only if
        # no nodes moved, otherwise the geometric engine remains authoritative.
        if not changes:continue
        all_frames=[bounds(f) for f in proposal['photos']]
        if any(area(intersection(t['box'],box)) for t in proposal['texts'] for box in all_frames):continue
        from backend.models.plog_aesthetic_scorer import rotated_box
        labels=[(i,rotated_box((f['labelBox'][0]-5,f['labelBox'][1],f['labelBox'][2]+5,f['labelBox'][3]),f))
                for i,f in enumerate(proposal['photos']) if f.get('label') and f.get('labelBox')]
        if any(area(intersection(a,b))>0 for k,(_,a) in enumerate(labels) for _,b in labels[k+1:]):continue
        if any(area(intersection(bb,box))>0 for i,bb in labels for box in all_frames[i+1:]):continue
        text_decor=[t['box'] for t in proposal['texts']]+[s['box'] for s in proposal['stickers']]+[d['box'] for d in proposal.get('doodleGroups',[])]
        if any(area(intersection(bb,box))>0 for _,bb in labels for box in text_decor):continue
        from backend.models.plog_page_geometry import routed_link
        obstacles=all_frames+[t['box'] for t in proposal['texts']]
        routed_links=[]
        for link in proposal['links']:
            a=next(f for f in proposal['photos'] if f['id']==link['fromId']);b=next(f for f in proposal['photos'] if f['id']==link['toId'])
            routed=routed_link(a,b,obstacles,w,h)
            if routed:
                link['path'],link['points'],link['box']=routed
                routed_links.append(link)
        proposal['links']=routed_links
        scores=score_layout(proposal,photos)
        if scores['rejected'] or scores['maxProtectedRegionOcclusion']>0 or scores['objective']<original['scores']['objective']:continue
        proposal['id']+='-v2';proposal['scores']=scores
        proposal['learnedRefinement']={'accepted':True,'movedElements':changes,'slots':elements[k].tolist(),'source':'trained v2 transformer; projected through white-box guards'}
        from backend.models.plog_materials import decorate
        decorate(proposal) # shadows must follow the newly projected geometry
        refined.append(proposal);images.append(render(proposal,photos))
    return refined,images
