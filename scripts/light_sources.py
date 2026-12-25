"""Estimate a directional source or luminous ceiling patches from calibrated views.
World axes are metric Z-up. R maps camera right/down/forward into world space.
"""
import argparse
from pathlib import Path
import cv2 as cv
import numpy as np
from light_data import require, read, write, image, mask, load_job


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)


def angle(a, b):
    return np.degrees(np.arccos(np.clip(np.sum(unit(a)*unit(b), axis=-1), -1, 1)))


class View:
    def __init__(self, pose, shape, width, center=None):
        h, w = shape
        self.o, self.r, f = (np.array(v, float) for v in pose)
        require(self.o.shape == (3,) and self.r.shape == (3, 3) and f.ndim == 0
                and np.all(np.isfinite(self.o)) and np.isfinite(f) and f > 0 and width > 0
                and np.allclose(self.r.T @ self.r, np.eye(3), atol=1e-3)
                and np.linalg.det(self.r) > .999, "Invalid pose or focal length")
        self.c = np.array(center if center is not None else [(w-1)/2, (h-1)/2])
        self.f = f*w/width
        self.size = np.array([w, h])

    def rays(self, uv):
        a = np.asarray(uv, float)
        require(a.shape[-1] == 2 and (a >= 0).all() and (a < self.size).all(), "Pixel outside image")
        v = np.concatenate(((a-self.c)/self.f, np.ones(a.shape[:-1]+(1,))), axis=-1)
        return unit(v @ self.r.T)

    def plane(self, uv, z):
        d = self.rays(uv)
        require((np.abs(d[..., 2]) > .01).all(), "Grazing ray at support plane")
        t = (z-self.o[2])/d[..., 2]
        require((t > 0).all(), "Plane is behind observation")
        return d*t[..., None] + self.o


def peaks(view, y, valid, mode, settings):
    """Return candidate centers with relative brightness and local contrast, before multiview rejection."""
    h, w = y.shape
    solar = mode == "sun"
    sigma = max(.5, w*(.0018 if solar else .00045))
    y = cv.GaussianBlur(y, (0, 0), sigma)
    top = int(h*settings.get("top", .78 if solar else .55))
    keep = valid.copy()
    keep[top:] = False
    if not keep.any():
        return []
    cut = max(settings.get("min_luma", .70 if solar else .94),
              float(y[keep].max())-(.023 if solar else .065))
    select = ((y >= cut) & keep).astype("uint8")
    count, comp, stats, centers = cv.connectedComponentsWithStats(select)
    found = []
    for j in range(1, count):
        x, b, ww, hh, area = [int(v) for v in stats[j]]
        if min(x, b, w-x-ww, top-b-hh) < 1 or not 3 <= area <= h*w*.046:
            continue
        if max(ww, hh) > w*.39 or (solar and min(ww, hh) < max(ww, hh)*.17):
            continue
        pad = max(5, round(.022*w if solar else .009*w))
        window = np.s_[max(0,b-pad):b+hh+pad, max(0,x-pad):x+ww+pad]
        ring = y[window][(comp[window] == 0) & keep[window]]
        if len(ring) < 12:
            continue
        local = comp[b:b+hh, x:x+ww] == j
        luma = float(y[b:b+hh, x:x+ww][local].mean())
        contrast = luma-float(np.median(ring))
        if contrast < settings.get("contrast", .033 if solar else .065):
            continue
        uv = centers[j]
        ry = view.rays(uv)
        if ry[2] < .018:
            continue
        row = dict(uv=uv.round(2).tolist(), peak=luma, contrast=contrast,
                   bbox=[x,b,ww,hh], pixels=area)
        if solar:
            row.update(ray=ry.tolist(), score=(min(contrast, .21)+.055)*area**.30)
        else:
            z = float(settings["ceiling_z"])
            require(z > view.o[2], "Ceiling must be above the camera")
            if (z-view.o[2])/ry[2] > settings.get("range_m", 18.):
                continue
            jv, iu = np.nonzero(local)
            try:
                samples = view.plane(np.c_[iu+x, jv+b], z)
            except ValueError:
                continue
            center = np.median(samples, axis=0)
            if "xy_bounds" in settings:
                x0,y0,x1,y1 = settings["xy_bounds"]
                if not (x0 <= center[0] <= x1 and y0 <= center[1] <= y1):
                    continue
            cov = np.cov((samples-center)[:, :2].T)
            _, axes = np.linalg.eigh(cov)
            dims = np.ptp(np.percentile(samples[:, :2] @ axes, [2,98], axis=0), axis=0)
            if max(dims) > settings.get("max_length_m", 4.):
                continue
            row.update(xyz=center.tolist(), footprint_m=sorted(dims.tolist(), reverse=True))
        found.append(row)
    if solar and found:
        # Cap support at one per view. Small specular spots close to a much larger
        # blown-out disk should not form a competing consensus merely by count.
        best = max(r["score"] for r in found)
        for r in found:
            r["score"] = (r["score"]/best)**2
        found = [r for r in found if r["score"] >= .16]
    return sorted(found, key=lambda a:a.get("score", a["pixels"]), reverse=True)[:(4 if solar else 60)]


