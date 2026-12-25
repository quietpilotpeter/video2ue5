"""Import a local Blender assembly bundle into a new stock UE5 project and capture requested frames."""
import argparse
import json
import math
import hashlib
from pathlib import Path
import re
from build_scene import create_project, run, require, HERE


def parse_frames(expr, n):
    if expr == 'all':
        return list(range(n))
    if expr == 'none':
        return []
    values = [int(i) for i in expr.split(',')]
    require(len(set(values)) == len(values) and all(0 <= i < n for i in values), 'Bad frame list')
    return values


def load_data(bundle):
    def local(name):
        file = (bundle/name).resolve()
        require(file.parent == bundle and file.is_file(), 'Missing or non-local file: '+str(name))
        return file
    data = json.loads(local('manifest.json').read_text(encoding='utf8'))
    require(data['version'] in (1,2) and data['parts'] and data['materials'], 'Invalid bundle')
    local('assembly.fbx')
    roles = {}
    for k,v in data['materials'].items():
        require(re.fullmatch('V2U_[0-9]+',k),'Invalid slot ID')
        if 'print_sha256' in v:
            require(v.get('tex') and hashlib.sha256(local(v['tex']).read_bytes()).hexdigest() == v['print_sha256'],
                    'Print texture checksum mismatch')
        if v.get('kind')=='cutout':
            require(v.get('tex') and Path(v['tex']).suffix.lower() in ('.tga','.png') and
                    v.get('alpha',1.)>=.999,'Cutouts need a PNG or TGA with opacity in alpha')
        for role in ('tex', 'normal_tex', 'rough_tex'):
            name = v.get(role)
            if not name:
                continue
            path = local(name)
            require(roles.setdefault(path.stem.lower(), (role,path)) == (role,path),
                    'Use distinct names for colour, normal and roughness files')
            if role != 'tex':
                require(v.get('kind', 'solid') == 'solid' and v.get('alpha',1.) >= .999
                        and path.suffix.lower() in ('.png','.tga','.jpg','.jpeg','.bmp'),
                        'Use supported image files for data maps on opaque solid materials')
        require(len(v['rgb'])==3 and all(math.isfinite(i) for i in v['rgb']), 'Invalid color')
    names=set()
    for part in data['parts']:
        name = part['name']
        require(re.fullmatch('SM_[0-9]+_[A-Za-z0-9_]+',name) and name not in names, 'Invalid assembly ID')
        names.add(name)
        require(set(part['slots']).issubset(data['materials']), 'Missing material')
    cam=data['camera']
    require(cam['motion'] and isinstance(cam['fps'],int) and 0<cam['fps']<=240,'Bad camera timing')
    for p,r,f in cam['motion']:
        require(len(p)==3 and len(r)==3 and all(len(row)==3 for row in r)
                and f>0 and all(math.isfinite(i) for i in [*p,*r[0],*r[1],*r[2],f]), 'Bad camera')
    validate_motion(data)
    lights=data.get('lighting',{})
    for name in lights.get('environments',{}).values():
        local(name)
    validate_lights(lights,cam,data['materials'])
    from screen_layout import validate_screens
    validate_screens(data, bundle)
    return data


def camera_continuity(cam, max_turn=None, max_step=None):
    """Measure camera cuts in rotation space, independent of Euler wrapping."""
    require(max_turn is None or 0<max_turn<=180, 'Invalid camera angle limit')
    require(max_step is None or 0<max_step<math.inf, 'Invalid camera travel limit')
    peak=dict(turn_degrees=0.,turn_frame=None,step_m=0.,step_frame=None)
    previous=None
    for i,(position,matrix,_) in enumerate(cam['motion']):
        if previous:
            point,basis=previous
            trace=sum(a*b for r,s in zip(basis,matrix) for a,b in zip(r,s))
            angle=math.degrees(math.acos(max(-1.,min(1.,(trace-1.)*.5))))
            step=math.dist(position,point)
            if angle>peak['turn_degrees']:
                peak.update(turn_degrees=angle,turn_frame=i)
            if step>peak['step_m']:
                peak.update(step_m=step,step_frame=i)
            require(max_turn is None or angle<=max_turn,
                    f'Camera turn {angle:.3f} degrees at {i-1} -> {i}. Check coordinate frames or split cuts.')
            require(max_step is None or step<=max_step,
                    f'Camera travel {step:.3f} m at {i-1} -> {i}. Check scale, missing poses or cuts.')
        previous=position,matrix
    return peak


