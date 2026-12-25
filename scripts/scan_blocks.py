"""Locate near-black, nearly square connected regions at native resolution for manual review."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np


def boxes(y,minimum=14,maximum=150,threshold=6,fill=.82):
    """One byte per pixel, full-range display luma. Returns xywh, top-left origin."""
    if y.ndim!=2 or y.dtype!=np.uint8 or not (1<=minimum<=maximum and 0<=threshold<255 and 0<fill<=1):
        raise ValueError('Bad input or block limits')
    mask=cv2.compare(y,threshold,cv2.CMP_LE)
    _,_,stats,_=cv2.connectedComponentsWithStats(mask,connectivity=8)
    return [[x,y0,w,h] for x,y0,w,h,area in stats[1:].tolist()
            if minimum<=min(w,h) and max(w,h)<=maximum and min(w,h)>=.85*max(w,h) and area>=fill*w*h]


def images(path):
    if path.is_dir():
        files=sorted((p for p in path.glob('*.png') if p.stem.isdecimal()),key=lambda p:int(p.stem))
        if not files:raise ValueError('No numbered PNGs')
        for i,p in enumerate(files):
            if int(p.stem)!=i:raise ValueError('Frame sequence requires unique consecutive numbers from zero')
            bgr=cv2.imread(str(p),cv2.IMREAD_COLOR)
            if bgr is None:raise IOError(str(p))
            yield cv2.transform(bgr,np.array([[.0722,.7152,.2126]],np.float32))
    else:
        with av.open(str(path)) as media:
            v=media.streams.video[0]
            v.codec_context.thread_count=4
            v.codec_context.thread_type='AUTO'
            table=np.rint(((np.arange(256)-16)*255/219).clip(0,255)).astype('uint8')
            if v.codec_context.color_trc not in (1,2):
                raise ValueError('Convert to SDR first')
            for f in media.decode(v):
                if getattr(f,'rotation',0):raise ValueError('Normalize orientation first')
                if f.is_corrupt:raise ValueError('Corrupt frame')
                if f.format.name not in ('yuv420p','yuvj420p','yuv444p','yuv422p') or f.color_range not in (1,2):
                    raise ValueError('Use tagged 8-bit planar SDR video or a numbered PNG sequence')
                plane=f.planes[0]
                y=np.frombuffer(plane,dtype=np.uint8).reshape(-1,plane.line_size)[:f.height,:f.width]
                yield cv2.LUT(y,table) if f.color_range==1 else y


def events(hits):
    """Group consecutive frames, leaving all candidate coordinates available for inspection."""
    groups=[]
    for row in hits:
        i=row['frame']
        if not groups or i>groups[-1]['end']+1:
            groups.append(dict(start=i,end=i))
        else:
            groups[-1]['end']=i
    return groups


def scan(frames,expected=None,**kwargs):
    results=[]
    dark=[]
    size=None
    count=0
    for i,y in enumerate(frames):
        if size is not None and size!=list(y.shape[::-1]):
            raise ValueError('Image dimensions changed')
        size=list(y.shape[::-1])
        if y.max()<=kwargs.get('threshold',6):
            dark.append(dict(frame=i))
        rects=boxes(y,**kwargs)
        if rects:results.append(dict(frame=i,xywh=rects))
        count+=1
    if count==0 or (expected is not None and count!=expected):raise ValueError('Unexpected frame count')
    return dict(size=size,frames=count,settings=kwargs,candidates=results,groups=events(results),near_black_frames=events(dark))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--expected',type=int)
    parser.add_argument('--minimum',type=int,default=14)
    parser.add_argument('--maximum',type=int,default=150)
    parser.add_argument('--threshold',type=int,default=6)
    parser.add_argument('--fill',type=float,default=.82)
    a=parser.parse_args()
    if a.out.exists():parser.error('Choose a new report file')
    cv2.setNumThreads(3)
    report=scan(images(a.source),a.expected,minimum=a.minimum,maximum=a.maximum,threshold=a.threshold,fill=a.fill)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(report['frames'],'frames',len(report['candidates']),'frames to review',len(report['groups']),'intervals,',len(report['near_black_frames']),'full-frame dark intervals')


if __name__=='__main__':
    main()
