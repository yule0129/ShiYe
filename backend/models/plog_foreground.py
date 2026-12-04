"""CPU U2NetP foreground inference; no generated pixels or weight modification."""
from pathlib import Path
from threading import local
import numpy as np
import cv2
import time
LOADED=False
LATEST=None
PARAMETERS=None
from PIL import Image,ImageFilter

_sessions=local()
ROOT=Path(__file__).resolve().parents[2]
MODEL=ROOT/'dataset/pretrained/u2netp.onnx'
if not MODEL.is_file():
    MODEL=ROOT/'public/models/depth_u2netp.onnx'

def clean_alpha(probability):
    """Hysteresis matte: confident seeds, connected subjects, no grey islands."""
    p=np.clip(np.asarray(probability,dtype=np.float32),0,1)
    transition=np.clip((p-.25)/(.72-.25),0,1)
    transition=transition*transition*(3-2*transition)
    support=(p>=.25).astype('uint8')
    count,labels,stats,_=cv2.connectedComponentsWithStats(support,8)
    if count<=1:return np.zeros(p.shape,'uint8')
    biggest=1+int(np.argmax(stats[1:,cv2.CC_STAT_AREA]))
    threshold=max(float(stats[biggest,cv2.CC_STAT_AREA])*.05,p.size*.008)
    keep=[i for i in range(1,count) if i==biggest or (stats[i,cv2.CC_STAT_AREA]>=threshold and np.any((labels==i)&(p>=.72)))]
    retained=np.isin(labels,keep).astype('uint8')
    closed=cv2.morphologyEx(retained,cv2.MORPH_CLOSE,np.ones((3,3),'uint8'))
    transition=np.where((closed>0)&(retained==0),1.,transition)*closed
    # A weak bridge may connect background speckles in the low-threshold mask.
    # Prune again at visible opacity, before dilation can turn them into white chips.
    core=cv2.morphologyEx((transition>=.5).astype('uint8'),cv2.MORPH_OPEN,np.ones((3,3),'uint8'))
    n,lab,st,_=cv2.connectedComponentsWithStats(core,8)
    if n<=1:return np.zeros(p.shape,'uint8')
    largest=1+int(np.argmax(st[1:,cv2.CC_STAT_AREA]))
    if st[largest,cv2.CC_STAT_AREA]<p.size*.008:return np.zeros(p.shape,'uint8')
    minimum=max(st[largest,cv2.CC_STAT_AREA]*.05,p.size*.008)
    selected=np.isin(lab,[i for i in range(1,n) if i==largest or st[i,cv2.CC_STAT_AREA]>=minimum]).astype('uint8')
    selected=cv2.morphologyEx(selected,cv2.MORPH_CLOSE,np.ones((3,3),'uint8'))
    transition*=cv2.dilate(selected,np.ones((3,3),'uint8'))
    transition=np.maximum(transition,selected.astype('float32'))
    # Morphological closure fills holes; a one-pixel local feather smooths only
    # the retained contour, never reintroduces discarded background components.
    soft=cv2.GaussianBlur(transition,(3,3),.4)
    soft[(closed==0)&(cv2.dilate(closed,np.ones((3,3),'uint8'))==0)]=0
    soft[soft<.04]=0;soft[soft>.98]=1
    return np.rint(soft*255).astype('uint8')