def validate_motion(data):
    for part in data['parts']:
        if 'translation' not in part:
            continue
        rows=part['translation']
        require(data['version']==2 and isinstance(rows,list) and len(rows)==len(data['camera']['motion'])
                and rows and all(isinstance(p,list) and len(p)==3 and all(type(v) in (float,int)
                and math.isfinite(v) for v in p) for p in rows) and rows[0]==[0,0,0],
                'Expected one finite XYZ offset per frame, starting at zero')
        require(not data.get('lighting',{}).get('vertex'), 'Static diffuse is incompatible with motion')


def validate_lights(lights,cam,materials):
    require(0<=lights.get('bloom',.17)<=8,'Invalid bloom intensity')
    flare = lights.get('lens_flare_intensity', .03)
    require(type(flare) in (float, int) and 0 <= flare <= 8, 'Invalid lens flare intensity')
    if 'white_temp_keys' in lights:
        keys = lights['white_temp_keys']
        require(isinstance(keys, list) and keys and len(keys) == len(cam['motion']) and
                all(type(k) in (int, float) and 1500 <= k <= 15000 for k in keys),
                'Expected one white temperature in kelvin (1500 to 15000) per frame')
    if 'haze' in lights:
        fog=lights['haze']
        require(isinstance(fog,dict) and 0<=fog.get('density',-1)<=1 and 0<=fog.get('max_opacity',1.)<=1 and
                math.isfinite(fog.get('height_m',0.)) and 0<fog.get('falloff',.2)<=2 and
                all(0<=fog.get(k,0.)<math.inf for k in ['start_m','cutoff_m']) and
                re.fullmatch('[A-Fa-f0-9]{6}',fog.get('color','A4BBCC')), 'Invalid atmospheric haze')
    if 'exposure' in lights:
        require(len(lights['exposure'])==len(cam['motion']) and
                all(math.isfinite(v) and -16<=v<=16 for v in lights['exposure']), 'Invalid EV curve')
    if 'vertex' in lights:
        require(lights['vertex'].get('scale',3)>0, 'Invalid vertex lighting range')
    for config in lights.get('paint',{}).values():
        require(.25<=config.get('response',1.)<=3.,'Invalid light response')
    for plane in lights.get('planes',[]):
        require(sum(v['label']==plane['material'] for v in materials.values())==1, 'Unknown mirror material')
        require(len(plane['p'])==len(plane['normal'])==3 and
                all(math.isfinite(v) for v in plane['p']+plane['normal']) and
                math.hypot(*plane['normal'])>1e-6,'Invalid mirror plane')
        require(32<=plane.get('width',1024)<=8192,'Invalid mirror resolution')
        blur=plane.get('soften',[0.,0.])
        tint=plane.get('tint',[1.,1.,1.])
        require(len(blur)==2 and all(0<=x<=.25 for x in blur),'Invalid reflection spread')
        require(len(tint)==3 and all(0<=x<=4 for x in tint),'Invalid reflection tint')
        require(0<=plane.get('opacity',1.)<=1 and 0<=plane.get('gain',.75)<=16,'Invalid reflection weight')
        omit=plane.get('omit_parts',[])
        require(isinstance(omit,list) and all(isinstance(n,str) and n for n in omit) and len(omit)==len(set(omit)),
                'Invalid hidden parts')
        for a,b in plane.get('ranges',[]):
            require(0<=a<=b<len(cam['motion']),'Bad visibility range')
    names=set()
    for lamp in lights.get('lights',[]):
        require(lamp['name'] not in names and lamp['type'] in ('sun','point','rect'),'Duplicate or unsupported light')
        if 'angle_deg' in lamp:
            require(lamp['type']=='sun' and 0<=lamp['angle_deg']<=10,'Invalid solar angular diameter')
        names.add(lamp['name'])
        require(0<=lamp.get('dynamic',1.)<=8 and isinstance(lamp.get('dynamic_shadow',False),bool),
                'Invalid runtime light settings')
        require(0<=lamp.get('indirect',1.)<=6.,'Invalid indirect multiplier')
        require(lamp['power']>=0 and len(lamp['p'])==3 and re.fullmatch('[A-Fa-f0-9]{6}',lamp.get('color','FFFFFF')),
                'Invalid light value')
        if lamp['type']!='point':
            require(len(lamp['aim'])==3 and math.dist(lamp['aim'],lamp['p'])>1e-5,'Light direction required')
        if lamp['type']=='rect':
            require(len(lamp['size'])==2 and min(lamp['size'])>0,'Source dimensions required')