def from_shadow(view, y, cast, valid):
    """Vertical caster, locally horizontal receiver. Profile runs along the tip, dark to lit."""
    z, height = float(cast["z"]), float(cast["height_m"])
    require(height > 0, "Need positive caster height")
    foot, tip = view.plane([cast["base"], cast["tip"]], z)
    length = np.linalg.norm(foot-tip)
    require(length > .01, "Degenerate shadow")
    out = dict(ray=unit(foot+[0,0,height]-tip).tolist(), length_m=float(length),
               uv=cast["tip"], score=1.)
    if "profile" in cast:
        a,b = cast["profile"]
        pixels = np.linspace(a,b,161)
        pts = view.plane(pixels, z)
        t = (pts-tip) @ unit(tip-foot)
        u,v = np.clip(np.rint(pixels).astype(int),0,view.size-1).T
        g = cv.GaussianBlur(y,(3,3),.7)[v,u]
        dark, bright = np.median(g[:16]), np.median(g[-16:])
        if (valid[v,u].all() and t[0] < 0 < t[-1] and bright-dark > .08
                and np.dot(unit(pts[-1]-pts[0]),unit(tip-foot)) > .95
                and np.linalg.norm(pixels[-1]-pixels[0]) >= 10):
            f = (g-dark)/(bright-dark)
            crossings = [np.flatnonzero(f > v) for v in (.10,.90)]
            if all(len(c) for c in crossings) and np.mean(np.diff(f) < -.06) < .05:
                i,j = [int(c[0]) for c in crossings]
                if 1 <= i < j < 160 and length+t[i] > 0:
                    out["edge_10_90_deg"] = float(np.degrees(np.arctan2(height,length+t[i])
                                                     -np.arctan2(height,length+t[j])))
    return out


def groups(rows, key, tolerance, minimum):
    """One vote per frame. Re-center before assigning inliers. No single-link chaining."""
    n = len(rows)
    if not n:
        return
    pos = np.array([r[key] for r in rows])
    ids = np.array([r["id"] for r in rows])
    available = np.ones(n, bool)
    angular = key == "ray"
    distance = (lambda m: angle(pos, m)) if angular else (lambda m: np.linalg.norm(pos-m, axis=1))
    while available.sum() >= minimum:
        best, seed = (0.,0), None
        for j in np.flatnonzero(available):
            hits = np.flatnonzero(available & (distance(pos[j]) <= tolerance))
            votes = {}
            for i in hits:
                votes[ids[i]] = max(votes.get(ids[i], 0.), rows[i].get("score",1.))
            if len(votes) < minimum:
                continue
            score = (sum(votes.values()),len(votes))
            if score > best:
                best, seed = score, pos[j]
        if seed is None:
            return
        center = seed
        for _ in range(3):
            d = distance(center)
            hits = np.flatnonzero(available & (d <= tolerance))
            pick = {}
            for h in hits:
                if ids[h] not in pick or d[h] < d[pick[ids[h]]]:
                    pick[ids[h]] = h
            chosen = list(pick.values())
            if not chosen:
                break
            center = np.median(pos[chosen], axis=0)
            if angular:
                center = unit(center)
        available[distance(seed) <= tolerance] = False
        available[hits] = False
        if len(chosen) >= minimum:
            yield center, [rows[i] for i in chosen], distance(center)[chosen]


