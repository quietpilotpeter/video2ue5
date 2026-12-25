"""Estimate spatially varying camera motion on a static scene, using only its own clean frames."""
import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np


class Shutter:
    """Frame-local, depth-aware screen-space filter. Camera axes are right, down, forward."""
    def __init__(self,motion,width,height,triangles=None,grid=480,shutter=.34,limit=.075,cuts=()):
        if not all(isinstance(n,int) for n in (width,height,grid)):
            raise ValueError('Image and grid dimensions must be integers')
        if width<=0 or height<=0 or not 16<=grid<=2048 or not 0<=shutter<=1 or not 0<limit<=.25:
            raise ValueError('Invalid image size, sampling grid, shutter or streak limit')
        self.rays=None
        self.width,self.height=width,height
        self.span=shutter
        self.cap=width*limit
        self.camera=[(np.asarray(p,'f'),np.asarray(r,'f'),float(f)*width/960) for p,r,f in motion]
        if not self.camera or any(p.shape!=(3,) or r.shape!=(3,3) or not np.isfinite(p).all()
                or not np.allclose(r.T@r,np.eye(3),atol=.001) or not math.isfinite(f) or f<=0
                for p,r,f in self.camera):
            raise ValueError('Invalid camera')
        self.cuts=set(cuts)
        if any(not isinstance(k,int) or k<=0 or k>=len(motion) for k in self.cuts):
            raise ValueError('Cuts identify the first frame of each following shot')
        self.gw=grid
        self.gh=max(1,round(grid*height/width))
        y,x=np.mgrid[:self.gh,:self.gw].astype('f')
        self.xy=np.stack(((x+.5)*(width/self.gw)-width/2,(y+.5)*(height/self.gh)-height/2),2)
        if triangles is not None:
            from embreex import rtcore_scene
            from embreex.mesh_construction import TriangleMesh
            values=np.asarray(triangles,dtype='f',order='C')
            if values.ndim!=3 or values.shape[1:]!=(3,3) or not len(values) or not np.isfinite(values).all():
                raise ValueError('Expected a nonempty N by 3 by 3 triangle array')
            self.rays=rtcore_scene.EmbreeScene()
            self.mesh=TriangleMesh(self.rays,values)
            self.faces=values

    def vectors(self,i):
        """Motion over one exposure, measured in output pixels on a coarser grid."""
        if not 0<=i<len(self.camera):
            raise IndexError(i)
        start=i if not i or i in self.cuts else i-1
        end=i if i+1==len(self.camera) or i+1 in self.cuts else i+1
        if start==end or not self.span:
            return self.xy*0.
        p,r,f=self.camera[i]
        xy=self.xy.reshape(-1,2)
        local=np.column_stack((xy/f,np.ones(len(xy),'f')))
        dirs=np.ascontiguousarray(local@r.T)
        if self.rays is not None:
            depth=self.rays.run(np.broadcast_to(p,dirs.shape).copy(),dirs,query='DISTANCE')
            inv=np.where(depth>.01,1./np.maximum(depth,.01),0.)[:,None]
        else:
            inv=0.
        def project(t):
            eye,axis,fx=self.camera[t]
            v=(dirs+(p-eye)*inv)@axis
            return v[:,:2]*(fx/np.maximum(v[:,2:],.15))
        delta=(project(end)-project(start))*(self.span/(end-start))
        speed=np.sqrt((delta*delta).sum(1,keepdims=True))
        delta*=np.minimum(1.,self.cap/np.maximum(speed,.001))
        return delta.reshape(self.xy.shape)

    def process(self,image,i):
        if image.dtype!=np.uint8 or image.shape!=(self.height,self.width,3):
            raise ValueError('Expected 8-bit three-channel frame at output size')
        v=self.vectors(i)
        peak=float(np.max(np.linalg.norm(v,axis=-1)))
        if peak<1.4:
            return image
        # A cascade of centred two-tap passes integrates a box along the estimated
        # displacement. The initial pass is shorter than one pixel where possible.
        levels=max(1,math.ceil(math.log2(peak)))
        scale=1./(2**(levels+1))
        v*=scale
        temp=image
        # Remap each strip from the complete previous pass to avoid seams.
        # Avoid allocating two image-sized coordinate arrays per tap.
        vx,vy=cv2.split(cv2.resize(v,(self.width,self.height),interpolation=cv2.INTER_LINEAR))
        rows=np.arange(self.height,dtype='f')[:,None]
        cols=np.arange(self.width,dtype='f')[None,:]
        for k in range(levels):
            mult=2.**k
            if peak*scale*mult<.28:continue
            frame=np.empty_like(temp)
            for y in range(0,self.height,384):
                s=slice(y,min(y+384,self.height))
                xdelta=vx[s]*mult
                ydelta=vy[s]*mult
                forward=cv2.remap(temp,cols+xdelta,rows[s]+ydelta,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT101)
                back=cv2.remap(temp,cols-xdelta,rows[s]-ydelta,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT101)
                cv2.addWeighted(forward,.5,back,.5,0,dst=frame[s])
            temp=frame
        return temp


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('pngs',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--triangles',type=Path)
    parser.add_argument('--shutter',type=float,default=.34)
    parser.add_argument('--limit',type=float,default=.075)
    parser.add_argument('--cuts',type=int,nargs='*',default=[])
    args=parser.parse_args()
    camera=json.loads(args.manifest.read_text(encoding='utf-8-sig'))['camera']
    image=cv2.imread(str(args.pngs/'0000.png'))
    if image is None:parser.error('No image 0000.png')
    h,w=image.shape[:2]
    if w*camera['height']!=h*camera['width']:parser.error('Camera aspect ratio differs')
    mesh=np.load(args.triangles,allow_pickle=False) if args.triangles else None
    effect=Shutter(camera['motion'],w,h,mesh,shutter=args.shutter,limit=args.limit,cuts=args.cuts)
    args.out.mkdir(parents=True,exist_ok=False)
    for i in range(len(camera['motion'])):
        name=f'{i:04}.png'
        image=cv2.imread(str(args.pngs/name))
        if image is None:raise ValueError('Missing '+name)
        if not cv2.imwrite(str(args.out/name),effect.process(image,i)):
            raise IOError('Cannot write '+name)


if __name__=='__main__':
    main()