def reflection_footprints(lights,cam):
    """Report configured filter diameters before the editor starts, in capture pixels."""
    result=[]
    for layer in lights.get('planes',[]):
        sx,sy=layer.get('soften',[0.,0.])
        if not (sx or sy):
            continue
        width=layer.get('width',1024)
        height=round(width*cam['height']/cam['width'])
        result.append(dict(material=layer['material'],size=[width,height],
                           diameter=[round(2*width*sx,3),round(2*height*sy,3)]))
    return result


def validate_glazing(scene):
    """Isolate transmission on single-material panes without changing a shared material."""
    light=scene.get('lighting',{})
    for name,value in light.get('pane_opacity',{}).items():
        matches=[part for part in scene['parts'] if part.get('part',part['name'])==name]
        require(len(matches)==1 and len(matches[0]['slots'])==1,'Use a unique single-slot pane')
        m=scene['materials'][matches[0]['slots'][0]]
        require(m['kind']=='glass' and 0<=value<=1,'Invalid glass opacity')
        require(not any(p['material']==m['label'] for p in light.get('planes',[])),
                'Use coverage on the plane itself for planar coatings')


def dynamic_lighting(lighting):
    """Use authored lamp power and material albedo, never multiply two diffuse solutions."""
    data=dict(lighting)
    data.pop('vertex',None)
    data.setdefault('motion_blur',.35)
    data['bounce']=0.
    data['cinematic']=True
    for lamp in data.get('lights',[]):
        require('power' in lamp,'Missing source power')
    require(0<=data['motion_blur']<=1,'Invalid motion blur amount')
    for k in ('film_slope','film_toe','film_shoulder','vignette'):
        require(0<=data.get(k,.5)<=1,'Invalid tone control '+k)
    require(1500<=data.get('white_temp',6500.)<=15000,'Invalid white balance')
    return data