def solve(spec, base):
    cfg = spec["source"]
    mode = cfg["mode"]
    require(mode in ("sun","ceiling","shadow"), "Source mode must be sun, ceiling or shadow")
    require(spec.get("coordinates") == "z_up", "Orient motion to a common Z-up frame first")
    poses = read(base/spec["motion"])
    rows, skipped, used, sizes = [], [], [], {}
    for f in spec["frames"]:
        i = f["id"]
        if f["split"] == "test" or (mode == "shadow" and not f.get("casts")):
            continue
        require(i < len(poses), f"Missing pose index {i}")
        if poses[i] is None:
            skipped.append(i)
            continue
        im = image(base/f["real"])
        sizes[i] = np.array([im.shape[1],im.shape[0]])
        view = View(poses[i], im.shape[:2], spec.get("reference_width", 960), f.get("principal"))
        y = im @ np.array([.2126,.7152,.0722], np.float32)
        valid = mask(base, f.get("source_mask"), y.shape)
        if mode == "shadow":
            found = [from_shadow(view,y,c,valid) for c in f["casts"]]
        elif "source_uv" in f:
            require(mode == "sun", "Explicit sun mark is only valid in sun mode")
            found = [dict(ray=view.rays(f["source_uv"]).tolist(), uv=f["source_uv"], score=1.)]
        else:
            found = peaks(view, y, valid, mode, cfg)
        used.append(i)
        rows.extend(dict(id=i, **obs) for obs in found)
    indoor = mode == "ceiling"
    tol = float(cfg.get("radius_m", .30) if indoor else cfg.get("tolerance_deg", 1.1 if mode=="sun" else 1.8))
    minimum = int(cfg.get("min_views", 3))
    require(tol > 0 and minimum >= 2, "Use positive tolerance and two or more views")
    solutions = []
    for center, sample, dist in groups(rows, "xyz" if indoor else "ray", tol, minimum):
        fit = dict(views=len(sample), observations=sample, support=sum(r.get("score",1.) for r in sample))
        fit["screen_span"] = float(np.linalg.norm(np.ptp([r["uv"]/sizes[r["id"]] for r in sample],axis=0)))
        fit["limited_motion"] = fit["screen_span"] < .03
        if indoor:
            fit.update(xyz_m=center.tolist(), median_radius_m=float(np.median(dist)),
                       footprint_m=np.median([r["footprint_m"] for r in sample], axis=0).tolist())
        else:
            az = float(np.degrees(np.arctan2(center[1],center[0])))
            el = float(np.degrees(np.arcsin(center[2])))
            edges = [s["edge_10_90_deg"] for s in sample if "edge_10_90_deg" in s]
            fit.update(toward_source=center.tolist(), azimuth_deg=az, elevation_deg=el,
                       ue_if_flip_y=dict(pitch=-el,yaw=(180.-az)%360.),
                       median_error_deg=float(np.median(dist)), p90_error_deg=float(np.percentile(dist,90)),
                       edge_10_90_deg=float(np.median(edges)) if edges else None)
        solutions.append(fit)
        if not indoor and len(solutions) == 2:
            break
    solutions.sort(key=lambda s:s["support"],reverse=True)
    status = "candidate" if solutions else "insufficient_evidence"
    if not indoor and len(solutions)>1 and solutions[1]["support"] >= .8*solutions[0]["support"]:
        status = "ambiguous"
    if solutions and all(s["limited_motion"] for s in solutions):
        status = "limited_motion"
    return dict(mode=mode, status=status, sampled=used, missing_poses=skipped, candidates=len(rows),
                sources=solutions, note="Apparent emitters, not measured lux. Check views, scale, glare and occlusion.")


def check_marks(spec, base, solutions, marks):
    """Independent manually identified centers. Never re-fit or choose the winning sun using these."""
    frames = {f["id"]:f for f in spec["frames"] if f["split"]=="test"}
    poses = read(base/spec["motion"])
    results = []
    indoor = solutions["mode"] == "ceiling"
    for row in marks:
        i = row["id"]
        require(i in frames and i not in solutions["sampled"], "Use withheld views only")
        f = frames[i]
        im = image(base/f["real"])
        view = View(poses[i], im.shape[:2], spec.get("reference_width",960), f.get("principal"))
        idx = row.get("index",0)
        require(type(idx)==int and 0<=idx<len(solutions["sources"]), "Unknown source index")
        source = solutions["sources"][idx]
        ray = np.asarray(source["xyz_m"])-view.o if indoor else np.array(source["toward_source"])
        local = ray @ view.r
        require(local[2]>0, "Source behind camera")
        uv = view.c + local[:2]/local[2]*view.f
        observed = view.rays(row["uv"])
        results.append(dict(id=i,index=idx,observed_uv=row["uv"],projected_uv=uv.tolist(),
                            angle_deg=float(angle(observed,ray)),pixel_error=float(np.linalg.norm(uv-row["uv"]))))
    require(bool(results),"Empty validation annotations")
    return dict(rows=results,median_deg=float(np.median([r["angle_deg"] for r in results])),
                median_px=float(np.median([r["pixel_error"] for r in results])))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--checks",type=Path,help="Optional independent test-center annotations in pixels")
    a=p.parse_args()
    job,folder=load_job(a.job)
    result=solve(job,folder)
    if a.checks:
        result["test"]=check_marks(job,folder,result,read(a.checks))
    write(a.out,result)
    print(result["status"],len(result["sources"]))
