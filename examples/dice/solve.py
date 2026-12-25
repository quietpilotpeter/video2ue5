"""Fit an equal-edge, level-table assembly to manually marked centres in one photograph."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

# Measured on a 3887 by 2592 preview of the full reference. x increases right, y down.
FRAME = (3887, 2592)
# name, rough x / y in edge lengths, in-plane heading, layer
LAYOUT = [
    ("Blue", -.86, .58, -27, 0), ("Red", .58, .88, 5, 0),
    ("Green", 1.32, -.08, 27, 0), ("Plum", .17, -.64, -8, 0),
    ("Violet", -.16, .38, 12, 1), ("Lemon", 1.24, -.25, 29, 1),
]
# F = front, L/R = side, T = top. Row order goes from top to bottom, left to right.
# Entries set to None are occluded. The upper two top centres are kept out of the fit.
OBSERVED = [
    dict(F=[(933,1274),(1094,1473),(1251,1672)],
         R=[(1508,1345),(1625,1289),(1730,1226),(1511,1650),None,None],
         T=[(1216,946),None,(1278,1006),(1024,1026),(1336,1070)]),
    dict(T=[(2370,950)]),
    dict(F=[(2957,1506),(3316,1470),(3140,1672),(2960,1878),(3316,1833)]),
    dict(F=[(1829,1592),(2210,1610),(2020,1793),(1829,1965),(2210,1984)],
         T=[(1918,1219),(2140,1230),(2366,1242),(1847,1302),(2066,1313),(2302,1326)]),
    dict(F=[(1711,525),(2078,511),(1714,890),(2080,874)],
         L=[(1377,424),(1449,493),(1409,634),(1377,775),(1449,853)]),
    dict(F=[(3050,600),(3390,559),(3054,975),(3393,931)],
         L=[(2575,523),(2741,588),(2662,740),(2579,889),(2749,959)]),
]
HOLD = [(4,(1801,244)),(5,(3020,290))]


def coords(face, n, pitch):
    order = {1:[(0,0)], 3:[(-1,1),(0,0),(1,-1)],
             4:[(-1,1),(1,1),(-1,-1),(1,-1)],
             5:[(-1,1),(1,1),(0,0),(-1,-1),(1,-1)],
             6:[(x,y) for y in (1,-1) for x in (-1,0,1)]}
    for u,v in order[n]:
        x,z = pitch*u, pitch*v
        if n == 6:
            x *= 1.196
            z *= .852
        yield {'F':(x,-.5,z),'L':(-.5,-x,z),'R':(.5,x,z),'T':(x,z,.5)}[face]


def project(p, i, point):
    el,d,target,pitch = p[:4]
    x,y,yaw = p[4+3*i:7+3*i]
    a,b,c = point
    x += a*np.cos(yaw) - b*np.sin(yaw)
    y += a*np.sin(yaw) + b*np.cos(yaw)
    z = LAYOUT[i][4]+.5+c-target
    h = d + y*np.cos(el) - z*np.sin(el)
    scale = p[-1]/h
    return np.array([FRAME[0]/2+scale*x,FRAME[1]/2-scale*(y*np.sin(el)+z*np.cos(el))])


def errors(p):
    return np.array([project(p,i,pos)-mark
                     for i,obj in enumerate(OBSERVED)
                     for side,marks in obj.items()
                     for pos,mark in zip(coords(side,len(marks),p[3]), marks) if mark])


def fit():
    init = [.25,14,.87,.237]
    for _,x,y,yaw,_ in LAYOUT:
        init.extend([x,y,np.deg2rad(yaw)])
    init.append(14800)
    def residual(p):
        return np.r_[errors(p).ravel(), (p[-1]-14800)/370, (p[2]-1.)*200, (p[9]-.10)*12]
    solution = least_squares(residual, init, loss="soft_l1", f_scale=5)
    if not solution.success or not np.isfinite(solution.x).all():
        raise RuntimeError("Check the camera fit and marks")
    return solution.x


def solve():
    p = fit()
    check = []
    for i, mark in HOLD:
        estimate = project(p, i, (0, 0, .5))
        check.append(dict(name=LAYOUT[i][0], observed=mark, predicted=estimate.tolist(),
                          error_px=float(np.linalg.norm(estimate-mark))))
    return dict(frame=FRAME, fit_points=len(errors(p)), edge_mm_assumed=16,
                mean_px=float(np.linalg.norm(errors(p), axis=1).mean()), held_out=check,
                camera=dict(elevation=p[0], distance=p[1], target=p[2], focal_px=p[-1]),
                pitch=p[3], parts=[dict(name=name, x=p[4+3*i], y=p[5+3*i], yaw=p[6+3*i], layer=layer)
                                   for i,(name,_,_,_,layer) in enumerate(LAYOUT)])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, type=Path)
    path = ap.parse_args().out
    document = json.dumps(solve(), indent=2, allow_nan=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        print(document, file=stream)
    print(path)
