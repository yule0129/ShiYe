"""Event-cluster paired bootstrap evidence gate and calibration; no test access."""
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import expit

def schedule(epoch):
 a=np.array([.65,.25,.10]);b=np.array([.20,.45,.35]);c=np.array([.10,.30,.60])
 if epoch<=8:return a
 if epoch<=10:
  t=(epoch-8)/2;t=t*t*(3-2*t);return a*(1-t)+b*t
 if epoch<=20:return b
 if epoch<=22:
  t=(epoch-20)/2;t=t*t*(3-2*t);return b*(1-t)+c*t
 return c

def statistics(x,y):return np.array([len(x),np.sum(x),np.sum(y),np.sum(x*x),np.sum(y*y),np.sum(x*y)],float)
def corr(s):
 n,x,y,xx,yy,xy=np.moveaxis(s,-1,0);return (n*xy-x*y)/np.sqrt(np.maximum(1e-15,(n*xx-x*x)*(n*yy-y*y)))
def certify(candidate,incumbent,target,ids,pairs,metadata,seed=7046,resamples=1000):
 events=sorted({metadata[i]['event'] for i in ids});lookup={int(i):j for j,i in enumerate(ids)};moments=[];old=[];wins=[];owins=[];ns=[]
 for event in events:
  local=[j for j,i in enumerate(ids) if metadata[i]['event']==event and metadata[i]['negative'] is None and not metadata[i]['rejected'] and metadata[i]['maxProtectedRegionOcclusion']==0]
  moments.append(statistics(candidate[local],target[local]));old.append(statistics(incumbent[local],target[local]))
  ps=[(lookup[int(w)],lookup[int(l)]) for w,l in pairs if metadata[w]['event']==event and metadata[w]['negative'] is None and metadata[l]['negative'] is None and not metadata[w]['rejected'] and not metadata[l]['rejected'] and metadata[w]['maxProtectedRegionOcclusion']==0 and metadata[l]['maxProtectedRegionOcclusion']==0]
  wins.append(sum(candidate[w]>candidate[l] for w,l in ps));owins.append(sum(incumbent[w]>incumbent[l] for w,l in ps));ns.append(len(ps))
 if len(events)<3 or not sum(ns):raise ValueError('Need >=3 independent validation events and actual safe pairs')
 rng=np.random.default_rng(seed);draw=rng.integers(len(events),size=(resamples,len(events)));newstats=np.asarray(moments)[draw].sum(1);oldstats=np.asarray(old)[draw].sum(1);den=np.maximum(1,np.asarray(ns)[draw].sum(1))
 dp=corr(newstats)-corr(oldstats);dw=(np.asarray(wins)[draw].sum(1)-np.asarray(owins)[draw].sum(1))/den
 # Simultaneous, conservative empirical bound over 15 planned looks and 2 endpoints.
 q=.05/(15*2);lp=float(np.quantile(dp,q));lw=float(np.quantile(dw,q));accepted=lp>0 and lw>0
 return {'accepted':bool(accepted),'resamples':resamples,'unit':'event clusters, paired candidate/incumbent resamples','eventCount':len(events),'safePairCount':sum(ns),'nominalFamilyConfidence':.95,'plannedLooks':15,'lowerQuantile':q,'deltaPearsonLCB':lp,'deltaWinRateLCB':lw,'degradationPearsonUCB':-lp,'degradationWinRateUCB':-lw,'candidateSafePearson':float(corr(np.asarray(moments).sum(0))),'incumbentSafePearson':float(corr(np.asarray(old).sum(0))),'candidateSafeWinRate':sum(wins)/sum(ns),'incumbentSafeWinRate':sum(owins)/sum(ns),'claim':'Empirical finite bootstrap evidence; not an anytime-valid or formal distribution-free certificate.'}

def calibrate(raw,ids,pairs,metadata,targets):
 lookup={int(i):j for j,i in enumerate(ids)};safe=np.array([metadata[i]['negative'] is None and not metadata[i]['rejected'] and metadata[i]['maxProtectedRegionOcclusion']==0 for i in ids]);sigma=max(.005,float(np.std(raw[safe])));center=float(np.mean(raw[safe]));delta=np.array([(raw[lookup[int(w)]]-raw[lookup[int(l)]])/sigma for w,l in pairs]);
 f=lambda logt:float(np.logaddexp(0,-delta/np.exp(logt)).mean())
 fit=minimize_scalar(f,bounds=(-3,3),method='bounded');t=float(np.exp(fit.x));slope=max(.001,float(np.cov(raw,targets)[0,1]/max(1e-12,np.var(raw,ddof=1))));offset=float(np.mean(targets)-np.mean(raw)*slope)
 return [slope,offset],{'T_cal':t,'center':center,'sigma':sigma,'fitPairCount':len(delta),'nllBefore':f(0.),'nllAfter':f(fit.x),'fitSplit':'calibration events only','mapping':'100*sigmoid((raw-safeMean)/(safeStd*T_cal)); relative preference score, not an objective-score estimate'}
