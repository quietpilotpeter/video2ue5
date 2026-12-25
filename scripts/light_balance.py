"""Fit bounded UE lighting and camera controls, then score independent raw MRQ renders.
No local grade, pixels, or reference imagery are supplied to Unreal.
"""
from pathlib import Path
import argparse
import numpy as np
import cv2 as cv
from scipy.optimize import minimize
from light_data import require, load_job, read, write, image, mask
from light_calibrate import sha, score, powers, Y
from ue_look import FIELDS,camera_at,bounds_for

STATS = ("tile_y_mae","chroma_ab","contrast_error","cast_error","warm_error","tint_error",
         "saturation_error","local_error","frame_y_bias_abs","clipped_pct")
TARGETS = STATS[:4]


def inspect_frame(path, grid, valid):
    rgb=image(path)
    require(valid.shape == rgb.shape[:2],f"Different sizes: {path}")
    def pool(im,size):
        return cv.resize(im.astype("float32"),tuple(size),interpolation=cv.INTER_AREA)
    weights=pool(valid,grid)
    select=weights>=.5
    require(select.sum()>=4,"Less than four usable tiles")
    mean=pool(rgb*valid[:,:,None],grid)[select].astype(float)/weights[select,None]
    # Measure tones before spatial pooling into large tiles so that highlights and
    # actual shadow shapes contribute to contrast. Keep the pixel support fixed.
    size=(min(320,rgb.shape[1]),min(180,rgb.shape[0]))
    val=pool(valid,size)>.99
    require(val.any(),"Mask covers everything")
    a=pool(rgb,size)
    lab=cv.cvtColor(a,cv.COLOR_RGB2LAB)[val]
    y=(a @ Y.astype("float32"))*255
    q=np.percentile(y[val],[10,50,90])
    fine=float(np.mean(np.abs((y-cv.GaussianBlur(y,(0,0),2.2))[val])))
    clipped=float(np.mean((rgb.max(axis=-1)>.995)[valid])*100)
    return dict(tile=mean,indices=np.flatnonzero(select),clipped=clipped,ab=cv.cvtColor(mean.astype("float32")[None],cv.COLOR_RGB2LAB)[0,:,1:].astype(float),
                tones=q,contrast=q[2]-q[0],fine=fine,sat=float(np.linalg.norm(lab[:,1:],axis=1).mean()))


def vector(a):
    # Each spatial sample is [Y' in 8-bit units, Lab a*, Lab b*].
    return np.column_stack([a["tile"] @ Y*255,a["ab"]])


