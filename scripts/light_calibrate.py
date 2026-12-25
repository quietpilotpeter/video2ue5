"""Calibrate groups of lights from matched, ungraded render probes. Verify on separate real renders.
The solver changes light intensities in stops. It never modifies image pixels or Unreal assets.
"""
import argparse
import hashlib
from pathlib import Path
import numpy as np
import cv2 as cv
from scipy.optimize import least_squares
from light_data import require, load_job, image, mask, write, read

Y = np.array([.2126,.7152,.0722])
METRICS = ("tile_y_mae", "frame_y_bias_abs", "p90_tile_y_abs", "chroma_ab", "shadow_y_mae",
           "mid_y_mae", "bright_y_mae", "clipped_pct")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def measure(base, f, spec, keys):
    """Same spatial support for every version. Keep clipping and geometry errors in the score."""
    ref = image(base/f["real"])
    h,w = ref.shape[:2]
    grid = tuple(spec.get("grid", [16,9]))
    require(len(grid)==2 and all(type(x) is int and 1<=x<=128 for x in grid)
            and grid[0]<=w and grid[1]<=h, "Bad tile grid")
    valid = mask(base,f.get("mask"),(h,w))
    def pool(a):
        return cv.resize(a.astype(np.float32),grid,interpolation=cv.INTER_AREA)
    area = pool(valid)
    chosen = area >= .5
    require(chosen.sum() >= 4, f"Not enough valid tiles in {f['id']}")
    def calc(a):
        require(a.shape == ref.shape, f"Mismatch in frame {f['id']}")
        tile = pool(a*valid[:,:,None])[chosen].astype(float)/area[chosen,None]
        q = a[valid][::4]
        clip = float(100*np.mean(np.any(q > .995,axis=-1)))
        return tile, clip
    data = {"real":calc(ref)}
    for key, path in keys.items():
        data[key] = calc(image(base/path))
    return data, np.flatnonzero(chosen).tolist()


def chroma(a):
    return cv.cvtColor(a.astype("float32")[None,:,:],cv.COLOR_RGB2LAB)[0,:,1:]


def score(ref, target, keep=True):
    r = ref[0] @ Y*255
    v = target[0] @ Y*255
    diff = v-r
    def err(sel):
        return float(np.mean(np.abs(diff[sel]))) if np.any(sel) else None
    s = dict(tile_y_mae=float(np.abs(diff).mean()), frame_y_bias_abs=float(abs(diff.mean())),
             p90_tile_y_abs=float(np.percentile(abs(diff),90)),
             shadow_y_mae=err(r<70), mid_y_mae=err((r>=70)&(r<180)), bright_y_mae=err(r>=180),
             chroma_ab=float(np.mean(np.linalg.norm(chroma(ref[0])-chroma(target[0]),axis=1))),
             clipped_pct=target[1], bias=float(diff.mean()))
    # Separate a widespread offset from a few wrong local shadows. This is a
    # display-domain diagnostic only. No inferred offset is applied to the image.
    mid = (v>20)&(r>20)&(v<235)&(r<235)
    if mid.sum()>=4:
        residual=diff[mid]
        offset=float(np.median(residual))
        common=float(max(np.mean(residual>3),np.mean(residual< -3)))
        s["tone_check"]=dict(median_y=offset,agreement=common,
                             median_deviation=float(np.median(np.abs(residual-offset))),
                             widespread=bool(common>=.70 and abs(offset)>=5))
    if keep:
        s["signed_y"] = diff.round(3).tolist()
    return s


def summary(rows, key):
    out={}
    for m in METRICS:
        vals=[r[key][m] for r in rows if r[key][m] is not None]
        out[m] = float(np.mean(vals)) if vals else None
    return out


def review(spec, base, inputs, verify=False, probes=None):
    rows, diff, response = [], [], []
    for f in inputs:
        paths = {"before":f["ue"]}
        if verify:
            paths["after"]=f["corrected"]
        if probes:
            require(set(f.get("probes", {})) == set(probes), f"Missing probes at {f['id']}")
            paths.update(f["probes"])
            require(len(set(paths.values()))==len(paths), "Probe paths must be distinct")
        data, valid = measure(base, f, spec, paths)
        row = dict(id=f["id"], split=f["split"], tiles=valid, before=score(data["real"],data["before"]))
        if verify:
            row["after"] = score(data["real"],data["after"])
        if probes:
            target = 255*(data["real"][0]-data["before"][0]) @ Y
            slopes = np.stack([255*(data[k][0]-data["before"][0]) @ Y/v for k,v in probes.items()],axis=-1)
            # Ignore a very small amount of negative brightness noise from temporal GI.
            response.append(np.maximum(slopes,0.))
            diff.append(target)
        rows.append(row)
    return rows,diff,response


def powers(spec, base, params):
    if not spec.get("rig"):
        return {}
    rig=read(base/spec["rig"])
    out={}
    for name, light in rig.items():
        group=light["group"]
        if group not in params:
            continue
        factor=2**params[group]
        v=float(light["power"])
        require(v>=0 and np.isfinite(v),f"Invalid baseline {name}")
        out[name]=dict(group=group, before=v, after=v*factor)
    require(set(v["group"] for v in out.values())==set(params),"A fitted group has no lights")
    return out


def check_plan(spec,base,model):
    """Reject internally inconsistent plans, including targets that refer to a different rig."""
    controls=spec.get("controls",{})
    changes=model["changes_ev"]
    limit=float(spec.get("max_stops",.5))
    require(controls and set(controls)==set(changes)==set(model["factors"]),
            "Plan does not cover the expected groups")
    for k,ev in changes.items():
        require(abs(ev)<=min(abs(controls[k]),limit)+1e-7 and
                np.isclose(2.**ev,model["factors"][k],rtol=1e-7,atol=0.),"Invalid EV or multiplier: "+k)
    require(model.get("level")==spec.get("level") and model["lights"]==powers(spec,base,changes),
            "Incorrect level or light targets. Check the rig and re-fit")


