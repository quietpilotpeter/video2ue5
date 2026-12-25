"""Fit a bounded exposure curve using two genuine UE probe renders and an aligned luma scan."""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter1d


def fit_curve(y, low, high, step, skip=(), limit=1.8, sigma=2., breaks=()):
    arrays=np.array([y,low,high],float)
    n=len(y)
    if not n or arrays.shape!=(3,n) or step<=0 or limit<=0 or sigma<0:
        raise ValueError('Invalid probe setup')
    if not np.isfinite(arrays).all():
        raise ValueError('Non-finite luma')
    if any(i<0 or i>=n for i in skip) or any(i<=0 or i>=n for i in breaks):
        raise ValueError('Invalid holdout or segment')
    slope=(arrays[2]-arrays[1])/step
    delta=np.clip((arrays[0]-arrays[1])/np.maximum(slope,10.),-limit,limit)
    valid=slope>5.
    valid[list(skip)]=False
    edges=[0,*sorted(set(breaks)),n]
    for a,b in zip(edges,edges[1:]):
        ix=np.flatnonzero(valid[a:b])+a
        if not len(ix):
            raise ValueError('No responsive probe frames in segment')
        values=np.interp(np.arange(a,b),ix,delta[ix])
        delta[a:b]=gaussian_filter1d(values,sigma,mode='nearest') if sigma else values
    return delta


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('baseline',type=Path,help='Full scan_luma output from the base take')
    ap.add_argument('probe',type=Path,help='Full scan_luma output with only a global EV increase')
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--base',type=float,required=True,help='Manual exposure bias of the baseline in stops')
    ap.add_argument('--step',type=float,default=1.)
    ap.add_argument('--limit',type=float,default=1.8)
    ap.add_argument('--sigma',type=float,default=2.)
    ap.add_argument('--skip',type=int,nargs='+',default=[])
    ap.add_argument('--breaks',type=int,nargs='+',default=[])
    a=ap.parse_args()
    lo,hi=(json.loads(path.read_text(encoding='utf8')) for path in (a.baseline,a.probe))
    if lo['fps']!=hi['fps'] or lo['frames']!=hi['frames'] or lo['columns'][:2]!=['real_y','ue_y'] or hi['columns'][:2]!=lo['columns'][:2]:
        raise ValueError('Scan timing or columns differ')
    b,p=(np.asarray(scan['series']) for scan in (lo,hi))
    if not np.allclose(b[:,0],p[:,0],atol=.01):
        raise ValueError('Reference plates differ')
    ev=fit_curve(b[:,0],b[:,1],p[:,1],a.step,a.skip,a.limit,a.sigma,a.breaks)+a.base
    a.out.parent.mkdir(exist_ok=True,parents=True)
    with a.out.open('x',encoding='utf8') as f:
        json.dump({'exposure':ev.round(5).tolist(),'excluded':a.skip,'breaks':a.breaks},f,indent=1,allow_nan=False)
    print(len(ev),'samples',float(ev.min()),float(ev.max()))


if __name__=='__main__':
    main()
