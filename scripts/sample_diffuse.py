"""CPU shadow and diffuse sampler for bake_vertices. No input plates or learned lighting."""
import json
import math
from pathlib import Path
import sys
import time
import numpy as np
from embreex import rtcore_scene
from embreex.mesh_construction import TriangleMesh


def normalize(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-9)


def linear(hex6):
    s=np.frombuffer(bytes.fromhex(hex6),dtype=np.uint8).astype('f')/255
    return np.where(s<.04045,s/12.92,((s+.055)/1.055)**2.4)


def directions(count):
    j=np.arange(count)+.5
    z=2*j/count-1
    r=np.sqrt(1-z*z)
    phi=2*np.pi*j*.618033989
    return np.column_stack((np.cos(phi)*r,np.sin(phi)*r,z)).astype('f')


def dot(a,b):
    return np.einsum('ij,ij->i',a,b)


def sample(root):
    now=time.time()
    light=json.loads((root/'lights.json').read_text(encoding='utf8'))
    spec=light['vertex']
    tri=np.load(root/'tri.npy')
    p,n=(np.load(root/file) for file in ('p.npy','n.npy'))
    n=normalize(n)
    scene=rtcore_scene.EmbreeScene()
    geometry=TriangleMesh(scene,tri)
    p=p+n*spec.get('bias',.0022)
    ambient=linear(spec.get('color','FFFFFF'))*light.get('bounce',.2)
    result=np.zeros_like(p)
    ao_dirs=directions(spec.get('ao_samples',28))
    count=spec.get('samples',14)
    for i in range(0,len(p),80000):
        q=p[i:i+80000]
        normal=n[i:i+len(q)]
        ao=np.zeros(len(q),'f')
        for d in ao_dirs:
            nd=normal@d
            j=np.flatnonzero(nd>0)
            if not len(j): continue
            dist=scene.run(q[j],np.broadcast_to(d,(len(j),3)).copy(),query='DISTANCE')
            ao[j]+=np.clip(dist/spec.get('reach',.48),0,1)*nd[j]
        occ=np.clip(ao*(4/len(ao_dirs)),0,1)
        rgb=ambient[None,:]*(.16+.84*occ[:,None])
        for lamp in light.get('lights',[]):
            center=np.array(lamp['p'],dtype='f')
            axis=center-q
            d2=dot(axis,axis)
            use=np.flatnonzero((d2<lamp.get('range',6.)**2)&(dot(normal,axis)>-.06))
            if not len(use):continue
            typ=lamp['type']
            if typ=='rect':
                w,h=lamp['size']
                fwd=normalize(np.array(lamp['aim'],dtype='f')-center)
                side=normalize(np.cross(fwd,[0,0,1] if abs(fwd[2])<.99 else [0,1,0]))
                up=np.cross(side,fwd)
                jitter=[(side*w*((k+.5)/count-.5)+up*h*(((k+.5)*.618033989)%1-.5)).astype('f') for k in range(count)]
                rad=w*h/math.pi
            elif typ=='point':
                radius=lamp.get('radius',.10)
                jitter=directions(max(3,count//3))*radius
                rad=radius**2
            else:
                raise ValueError('Diffuse pass accepts rect and point sources')
            a,b=q[use],normal[use]
            energy=np.zeros(len(a),'f')
            for delta in jitter:
                toward=center+delta-a
                radius2=dot(toward,toward)
                unit=toward/np.maximum(np.sqrt(radius2[:,None]),1e-6)
                strength=np.maximum(0,dot(b,unit))/(radius2+rad+.001)
                if typ=='rect':
                    strength*=np.clip(unit@(-fwd),0,1)
                if lamp.get('shadow',True):
                    hit=scene.run(a,toward,query='DISTANCE')
                    strength[hit<.999]=0
                energy+=strength
            attenuation=np.maximum(0,1-(d2[use]/lamp.get('range',6.)**2)**2)**2
            gain=lamp['power']*spec.get('power',1.)/(math.pi*len(jitter))
            rgb[use]+=(energy*attenuation*gain)[:,None]*linear(lamp.get('color','FFFFFF'))
        result[i:i+len(q)]=rgb/spec.get('scale',3.)
        print('Diffuse samples',i+len(q),'of',len(p),'time',round(time.time()-now,1),flush=True)
    np.save(root/'rgb.npy',np.clip(result,0,1))


if __name__=='__main__':
    sample(Path(sys.argv[1]))
