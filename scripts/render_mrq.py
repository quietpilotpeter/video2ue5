"""Render a saved --lumen build through the UE Movie Render Queue in an isolated editor."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
NEEDED={'r.DynamicGlobalIlluminationMethod':1,'r.ReflectionMethod':1,'r.GenerateMeshDistanceFields':1,
        'r.Lumen.DiffuseIndirect.Allow':1,'r.Lumen.Reflections.Allow':1,
        'r.Shadow.Virtual.Enable':1,'r.Lumen.HardwareRayTracing':0,'r.ScreenPercentage':100}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(p):
    return p.read_text(encoding='utf-8-sig')


def plan(build,size,start,stop,warmup):
    build=build.resolve(strict=True)
    receipt=json.loads(read(build/'ue.json'))
    job=json.loads(read(build/'job.json'))
    project=build/'Studio'/'Studio.uproject'
    require(project.is_file() and project.resolve().is_relative_to(build),'Missing local project')
    require(job.get('lumen') and receipt.get('lumen_project') and receipt['reloaded'] and
            not receipt['static_diffuse'] and not job.get('reuse'),'Build a fresh project with --lumen first')
    camera=job['scene']['camera']
    n=len(camera['motion'])
    w,h=map(int,size.lower().split('x')) if size else (camera['width'],camera['height'])
    require(16<=min(w,h) and max(w,h)<=8192 and w*camera['height']==h*camera['width'],
            'Invalid output size or aspect ratio')
    stop=n if stop is None else stop
    require(0<=start<stop<=n and 0<=warmup<=256,'Check start, exclusive stop or warmup')
    return dict(project=str(project),count=n,size=[w,h],fps=camera['fps'],start=start,stop=stop,
                warmup=warmup,inspect=list(NEEDED)+['r.Shadow.Virtual.MaxPhysicalPages',
                'r.Lumen.Reflections.DownsampleFactor','r.MotionBlurQuality','r.RayTracing','sg.ShadowQuality'])


def verify(settings,rows):
    require(len(rows)==settings['stop']-settings['start'],'Incomplete runtime observations')
    for i,row in enumerate(rows):
        require(row['index']==i and row['size']==settings['size'],'Output frame or size mismatch')
        for k,v in NEEDED.items():
            require(float(row['cvars'].get(k,'nan'))==v,'Unexpected runtime setting '+k)
        a=row['aa']
        require('AAM_TEMPORAL_AA' in a['anti_aliasing_method'] and a['override_anti_aliasing'] and
                a['render_warm_up_count']==settings['warmup'] and a['spatial_sample_count']==1 and
                a['temporal_sample_count']==1 and a['engine_warm_up_count']==8 and
                a['render_warm_up_frames'],'Unexpected sampling settings')


def inspect_frames(folder,settings):
    from PIL import Image
    paths=sorted(p for p in folder.iterdir() if p.suffix.lower()=='.png')
    expected=[f'{i:04}.png' for i in range(settings['start'],settings['stop'])]
    require([p.name for p in paths]==expected,'Wrong output sequence')
    for p in paths:
        with Image.open(p) as f:
            require(f.format=='PNG' and list(f.size)==settings['size'],'Unexpected PNG dimensions')
            f.verify()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',required=True,type=Path)
    parser.add_argument('--editor',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--size',help='WIDTHxHEIGHT at the camera aspect')
    parser.add_argument('--start',type=int,default=0)
    parser.add_argument('--stop',type=int,help='Exclusive, defaults to shot end')
    parser.add_argument('--warmup',type=int,default=36)
    args=parser.parse_args()
    settings=plan(args.build,args.size,args.start,args.stop,args.warmup)
    out=args.out.resolve()
    editor=args.editor.resolve(strict=True)
    require(not out.is_relative_to(Path(settings['project']).parent),'Keep outputs outside the project')
    out.mkdir(parents=True,exist_ok=False)
    settings['out']=str(out)
    settings['source']=str(args.build.resolve())
    req=out/'request.json'
    req.write_text(json.dumps(settings,indent=2),encoding='utf8')
    env=dict(os.environ,V2U_JOB=str(req),V2U_MRQ=str(HERE/'ue_mrq.py'))
    cmd=[str(editor),settings['project'],'-RenderOffscreen','-dx12','-sm6','-unattended','-nosound',
         '-nop4','-NoLiveCoding','-nosplash','-NoSaveConfig','-NoAutoSave','-abslog='+(out/'editor.log').as_posix(),
         "-ExecCmds=py __import__('runpy').run_path(__import__('os').environ['V2U_MRQ'])"]
    flags=subprocess.CREATE_NO_WINDOW if sys.platform=='win32' else 0
    with (out/'launch.log').open('xb') as log:
        result=subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=flags)
    require(not result.returncode and (out/'complete.json').is_file(),
            f'MRQ failed, inspect {out}/editor.log and exception.txt')
    receipt=json.loads(read(out/'complete.json'))
    require(receipt['success'] and not receipt['errors'],'MRQ reported errors')
    rows=[json.loads(line) for line in read(out/'runtime.jsonl').splitlines()]
    verify(settings,rows)
    inspect_frames(out/'ue',settings)
    audit=dict(verified=True,engine=receipt['engine'],count=len(rows),start=settings['start'],
               stop=settings['stop'],size=settings['size'],fps=settings['fps'],
               first=rows[0],last=rows[-1])
    (out/'verified.json').write_text(json.dumps(audit,indent=2),encoding='utf8')
    print('Verified MRQ',len(rows),'frames at',settings['size'],flush=True)


if __name__=='__main__':
    main()