def solve(residuals, matrices, offsets, bound):
    """Robust fit in display code values with equal total weight for each time point."""
    x=np.concatenate(matrices)
    d=np.concatenate(residuals)
    weight=np.concatenate([np.full(len(r),1/np.sqrt(len(r)*len(residuals))) for r in residuals])
    scale=np.sqrt(np.sum((x*weight[:,None])**2,axis=0))
    # A stop with less than one display code of effect cannot be resolved reliably.
    active=[]
    ignored={}
    keys=list(offsets)
    for j in np.argsort(-scale):
        if scale[j] < 1.:
            ignored[keys[j]]="weak_response"
            continue
        cols=active+[j]
        mat=weight[:,None]*x[:,cols]/scale[cols]
        if np.linalg.cond(mat)>35:
            ignored[keys[j]]="collinear_response"
            continue
        active.append(int(j))
    stops=np.zeros(len(keys))
    if active:
        sub=x[:,active]
        def cost(u):
            e=sub @ u - d
            # Smooth absolute error. Ridge limits unstable changes in weakly lit areas.
            return np.r_[weight*e/np.sqrt(np.hypot(1.,e/12.)+1.)*np.sqrt(2.),u*2.0]
        lim=np.minimum(bound,np.abs(np.array(list(offsets.values()))[active]))
        result=least_squares(cost,np.zeros(len(active)),bounds=(-lim,lim))
        require(result.success and np.isfinite(result.x).all(),"Fit failed")
        stops[active]=result.x
    delta=dict(zip(keys,stops.tolist()))
    return delta, ignored, dict(zip(keys,scale.tolist())), float(np.sum(np.abs(d-x@stops)*weight**2))


def run(job, action, plan=None):
    spec,base=load_job(job)
    train=[f for f in spec["frames"] if f["split"]=="fit"]
    test=[f for f in spec["frames"] if f["split"]=="test"]
    meta=dict(action=action,job_sha256=sha(job),grid=spec.get("grid",[16,9]),
              level=spec.get("level"),unit="display Y' codes, 0..255, rendered minus reference",
              fit_ids=[f['id'] for f in train], test_ids=[f['id'] for f in test])
    require(bool(train),"Specify fit frames")
    if action=="verify":
        require(test and plan, "Need reserved test frames and a fit result")
        model=read(plan)
        require(model["action"]=="fit" and model["job_sha256"]==meta["job_sha256"]
                and model["fit_ids"]==meta["fit_ids"], "Wrong fit or changed manifest")
        check_plan(spec,base,model)
        meta.update(plan_sha256=sha(plan),changes_ev=model["changes_ev"])
        rows,_,_=review(spec,base,test,verify=True)
        before=summary(rows,"before")
        after=summary(rows,"after")
        better=sum(r["after"]["tile_y_mae"] < r["before"]["tile_y_mae"] for r in rows)
        worse=[r["id"] for r in rows if r["after"]["tile_y_mae"] > r["before"]["tile_y_mae"]+.01]
        delta=before["tile_y_mae"]-after["tile_y_mae"]
        tradeoffs=[k for k in METRICS if k!="tile_y_mae" and before[k] is not None
                   and after[k] is not None and after[k]>before[k]+.01]
        shifts = {key:[r["id"] for r in rows if r[key].get("tone_check",{}).get("widespread")]
                  for key in ("before","after")}
        meta.update(before=before,after=after,improved_frames=better,worse_frames=worse,
                    regressed_metrics=tradeoffs,widespread_offsets=shifts,
                    review_required=bool(delta<=.01 or tradeoffs or worse or len(rows)<3),
                    improvement_pct=100*delta/before["tile_y_mae"] if before["tile_y_mae"]>0 else None,
                    status=("lower_error" if delta>.01 else "higher_error" if delta<-.01 else "unchanged"),
                    frames=rows)
        return meta
    offsets=spec.get("controls") if action=="fit" else None
    if action=="fit":
        require(len(train)>=2 and bool(offsets), "Need 2+ fit frames and a nonempty controls object")
        require(all(k not in ("before","after","real","base","corrected") and isinstance(v,(int,float))
                    and .05<=abs(v)<=2 for k,v in offsets.items()), "Use nonzero probe stops, 0.05 to 2")
    rows,diffs,matrices=review(spec,base,train,probes=offsets)
    meta.update(before=summary(rows,"before"),frames=rows)
    if action=="fit":
        limit=float(spec.get("max_stops",.5))
        require(0<limit<=2,"Use a bounded calibration step")
        changes,ignored,strength,predicted=solve(diffs,matrices,offsets,limit)
        meta.update(status="needs_rerender" if len(ignored)<len(changes) else "insufficient_response",
                    predicted_fit_only=predicted,ignored_controls=ignored,
                    rms_y_per_stop=strength,changes_ev=changes,
                    at_bounds=[k for k,v in changes.items() if abs(v)>=min(abs(offsets[k]),limit)-1e-4],
                    factors={k:2**v for k,v in changes.items()},lights=powers(spec,base,changes))
    return meta


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("action","job","out"):
        if name=="action":
            cli.add_argument(name,choices=("measure","fit","verify"))
        else:
            cli.add_argument(name,type=Path)
    cli.add_argument("--plan",type=Path)
    args=cli.parse_args()
    report=run(args.job,args.action,args.plan)
    write(args.out,report)
    print(report.get("status","measured"),report["before"]["tile_y_mae"],
          report.get("changes_ev",{}),report.get("improvement_pct",""))