def enable_lumen(project):
    config=json.loads(project.read_text(encoding='utf8'))
    config['Plugins'].append(dict(Name='MovieRenderPipeline',Enabled=True))
    project.write_text(json.dumps(config,indent=2),encoding='utf8')
    ini=project.parent/'Config'/'DefaultEngine.ini'
    dynamic=("r.GenerateMeshDistanceFields=True\nr.DynamicGlobalIlluminationMethod=1\n"
             "r.ReflectionMethod=1\nr.Shadow.Virtual.Enable=1\nr.AntiAliasingMethod=2\n"
             "r.DefaultFeature.MotionBlur=True\nr.RayTracing=False\nr.Lumen.HardwareRayTracing=False\n"
             "r.AllowStaticLighting=False\n")
    settings=ini.read_text(encoding='utf8')
    defaults="r.DefaultFeature.MotionBlur=False\nr.AntiAliasingMethod=1\n"
    require(defaults in settings,'Check project template before enabling Lumen')
    ini.write_text(settings.replace(defaults,dynamic)+
                   "\n[/Script/WindowsTargetPlatform.WindowsTargetSettings]\n"
                   "DefaultGraphicsRHI=DefaultGraphicsRHI_DX12\n"
                   "+D3D12TargetedShaderFormats=PCD3D_SM6\n",encoding='utf8')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--bundle',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--editor',type=Path,required=True)
    ap.add_argument('--lumen',action='store_true',help='Build a new dynamic Lumen + VSM project for render_mrq.py')
    ap.add_argument('--frames',default=None,help="zero-based 0,3,8 or all or none")
    ap.add_argument('--size',help='e.g. 1920x1080, keep the camera aspect')
    ap.add_argument('--max-turn',type=float,help='Reject camera rotations above this many degrees per frame')
    ap.add_argument('--max-step',type=float,help='Reject camera moves above this many metres per frame')
    ap.add_argument('--lighting',type=Path,help='Replace lighting for this new build')
    ap.add_argument('--reuse',type=Path,help='Capture a saved project from this tool, without resaving')
    args=ap.parse_args()
    editor, out, bundle = args.editor.resolve(strict=True), args.out.resolve(), args.bundle.resolve(strict=True)
    d=load_data(bundle)
    if any('screen' in m for m in d['materials'].values()):
        require(args.lumen, 'Timed screens require --lumen and render_mrq.py to evaluate Sequencer')
    cam=d['camera']
    continuity=camera_continuity(cam,args.max_turn,args.max_step)
    print('Camera continuity',continuity,flush=True)
    if args.lighting:
        d['lighting']=json.loads(args.lighting.read_text(encoding='utf-8-sig'))
        for name in d['lighting'].get('environments',{}).values():
            source=(bundle/name).resolve(strict=True)
            require(source.is_file() and source.parent==bundle,'Non-local environment')
        validate_lights(d['lighting'],cam,d['materials'])
    validate_motion(d)
    validate_glazing(d)
    parts={r.get('part',r['name']) for r in d['parts']}
    for plane in d.get('lighting',{}).get('planes',[]):
        require(set(plane.get('omit_parts',[]))<=parts,'Unknown hidden part')
    source_hash=hashlib.sha256((bundle/'manifest.json').read_bytes()).hexdigest()
    frames=parse_frames(args.frames if args.frames is not None else ('none' if args.lumen else '0'),len(cam['motion']))
    if args.lumen:
        require(not args.reuse and not frames,'Use a new build without preview frames, then run render_mrq.py')
        d['lighting']=dynamic_lighting(d.get('lighting',{}))
    if args.size:
        w,h=map(int,args.size.split('x'))
        require(16<=min(w,h) and max(w,h)<=8192 and w*cam['height']==h*cam['width'],'Invalid size or aspect')
        cam.update(width=w,height=h)
    out.mkdir(parents=True,exist_ok=False)
    if args.reuse:
        prev=args.reuse.resolve(strict=True)
        receipt=json.loads((prev/'ue.json').read_text(encoding='utf8'))
        require(receipt['reloaded'] and receipt['map']=='/Game/Take/L_Scene','Invalid previous run')
        original=json.loads((prev/'job.json').read_text(encoding='utf8'))
        require(not original.get('lumen'),'Use render_mrq.py to render a Lumen build')
        expected=original.get('manifest_sha256')
        if not expected:
            baseline=load_data(bundle)
            baseline['camera'].update({k:original['scene']['camera'][k] for k in ('width','height')})
            require(baseline==original['scene'],'Camera, lighting or model mismatch')
        require(not original['reuse'] and Path(original['bundle']).resolve()==bundle
                and (not expected or expected==source_hash),'Use the original build and unmodified bundle')
        if not args.lighting:
            d['lighting']=original['scene']['lighting']
        else:
            diff={k for k in set(d['lighting'])|set(original['scene']['lighting'])
                  if d['lighting'].get(k)!=original['scene']['lighting'].get(k)}
            require(diff<={'exposure'},'Only temporary EV changes are allowed during reuse')
        project=prev/'Studio'/'Studio.uproject'
        require(project.is_file(),'Missing saved project')
    else:
        project=create_project(out,editor)
        config=project.parent/'Config'
        config.mkdir()
        (config/'DefaultEngine.ini').write_text(
            '[/Script/EngineSettings.GameMapsSettings]\nEditorStartupMap=/Game/Take/L_Scene\n'
            '[/Script/Engine.RendererSettings]\nr.AllowGlobalClipPlane=True\nr.DefaultFeature.MotionBlur=False\n'
            'r.AntiAliasingMethod=1\nr.DefaultFeature.AutoExposure=False\n'
            '[/Script/Engine.Engine]\nNearClipPlane=1.0\n',encoding='utf8')
    if args.lumen:
        enable_lumen(project)
    footprints=reflection_footprints(d.get('lighting',{}),cam)
    if footprints:
        print('Planar filter diameters in capture pixels:',footprints,flush=True)
        print('Check small bright reflections for repeated edges. Separate surfaces that need different spreads.',flush=True)
    job = out/'job.json'
    job.write_text(json.dumps(dict(out=str(out),bundle=str(bundle),continuity=continuity,scene=d,project=str(project),
                                  frames=frames,lumen=args.lumen,reflection_filters=footprints,manifest_sha256=source_hash,reuse=bool(args.reuse)),allow_nan=False),encoding='utf8')
    run([editor,project, *(['-dx12','-sm6'] if args.lumen else []),"-RenderOffscreen","-unattended","-nosound","-nop4","-NoLiveCoding",
         "-nosplash","-NoSaveConfig","-NoAutoSave","-abslog="+(out/"editor.log").as_posix(),
         "-ExecutePythonScript="+(HERE/"ue_bundle.py").as_posix()],job,out/"launch.log",out/"ue.json")


if __name__=='__main__':
    main()