def inputs(base,spec,f,keys):
    shape=image(base/f["real"]).shape[:2]
    valid=mask(base,f.get("mask"),shape)
    grid=spec.get("grid",[16,9])
    require(len(grid)==2 and all(type(x) is int and 1<=x<=128 for x in grid) and
            grid[0]<=shape[1] and grid[1]<=shape[0],"Invalid grid")
    data={k:inspect_frame(base/x,grid,valid) for k,x in keys.items()}
    ref,b=vector(data["real"]),vector(data["base"])
    # A stable near-neutral support: no changing masks after seeing a correction.
    def neutral(x):
        return (x[:,0]>48)&(x[:,0]<226)&(np.linalg.norm(x[:,1:],axis=1)<15)
    gray=neutral(ref)&neutral(b)
    use_neutral=bool(gray.sum()>=max(4,len(gray)//12))
    if not use_neutral:
        gray[:]=True
    return data,gray,use_neutral


def stats(a,gray):
    v=vector(a)
    return np.r_[v[:,0].mean(),v[gray,1:].mean(axis=0),v[:,1:].mean(axis=0),
                 a['contrast'],a['sat'],a['fine'],a['tones']]


def metrics(real,a,gray):
    s=score((real["tile"],real["clipped"]),(a["tile"],a["clipped"]))
    v=stats(a,gray)-stats(real,gray)
    s.update(warm_bias=v[2],tint_bias=v[1],warm_error=abs(v[2]),tint_error=abs(v[1]),
             cast_error=float(np.linalg.norm(v[1:3])),contrast_error=abs(v[5]),
             saturation_error=abs(v[6]),local_error=abs(v[7]),contrast=float(a["contrast"]),
             p10=float(a["tones"][0]),p90=float(a["tones"][2]))
    return s


def segments(spec):
    """Non-overlapping plateaux. Smooth transitions only in explicitly specified gaps."""
    seg=spec.get("looks") or [dict(name="fixed",span=[0,max(f["id"] for f in spec["frames"])])]
    ids=[f["id"] for f in spec["frames"] if f["split"]=="fit"]
    end=-1
    for q in seg:
        a,b=q["span"]
        require(type(a) is int and type(b) is int and end<a<=b and any(a<=i<=b for i in ids),
                "Each nonoverlapping look window needs a fit frame")
        end=b
    return seg


def blend(i,seg):
    w=np.zeros(len(seg))
    for k,q in enumerate(seg):
        a,b=q["span"]
        if i<=b:
            if i<a and k>0:
                start=seg[k-1]["span"][1]
                t=(i-start)/(a-start)
                w[k]=t*t*(3-2*t)
                w[k-1]=1-w[k]
            else:w[k]=1.
            return w
    w[-1]=1.
    return w


def config(spec):
    lights=spec.get("controls",{})
    camera=spec.get("camera_controls",{})
    require(bool(lights or camera),"Need one or more controlled probes")
    require(not set(lights)&(set(FIELDS)|{"base","real","after","old","before","corrected"}),
            "Reserved control name")
    for k,v in lights.items():
        require(.05<=abs(v)<=2,f"Invalid light probe {k}")
    for k,v in camera.items():
        require(k in FIELDS and 0<abs(v)<=FIELDS[k][1],f"Invalid UE camera probe {k}")
    limit=float(spec.get("max_stops",.20))
    require(0<=limit<=1,"Use a conservative single lighting step")
    return lights,camera,limit


def fit(spec,base):
    lights,camera,limit=config(spec)
    steps={**lights,**camera}
    seg=segments(spec)
    rows=[f for f in spec["frames"] if f["split"]=="fit"]
    require(len(rows)>=2,"Need two or more fit frames")
    samples=[]
    landmarks=[]
    for f in rows:
        require(set(f["probes"])==set(steps),f"Missing or unexpected probe {f['id']}")
        d,g,neutral=inputs(base,spec,f,dict(real=f["real"],base=f["ue"],**f["probes"]))
        def arrays(func):
            start=func(d["base"])
            return (start-func(d["real"]),np.stack([func(d[k])-start for k in steps],axis=-1))
        samples.append((arrays(vector),arrays(lambda q:stats(q,g)),neutral))
        # Reviewer-selected regions constrain parameters only. No local compositing.
        nx,ny=spec.get("grid",[16,9])
        def zone(frame,rect):
            l,t,r,b=rect
            require(0<=l<r<=1 and 0<=t<b<=1,"Use normalized [left,top,right,bottom]")
            ix=frame["indices"]
            u=(ix%nx+.5)/nx
            v=(ix//nx+.5)/ny
            sel=(u>=l)&(u<=r)&(v>=t)&(v<=b)
            require(sel.sum()>=2,"Need at least two valid tile centers per landmark")
            return vector(frame)[sel].mean(axis=0)
        for region in f.get("anchors",[]):
            require(region.get("label") and 0<region.get("weight",1.)<=3.,"Label and bound each anchor")
            target=zone(d["real"],region["real"])
            rect=region.get("ue",region["real"])
            origin=zone(d["base"],rect)
            mat=np.stack([zone(d[k],rect)-origin for k in steps],axis=1)
            landmarks.append((len(samples)-1,origin-target,mat,region.get("weight",1.)))
    # Optimize in measured fractions of each perturbation. A single shared rig is
    # used for the shot. Only camera offsets may move between exposure windows.
    nc,nl=len(camera),len(lights)
    nvar=nl+nc*len(seg)
    mixing=np.stack([blend(f["id"],seg) for f in rows])
    bounds=[(-min(1.,limit/abs(u)),min(1.,limit/abs(u))) for u in lights.values()]
    for part in seg:
        limits=bounds_for(spec,part)
        for k,v in camera.items():
            lo,hi=limits[k]
            bounds.append(tuple(sorted([lo/v,hi/v])))
    src=np.stack([s[1][0] for s in samples])
    slopes=np.stack([s[1][1] for s in samples])
    t0=np.concatenate([s[0][0] for s in samples])
    jac=np.concatenate([s[0][1] for s in samples])
    owner=np.repeat(np.arange(len(rows)),[len(s[0][0]) for s in samples])
    weights=1/np.bincount(owner)[owner]
    # Refuse unobservable and nearly duplicate parameters, including disabled PP overrides.
    signals=jac/np.array([12.,2.,2.])[None,:,None]
    features=signals.reshape(-1,len(steps))
    energy=np.sqrt(np.mean(features**2,axis=0))
    chosen=[]
    ignore={}
    for j in np.argsort(-energy):
        cols=chosen+[int(j)]
        if energy[j]<.035 or np.linalg.cond(features[:,cols])>90:
            ignore[list(steps)[j]]="weak or redundant probe"
            for idx in ([j] if j<nl else range(j,nvar,nc)):
                bounds[idx]=(0.,0.)
        else:chosen.append(int(j))
    def transform(params,weights_by_frame):
        look=params[nl:].reshape(len(seg),nc)
        return np.column_stack([np.tile(params[:nl],(len(weights_by_frame),1)),weights_by_frame@look]),look
    def robust(x):
        return 2*(np.sqrt(1+x*x)-1)
    def errors(tile,summary):
        def mean(x):
            return np.bincount(owner,weights=weights*x)
        return np.column_stack([mean(np.abs(tile[:,0])),mean(np.linalg.norm(tile[:,1:],axis=1)),
                                abs(summary[:,5]),np.linalg.norm(summary[:,1:3],axis=1)])
    initial=errors(t0,src)
    # Scales are display tolerances, never radiometric units.
    scale=np.array([10.,1.6,1.7,2.,2.,12.,1.65,1.5,16.,14.,16.])
    def objective(params):
        frac,look=transform(params,mixing)
        v=t0+np.einsum("ijk,ik->ij",jac,frac[owner])
        s=src+np.einsum("ijk,ik->ij",slopes,frac)
        spatial=np.sum(weights[:,None]*robust(v/[24.,4.,4.]))/len(rows)
        per=robust(s/scale)
        per[:,1:3]*=np.array([1. if a[2] else .30 for a in samples])[:,None]
        tonality=np.mean(per @ [.57,.89,.89,.50,.50,.94,.41,.25,.24,.20,.24])
        loss=errors(v,s)-initial
        risk=np.maximum(loss-[.2,.015,.5,.03],0)/[2.4,.27,4.,.44]
        guard=np.mean(np.sum(risk**2,axis=1))*.84
        # Anchor weak evidence to the original. Adjacent windows share a continuity prior.
        penalty=.55*np.sum(params[:nl]**2)
        if nc:
            penalty+=.19*np.mean(np.sum(look**2,axis=1))
            if len(look)>1:
                smooth=np.array([.58 if k in ("temp","tint","sat") else .17 for k in camera])
                penalty+=np.mean((np.diff(look,axis=0)**2)@smooth)
        focus=0.
        for fidx,base_error,response,importance in landmarks:
            next_error=base_error+response@frac[fidx]
            focus+=importance*(robust(next_error/[13.,3.,3.]) @ [1.,.5,.5]
                               +np.sum((np.maximum(abs(next_error)-abs(base_error)-[1.,.2,.2],0.)/[2.,.55,.55])**2))
        return spatial+tonality+guard+penalty+focus/len(rows)
    init=np.zeros(nvar)
    if any(hi>lo for lo,hi in bounds):
        opt=minimize(objective,init,method="L-BFGS-B",bounds=bounds,
                     options=dict(maxiter=230,maxfun=max(16000,nvar*240),ftol=1e-8))
        require(opt.success and np.isfinite(opt.x).all(),str(opt.message))
        vals=opt.x if objective(opt.x)<objective(init) else init
    else:vals=init
    lights_ev={k:float(vals[j]*v) for j,(k,v) in enumerate(lights.items())}
    def look_at(i):
        x=transform(vals,np.array([blend(i,seg)]))[0][0]
        return {k:float(x[nl+j]*v) for j,(k,v) in enumerate(camera.items())}
    curves=[dict(name=q["name"],span=q["span"],deltas=look_at(q["span"][0])) for q in seg]
    return dict(action="balance",level=spec.get("level"),lights_ev=lights_ev,
                lights=powers(spec,base,lights_ev),ignored=ignore,
                fit_ids=[f["id"] for f in rows],
                test_ids=[f["id"] for f in spec["frames"] if f["split"]=="test"],
                curves=curves,look={str(f["id"]):look_at(f["id"]) for f in spec["frames"] if f["split"]!="source"},
                **{"predicted_fit_loss":[float(objective(init)),float(objective(vals))]})


def verify_plan(spec,base,plan):
    lights,camera,limit=config(spec)
    require(plan["action"]=="balance" and plan["level"]==spec.get("level"),"Mismatched look plan")
    require(set(plan["lights_ev"])==set(lights),"Unexpected light group")
    for name,v in plan["lights_ev"].items():
        require(abs(v)<=min(limit,abs(lights[name]))+1e-6,"Lighting step exceeds limit")
    require(powers(spec,base,plan["lights_ev"])==plan["lights"],"Rig differs from plan")
    require(all(plan[s+"_ids"]==[r["id"] for r in spec["frames"] if r["split"]==s]
                for s in ("fit","test")),"Frame splits changed")
    for seg,curve in zip(segments(spec),plan["curves"],strict=True):
        require(seg["span"]==curve["span"] and set(curve["deltas"])==set(camera),"Wrong look window")
        for key,v in curve["deltas"].items():
            lo,hi=bounds_for(spec,seg)[key]
            require(lo-1e-6<=v<=hi+1e-6,"Camera step exceeds limit")
    for f in spec["frames"]:
        if f["split"]=="source":continue
        require(f["id"] in plan[f["split"]+"_ids"],"Split changed")
        sample=plan["look"][str(f["id"])]
        require(set(sample)==set(camera) and all(abs(sample[k]-v)<1.e-7 for k,v in camera_at(plan,f["id"]).items()),
                "Per-frame settings do not match the curve")


def summarize(rows):
    keys=list(rows[0]["scores"])
    avg={k:{m:float(np.mean([r["scores"][k][m] for r in rows])) for m in STATS} for k in keys}
    def vs(key):
        out={}
        for name in TARGETS:
            before,after=avg[key][name],avg["new"][name]
            diff=lambda r:r["scores"]["new"][name]-r["scores"][key][name]
            out[name]=dict(change_pct=100*(after-before)/before if before>1.e-9 else None,
                           worse=[r["id"] for r in rows if diff(r)>.01],
                           better=[r["id"] for r in rows if diff(r)<-.01])
        return out
    return dict(n=len(rows),means=avg,relative={k:vs(k) for k in keys if k!="new"})


def verify(spec,base,plan):
    verify_plan(spec,base,plan)
    rows=[]
    for f in spec["frames"]:
        if f["split"]!="test":continue
        paths=dict(real=f["real"],base=f["ue"],new=f["corrected"])
        if "previous" in f:paths["old"]=f["previous"]
        require(len(set(paths.values()))==len(paths),"Need distinct matched render files")
        d,gray,neutral=inputs(base,spec,f,paths)
        row=dict(id=f["id"],cohort=f.get("cohort","validation"),neutral=neutral,
                 files={k:sha(base/v) for k,v in paths.items()},
                 gray_tiles=int(gray.sum()),scores={k:metrics(d["real"],a,gray) for k,a in d.items() if k!="real"})
        rows.append(row)
    require(rows and all(r["scores"].keys()==rows[0]["scores"].keys() for r in rows),
            "Need test views with consistent versions")
    cohorts={g:summarize([r for r in rows if r["cohort"]==g]) for g in sorted(set(r["cohort"] for r in rows))}
    flags=[]
    for name,item in cohorts.items():
        avg=item["means"]
        for key in TARGETS+("warm_error","tint_error"):
            if avg["new"][key]>avg["base"][key]+.01:flags.append([name,"mean",key])
        if avg["new"]["clipped_pct"]>avg["base"]["clipped_pct"]+.2:flags.append([name,"clipping"])
        if item["n"]<3:flags.append([name,"few_views"])
    for row in rows:
        before,new=(row["scores"][k] for k in ("base","new"))
        for key,margin in zip(TARGETS+("warm_error","tint_error"),[.65,.18,4.,.35,.50,.50]):
            if new[key]>before[key]+margin:flags.append([row["id"],"regression",key])
        if new["clipped_pct"]>before["clipped_pct"]+.5:flags.append([row["id"],"clipping"])
        if not row["neutral"]:flags.append([row["id"],"no_neutral_support"])
    return dict(action="compare",frames=rows,cohorts=cohorts,all=summarize(rows),flags=flags,
                decision="keep_baseline_pending_review" if flags else "needs_visual_review")


def run(job,action,plan_path=None):
    spec,base=load_job(job)
    if action=="fit":
        out=fit(spec,base)
        verify_plan(spec,base,out)
    else:
        require(plan_path,"Provide --plan")
        model=read(plan_path)
        require(model["job_sha256"]==sha(job),"Manifest changed since fit")
        out=verify(spec,base,model)
        out["plan_sha256"]=sha(plan_path)
    out["job_sha256"]=sha(job)
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["fit","verify"])
    parser.add_argument("job",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--plan",type=Path)
    args=parser.parse_args()
    report=run(args.job,args.action,args.plan)
    write(args.out,report)
    print(report.get("lights_ev",report.get("decision")),report.get("ignored",report.get("flags")))
