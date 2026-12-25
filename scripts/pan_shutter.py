"""Optional display approximation of rotational shutter blur on an already rendered video.

Use the centre ray's motion to integrate a short linear streak. Does not replace
renderer temporal sampling or model independently moving objects or depth.
"""
import json
from pathlib import Path
import numpy as np
import cv2


def lengths(motion, width, shutter):
    if not 0 < shutter <= 1 or len(motion) < 2:
        raise ValueError('Use a shutter fraction in (0,1] and at least two frames')
    rotations=np.asarray([r for _,r,_ in motion],np.float64)
    focal=np.asarray([f for _,_,f in motion],np.float64)
    if rotations.shape!=(len(motion),3,3) or not np.all(np.isfinite(rotations)):
        raise ValueError('Invalid camera basis')
    velocity=np.gradient(rotations[:,:,2],axis=0)
    uv=np.einsum('fji,fj->fi',rotations,velocity)[:,:2]
    return uv*(focal[:,None]*width/960.*shutter)


def kernel(v,cap):
    v=np.array(v,dtype=np.float64,copy=True)
    w=np.linalg.norm(v)
    if w<1.25:
        return None
    v*=min(1.,cap/w)
    x,y=np.ceil(np.abs(v)*.5).astype(int)
    out=np.zeros((2*y+1,2*x+1),np.float32)
    ts=np.linspace(-.5,.5,max(24,round(8*min(w,cap))))
    xx,yy=ts*v[0]+x,ts*v[1]+y
    a,b=np.minimum(xx.astype(int),2*x),np.minimum(yy.astype(int),2*y)
    for ix in [0,1]:
        for iy in [0,1]:
            wt=(1-np.abs(xx-a-ix))*(1-np.abs(yy-b-iy))
            np.add.at(out,(np.minimum(b+iy,2*y),np.minimum(a+ix,2*x)),wt)
    return out/out.sum()


def blur_clip(images, path, width, frames, shutter):
    motion=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if isinstance(motion,dict):
        motion=motion.get('camera',motion)['motion']
    if len(motion)!=frames:
        raise ValueError('Shutter samples do not match the film length')
    values=lengths(motion,width,shutter)
    cv2.setNumThreads(5)
    for rgb,v in zip(images,values,strict=True):
        # Bound the streak around the centre tap to avoid smearing across a cut.
        cap=max(3,width*.0125)
        if np.linalg.norm(v)>cap*3:
            yield rgb
            continue
        k=kernel(v,cap)
        if k is None:
            yield rgb
        elif min(k.shape)==1 or np.prod(k.shape)<70:
            yield cv2.filter2D(rgb,-1,k,borderType=cv2.BORDER_REFLECT101)
        else:
            # For long pans the major axis dominates. Limit expensive 2D convolutions.
            horizontal=abs(v[0])>=abs(v[1])
            length=2*int(round(min(cap,np.linalg.norm(v))*.5))+1
            size=(length,1) if horizontal else (1,length)
            yield cv2.blur(rgb,size,borderType=cv2.BORDER_REFLECT101)