def foreground_alpha(image):
    if not MODEL.is_file():return None
    global LOADED,LATEST
    started=time.perf_counter()
    import onnxruntime as ort
    if not hasattr(_sessions,'u2net'):
        options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
        _sessions.u2net=ort.InferenceSession(str(MODEL),sess_options=options,providers=['CPUExecutionProvider'])
    LOADED=True
    sample=np.asarray(image.resize((320,320),Image.Resampling.LANCZOS),dtype=np.float32)
    sample/=max(1.,float(sample.max()));sample=(sample-[.485,.456,.406])/[.229,.224,.225]
    batch=sample.transpose(2,0,1)[None].astype(np.float32)
    output=_sessions.u2net.run(None,{_sessions.u2net.get_inputs()[0].name:batch})[0][0,0]
    # U2Net outputs sigmoid probabilities. Per-image min/max normalization can
    # turn a uniformly uncertain background into a confident false foreground.
    probability=np.asarray(Image.fromarray(np.clip(output,0,1).astype('float32'),mode='F').resize(image.size,Image.Resampling.BILINEAR)).copy()
    luminance=cv2.cvtColor(np.asarray(image),cv2.COLOR_RGB2GRAY)/255
    support=(probability>.25).astype('uint8');rim=support-cv2.erode(support,np.ones((5,5),'uint8'))
    probability[(rim>0)&(luminance<.14)&(probability<.55)]=0
    alpha=Image.fromarray(clean_alpha(probability))
    edge=cv2.morphologyEx((np.asarray(alpha)>128).astype('uint8'),cv2.MORPH_GRADIENT,np.ones((3,3),'uint8'))>0
    gradient=cv2.magnitude(cv2.Sobel(luminance.astype('float32'),cv2.CV_32F,1,0),cv2.Sobel(luminance.astype('float32'),cv2.CV_32F,0,1))
    fit=float(np.mean(gradient[edge]>.08)) if edge.any() else 0.

    LATEST={'inferenceMs':round((time.perf_counter()-started)*1000,3),'inputCount':1,'scope':'本地透明前景分割','boundaryFit':fit}
    return alpha


def foreground_model_info():
    global PARAMETERS
    if LOADED and PARAMETERS is None:
        import cv2
        net=cv2.dnn.readNetFromONNX(str(MODEL))
        PARAMETERS=sum(blob.size for name in net.getLayerNames() for blob in net.getLayer(name).blobs)
    return {'loaded':LOADED,'checkpoint':str(MODEL.relative_to(MODEL.parents[2])),
            'parameterCount':PARAMETERS or 0,'weightBytes':MODEL.stat().st_size if MODEL.is_file() else 0,
            'latestInference':LATEST,'role':'Third-party foreground utility; not a self-developed core model',
            'parameterCountMethod':'ONNX layer blob elements measured with OpenCV'}


def cutout_quality(alpha_mask,image):
    """Measured admission gate on original image coordinates, before crop/stroke."""
    a=np.asarray(alpha_mask);binary=(a>128).astype('uint8');h,w=binary.shape
    n,labels,stats,_=cv2.connectedComponentsWithStats(binary,8)
    if n<2:return {'valid':False,'reasons':['empty_foreground'],'foregroundFraction':0.}
    k=1+int(np.argmax(stats[1:,cv2.CC_STAT_AREA]));main=(labels==k).astype('uint8');area=int(main.sum());fraction=float(binary.mean())
    contours,_=cv2.findContours(main,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);contour=max(contours,key=cv2.contourArea);hull=cv2.convexHull(contour);hull_area=max(1.,cv2.contourArea(hull));solidity=min(1.,area/hull_area)
    filled=np.zeros_like(main);cv2.drawContours(filled,[contour],-1,1,-1);hole_ratio=float(((filled>0)&(main==0)).sum()/max(1,filled.sum()))
    # Three-pixel original-edge contact; also detect a five-pixel GrabCut trim.
    margin=max(3,round(min(w,h)*.018));edge=[float(main[:margin+1].any(0).mean()),float(main[:,:margin+1].any(1).mean()),float(main[:,-margin-1:].any(1).mean())]
    perimeter=max(1.,cv2.arcLength(contour,True));contact=(edge[0]*w+(edge[1]+edge[2])*h)/perimeter
    x,y,bw,bh=stats[k,:4];reasons=[]
    if not .08<=fraction<=.68:reasons.append('foreground_area_outside_8_68_percent')
    if solidity<.58:reasons.append('low_solidity')
    if hole_ratio>.22:reasons.append('hollow_subject')
    if max(edge)>.12 and contact>.075:reasons.append('truncated_at_source_edge')
    if max(bw/max(1,bh),bh/max(1,bw))>7:reasons.append('thin_fragment')
    return {'valid':not reasons,'reasons':reasons,'foregroundFraction':fraction,'solidity':solidity,'holeFraction':hole_ratio,'topLeftRightContact':edge,'edgeContactPerimeterFraction':contact,'edgeMarginPixels':margin,'mainBox':[int(x),int(y),int(bw),int(bh)]}


def is_valid_cutout(alpha_mask,image):
    return cutout_quality(alpha_mask,image)['valid']
