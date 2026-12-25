"""UE5 editor entry point for import_bundle. No asset replacement or saves in capture-only mode."""
import json
import math
import os
from pathlib import Path
import re
import sys
import traceback
import unreal as ue

sys.path.insert(0,str(Path(__file__).resolve().parent))
from ue_scene import require, vec, tint, make_sequence, check_target, check_png

ROOT='/Game/Take'
MAP=ROOT+'/L_Scene'
lib=ue.EditorAssetLibrary
tools=ue.AssetToolsHelpers.get_asset_tools()
mel=ue.MaterialEditingLibrary
actors=ue.get_editor_subsystem(ue.EditorActorSubsystem)
editor=ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
levels=ue.get_editor_subsystem(ue.LevelEditorSubsystem)


def props(obj, **values):
    for key,value in values.items():
        obj.set_editor_property(key,value)
    return obj


def texture_slots(material):
    """The bundle defines texture roles. A blue colour map can look like a normal map to UE."""
    tc = ue.TextureCompressionSettings
    for role, param, mode in (('tex', 'Map', tc.TC_DEFAULT),
                              ('normal_tex', 'NormalMap', tc.TC_NORMALMAP),
                              ('rough_tex', 'RoughMap', tc.TC_MASKS)):
        if material.get(role):
            yield param, material[role], dict(compression_settings=mode, srgb=role == 'tex',
                                              flip_green_channel=role == 'normal_tex')


def verify_textures(scene):
    checked = {}
    for key, m in scene['materials'].items():
        slots = list(texture_slots(m))
        if not slots:
            continue
        inst = lib.load_asset(ROOT+'/Paint/MI_'+key)
        for param, name, settings in slots:
            tex = mel.get_material_instance_texture_parameter_value(inst, param)
            require(tex, 'Missing texture '+key+' '+param)
            for prop, value in settings.items():
                require(tex.get_editor_property(prop) == value, 'Texture setup '+name+' '+prop)
            checked[name] = param
    return checked


def read_assets(folder, scene):
    def task(file,dest):
        return props(ue.AssetImportTask(), automated=True, save=True, replace_existing=False,
                     filename=str(folder/file),destination_path=ROOT+dest)
    static=task('assembly.fbx','/Mesh')
    if len(scene['parts'])==1:
        # UE names a single FBX mesh after the file unless given a destination name.
        props(static,destination_name=scene['parts'][0]['name'])
    ui=props(ue.FbxImportUI(),import_materials=False,import_textures=False,import_mesh=True,
             import_as_skeletal=False,automated_import_should_detect_type=False,
             mesh_type_to_import=ue.FBXImportType.FBXIT_STATIC_MESH)
    settings=ui.get_editor_property('static_mesh_import_data')
    props(settings, combine_meshes=False,convert_scene=False,auto_generate_collision=False,
          generate_lightmap_u_vs=False,normal_import_method=ue.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
    if scene['lighting'].get('vertex'):
        props(settings,vertex_color_import_option=ue.VertexColorImportOption.REPLACE)
    props(static,options=ui)
    settings_by_file = {file: settings for m in scene['materials'].values()
                        for _, file, settings in texture_slots(m)}
    images = {file: task(file, '/Map') for file in settings_by_file}
    for image in scene['lighting'].get('environments',{}).values():
        images[image]=task(image,'/Map')
    tools.import_asset_tasks([static]+list(images.values()))
    objects={}
    for path in static.get_editor_property('imported_object_paths'):
        mesh=lib.load_asset(path.split(".")[0])
        if isinstance(mesh,ue.StaticMesh):
            name=re.search('SM_[0-9]+_[A-Za-z0-9_]+',mesh.get_name())
            require(name,'Unexpected mesh name '+path)
            objects[name.group()]=mesh
    textures={}
    for name,t in images.items():
        textures[name]=lib.load_asset(t.get_editor_property('imported_object_paths')[0].split('.')[0])
        props(textures[name], never_stream=True, **settings_by_file.get(name, {}))
        require(lib.save_loaded_asset(textures[name],False),'Map save failed')
    return objects,textures


def slots(mesh):
    result=[]
    for s in mesh.get_editor_property('static_materials'):
        name=str(s.get_editor_property('imported_material_slot_name'))
        if not name.startswith('V2U_'):
            name=str(s.get_editor_property('material_slot_name'))
        result.append(name)
    return result




def master(name, image=None, glass=False, unlit=False, vertex=None, environment=None, cutout=False, normals=None, roughness=None, screen=None):
    base=tools.create_asset('M_'+name,ROOT+'/Paint',ue.Material,ue.MaterialFactoryNew())
    props(base,two_sided=True)
    if cutout:
        require(image,'Cutouts require a texture with an alpha channel')
        props(base,blend_mode=ue.BlendMode.BLEND_MASKED,opacity_mask_clip_value=.4)
    if glass:
        props(base,blend_mode=ue.BlendMode.BLEND_TRANSLUCENT)
    if unlit:
        props(base,shading_model=ue.MaterialShadingModel.MSM_UNLIT)
    def node(kind,x,y,**kw):
        return props(mel.create_material_expression(base,getattr(ue,"MaterialExpression"+kind),x,y),**kw)
    def wire(value,target):
        require(mel.connect_material_property(value,"",getattr(ue.MaterialProperty,"MP_"+target)),target)
    def mult(a,b,x,y):
        t=node('Multiply',x,y)
        for val,key in ((a,'A'),(b,'B')):
            require(mel.connect_material_expressions(val,"",t,key),'Multiply '+key)
        return t
    def scalar(name,x,y,value=0.):
        return node('ScalarParameter',x,y,parameter_name=name,default_value=value)
    color=node('VectorParameter',-1050,-200,parameter_name='Color',
               default_value=ue.LinearColor(.5,.5,.5,1.))
    if image:
        sample=node('TextureSampleParameter2D',-1050,0,parameter_name='Map',texture=image)
        if screen:
            from ue_screen import connect_uv
            connect_uv(node, sample, screen)
        if cutout:
            require(mel.connect_material_property(sample,'A',ue.MaterialProperty.MP_OPACITY_MASK),'Cutout alpha')
        color=mult(color,sample,-680,-200)
    if not unlit:
        wire(color,'BASE_COLOR')
        if not glass:
            if normals:
                sample_n=node('TextureSampleParameter2D',-1030,-610,parameter_name='NormalMap',
                              texture=normals,sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_NORMAL)
                wire(sample_n,'NORMAL')
            if roughness:
                sample_r=node('TextureSampleParameter2D',-1030,-880,parameter_name='RoughMap',
                              texture=roughness,sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_MASKS)
                require(mel.connect_material_property(sample_r,'R',ue.MaterialProperty.MP_ROUGHNESS),'Roughness map')
            else:
                wire(scalar('Rough',-430,-20,.5),'ROUGHNESS')
            wire(scalar('Metal',-430,150),'METALLIC')
    if glass:
        wire(scalar('Alpha',-390,550,.14),'OPACITY')
    glow=scalar('Glow',-610,340)
    if vertex and not glass and not unlit:
        radiance=node('VertexColor',-1130,630)
        factor=scalar('Transfer',-1130,824,vertex.get('scale',3.))
        static=mult(radiance,factor,-861,621)
        curve=node('Custom',-685,624,output_type=ue.CustomMaterialOutputType.CMOT_FLOAT3,
                   inputs=[props(ue.CustomInput(),input_name='LightValue'),props(ue.CustomInput(),input_name='Curve')],
                   code='return 0.425 * pow(max(LightValue.rgb / 0.425, 0.0), Curve);')
        require(mel.connect_material_expressions(static,'',curve,'LightValue'),'Lit input')
        require(mel.connect_material_expressions(scalar('Response',-862,864,1.),'',curve,'Curve'),'Light response')
        combined=node('Add',-522,541)
        require(mel.connect_material_expressions(curve,'',combined,'A'),'Static lighting')
        require(mel.connect_material_expressions(glow,'',combined,'B'),'Extra emission')
        glow=combined
    emitted=mult(color,glow,-270,320)
    if environment and not unlit:
        direction=node('ReflectionVectorWS',-1330,1020)
        uv=node('Custom',-1170,1020,output_type=ue.CustomMaterialOutputType.CMOT_FLOAT2,
                inputs=[props(ue.CustomInput(),input_name='D')],
                code='return float2(0.5+atan2(D.y,D.x)*0.15915494,acos(clamp(D.z,-1.0,1.0))*0.31830989);')
        require(mel.connect_material_expressions(direction,'',uv,'D'),'Reflected direction')
        probe=node('TextureSampleParameter2D',-865,1010,parameter_name='Environment',texture=environment)
        require(mel.connect_material_expressions(uv,'',probe,'UVs'),'Environment UV')
        gain=scalar('Gloss',-625,1360)
        reflection=mult(probe,gain,-445,966)
        add=node('Add',-128,762)
        require(mel.connect_material_expressions(emitted,'',add,'A'),'Surface output')
        require(mel.connect_material_expressions(reflection,'',add,'B'),'Gloss output')
        emitted=add
    wire(emitted,'EMISSIVE_COLOR')
    mel.layout_material_expressions(base)
    mel.recompile_material(base)
    require(lib.save_loaded_asset(base,False),'Master save failed')
    return base


def paints(scene,textures):
    bases,instances={},{}
    light=scene.get('lighting',{})
    envs=light.get('environments',{})
    default_env=next((textures[t] for t in envs.values()),None)
    for k,m in scene['materials'].items():
        opts=light.get('paint',{}).get(m['label'],{})
        kind=m['kind']
        glass=kind=='glass' or m['alpha']<.999
        unlit=kind in ('sky','unlit')
        typ=('Thin' if glass else 'Sky' if unlit else 'Cutout' if kind=='cutout' else 'Surface')+('Map' if m['tex'] else '')
        texture=textures.get(m['tex'])
        normals = textures.get(m.get('normal_tex'))
        roughness = textures.get(m.get('rough_tex'))
        typ += ('Normal' if normals else '') + ('Roughness' if roughness else '')
        if 'screen' in m:
            typ='Display_'+k
        if typ not in bases:
            bases[typ]=master(typ,texture,glass,unlit,light.get('vertex'),default_env,kind=='cutout',normals,roughness,m.get('screen'))
        inst=tools.create_asset('MI_'+k,ROOT+'/Paint',ue.MaterialInstanceConstant,
                                ue.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(inst,bases[typ])
        col=ue.LinearColor(*opts.get('rgb',m['rgb']),1.)
        mel.set_material_instance_vector_parameter_value(inst,'Color',col)
        actual=mel.get_material_instance_vector_parameter_value(inst,'Color')
        require(max(abs(getattr(actual,key)-getattr(col,key)) for key in 'rgb')<.0002,'Color readback '+k)
        bounce=opts.get('bounce',light.get('bounce',.16))
        if light.get('vertex') and not glass:
            bounce=0
        glow=opts.get('emit',m['emit'])+(0 if unlit else bounce*(.5 if glass else 1))
        for param,value in (('Glow',glow),('Rough',m['rough']),('Metal',m['metal']),('Alpha',m['alpha'])):
            if param=='Rough' and roughness:
                continue
            if param=='Glow' or (param=='Alpha' and glass) or (param in ('Metal','Rough') and not (glass or unlit)):
                mel.set_material_instance_scalar_parameter_value(inst,param,opts.get(param.lower(),value))
        if light.get('vertex') and not glass and not unlit and 'transfer' in opts:
            mel.set_material_instance_scalar_parameter_value(inst,'Transfer',opts['transfer'])
        if light.get('vertex') and not glass and not unlit and 'response' in opts:
            mel.set_material_instance_scalar_parameter_value(inst,'Response',opts['response'])
        if default_env and not unlit:
            env_name=opts.get('environment')
            gloss=opts.get('gloss',0.)
            mel.set_material_instance_scalar_parameter_value(inst,'Gloss',gloss)
            if env_name:
                mel.set_material_instance_texture_parameter_value(inst,'Environment',textures[envs[env_name]])
        for param, file, _ in texture_slots(m):
            mel.set_material_instance_texture_parameter_value(inst, param, textures[file])
            require(mel.get_material_instance_texture_parameter_value(inst, param) == textures[file],
                    'Texture binding '+k+' '+param)
        mel.update_material_instance(inst)
        require(lib.save_loaded_asset(inst,False),'Failed to save '+k)
        instances[k]=inst
    return instances


def illuminate(light,cinematic=False):
    p=vec(light['p'])
    rot=ue.MathLibrary.find_look_at_rotation(p,vec(light['aim'])) if 'aim' in light else ue.Rotator()
    cls,comp={'rect':(ue.RectLight,ue.RectLightComponent),'point':(ue.PointLight,ue.PointLightComponent),
              'sun':(ue.DirectionalLight,ue.DirectionalLightComponent)}[light['type']]
    a=actors.spawn_actor_from_class(cls,p,rot)
    a.set_actor_label(light['name'])
    c=a.get_component_by_class(comp)
    c.set_mobility(ue.ComponentMobility.MOVABLE)
    if light['type']!='sun':
        props(c,intensity_units=ue.LightUnits.CANDELAS)
        c.set_attenuation_radius(100*light.get('range',6.0))
        if light['type']=='rect':
            c.set_source_width(100*light['size'][0])
            c.set_source_height(100*light['size'][1])
        else:
            c.set_source_radius(100*light.get('radius',.1))
    if light['type']=='sun' and 'angle_deg' in light:
        c.set_light_source_angle(light['angle_deg'])
    c.set_light_color(tint(light.get('color','FFFFFF')))
    c.set_intensity(light['power'])
    if 'indirect' in light:
        props(c,indirect_lighting_intensity=light['indirect'])
    c.set_cast_shadows(light.get('shadow',True))
    if cinematic and light.get('shadow',True):
        props(c,contact_shadow_length=.025,shadow_bias=.31)
    if 'spec' in light:
        props(c,specular_scale=light['spec'])
    return a


def pose(cam,i):
    p,r,f=cam['motion'][i]
    _,down,front=zip(*r)
    return vec(p),ue.MathLibrary.make_rot_from_xz(vec(front,1.),vec(down,-1.))


def angle(row):
    return 2*math.degrees(math.atan(480./row[2]))


def part_location(part,i):
    return vec([p+d for p,d in zip(part['p'],part['translation'][i])])


def animate_parts(scene,actors_by_name):
    moving=[p for p in scene['parts'] if 'translation' in p]
    if not moving:
        return
    seq=lib.load_asset(ROOT+'/LS_Shot')
    for part in moving:
        binding=seq.add_possessable(actors_by_name[part['name']])
        binding.set_name(part['name'])
        section=binding.add_track(ue.MovieScene3DTransformTrack).add_section()
        section.set_range(0,len(part['translation']))
        channels=section.get_channels_by_type(ue.MovieSceneScriptingDoubleChannel)
        for channel,value in zip(channels[3:9],(0.,0.,90.,1.,1.,1.)):
            channel.set_default(value)
        for i in range(len(part['translation'])):
            p=part_location(part,i)
            for channel,v in zip(channels[:3],(p.x,p.y,p.z)):
                channel.add_key(ue.FrameNumber(i),v,interpolation=ue.MovieSceneKeyInterpolation.LINEAR)
    require(lib.save_loaded_asset(seq,False),'Part animation save failed')


def check_translations(seq,parts):
    counts={}
    for part in parts:
        if 'translation' not in part:
            continue
        match=[b for b in seq.get_bindings() if b.get_name()==part['name']]
        require(len(match)==1,'Missing animated assembly '+part['name'])
        section=match[0].get_tracks()[0].get_sections()[0]
        channels=section.get_channels_by_type(ue.MovieSceneScriptingDoubleChannel)
        count=len(part['translation'])
        for key,channel in zip('xyz',channels[:3]):
            keys=channel.get_keys()
            require(len(keys)==count and all(abs(k.get_value()-getattr(part_location(part,i),key))<.01
                    and k.get_time().frame_number.value==i for i,k in enumerate(keys)), 'Part translation readback')
        counts[part['name']]=count
    return counts


def create_scene(scene,objects,textures):
    paints_by_key=paints(scene,textures)
    light=scene.get('lighting',{})
    part_actors={}
    for part in scene['parts']:
        mesh=objects[part['name']]
        slotlist=slots(mesh)
        require(set(slotlist)==set(part['slots']),'Material slots differ for '+part['name']+str(slotlist))
        actor=actors.spawn_actor_from_class(ue.StaticMeshActor,vec(part['p']),ue.Rotator(yaw=90))
        actor.set_actor_label(part['name'])
        part_actors[part.get('part',part['name'])]=actor
        c=actor.get_component_by_class(ue.StaticMeshComponent)
        c.set_mobility(ue.ComponentMobility.MOVABLE)
        c.set_static_mesh(mesh)
        if all(scene['materials'][slot]['kind'] in ('glass','sky','unlit') for slot in slotlist):
            c.set_cast_shadow(False)
        for i,slot in enumerate(slotlist):
            paint=paints_by_key[slot]
            alpha=light.get('pane_opacity',{}).get(part.get('part',part['name']))
            if alpha is not None:
                require(len(slotlist)==1 and scene['materials'][slot]['kind']=='glass','Expected a single pane')
                glass=tools.create_asset('MI_Glass_'+part['name'],ROOT+'/Paint',ue.MaterialInstanceConstant,
                                         ue.MaterialInstanceConstantFactoryNew())
                mel.set_material_instance_parent(glass,paint)
                mel.set_material_instance_scalar_parameter_value(glass,'Alpha',alpha)
                mel.update_material_instance(glass)
                require(lib.save_loaded_asset(glass,False),'Pane save failed')
                paint=glass
            c.set_material(i,paint)
    for L in light.get('lights',[]):
        if light.get('vertex'):
            L=dict(L,power=L['power']*L.get('dynamic',light['vertex'].get('dynamic',.12)),
                   shadow=L.get('dynamic_shadow',False))
            if not L['power']:
                continue
        illuminate(L,light.get('cinematic',False))
    if light.get('haze'):
        haze=light['haze']
        air=actors.spawn_actor_from_class(ue.ExponentialHeightFog,ue.Vector(0,0,100*haze.get('height_m',0.)))
        air.set_actor_label('AerialPerspective')
        fog=air.get_component_by_class(ue.ExponentialHeightFogComponent)
        fog.set_fog_density(haze['density'])
        fog.set_start_distance(haze.get('start_m',0.)*100)
        fog.set_fog_height_falloff(haze.get('falloff',.2))
        fog.set_fog_inscattering_color(tint(haze.get('color','A4BBCC')))
        fog.set_fog_max_opacity(haze.get('max_opacity',1.))
        fog.set_fog_cutoff_distance(haze.get('cutoff_m',0.)*100)
    pp=props(actors.spawn_actor_from_class(ue.PostProcessVolume,ue.Vector()),unbound=True)
    pp.set_actor_label('ShotLighting')
    settings=pp.get_editor_property('settings')
    for key,value in dict(auto_exposure_method=ue.AutoExposureMethod.AEM_MANUAL,
                          auto_exposure_apply_physical_camera_exposure=False,auto_exposure_bias=light.get('ev',0.),
                          motion_blur_amount=light.get('motion_blur',0.),vignette_intensity=light.get('vignette',.14),bloom_intensity=light.get('bloom',.17),
                          ambient_occlusion_intensity=light.get('ao',.63),ambient_occlusion_radius=24.).items():
        props(settings,**{'override_'+key:True,key:value})
    if light.get('cinematic'):
        film=dict(white_temp=light.get('white_temp',6500.),lumen_scene_lighting_quality=2.,
                  lumen_scene_detail=2.,lumen_final_gather_quality=2.,lumen_reflection_quality=2.,
                  lumen_front_layer_translucency_reflections=True,lumen_max_roughness_to_trace_reflections=.55,
                  film_slope=light.get("film_slope",.80),film_toe=light.get("film_toe",.46),film_shoulder=light.get("film_shoulder",.265))
        for key,value in film.items():
            props(settings,**{'override_'+key:True,key:value})
    if light.get('cinematic') or 'lens_flare_intensity' in light:
        props(settings,override_lens_flare_intensity=True,
              lens_flare_intensity=float(light.get('lens_flare_intensity', .03)))
    if light.get('white_temp_keys'):
        props(settings,override_white_temp=True,white_temp=float(light['white_temp_keys'][0]))
    props(pp,settings=settings)
    cam=scene['camera']
    camera=actors.spawn_actor_from_class(ue.CameraActor,*pose(cam,0))
    camera.set_actor_label('ShotCamera')
    lens=camera.get_component_by_class(ue.CameraComponent)
    lens.set_field_of_view(angle(cam['motion'][0]))
    lens.set_aspect_ratio(cam['width']/cam['height'])
    make_sequence(tools,ROOT,camera,dict(eyes=[m[0] for m in cam['motion']],rotations=[m[1] for m in cam['motion']],
                                         fps=cam['fps'],fovs=list(map(angle,cam['motion']))))
    labelled={a.get_actor_label():a for a in part_actors.values()}
    animate_parts(scene,labelled)
    if any('screen' in m for m in scene['materials'].values()):
        from ue_screen import add_tracks
        seq=lib.load_asset(ROOT+'/LS_Shot')
        add_tracks(seq,scene,labelled)
        require(lib.save_loaded_asset(seq,False),'Screen animation save failed')
    if light.get('planes'):
        from ue_reflection import add_probes
        seq=lib.load_asset(ROOT+'/LS_Shot')
        def track(actor,component,plane):
            probe_track(seq,actor,component,plane,cam)
        add_probes(ROOT,cam,light['planes'],scene,paints_by_key,actors,angle,track,part_actors)
        require(lib.save_loaded_asset(seq,False),'Reflection sequence')
    curves = [('AutoExposureBias', light.get('exposure')), ('WhiteTemp', light.get('white_temp_keys'))]
    if any(keys for _, keys in curves):
        seq=lib.load_asset(ROOT+'/LS_Shot')
        binding=seq.add_possessable(pp)
        for field, keys in curves:
            if not keys:
                continue
            track=binding.add_track(ue.MovieSceneFloatTrack)
            track.set_property_name_and_path(field,'Settings.'+field)
            section=track.add_section()
            section.set_range(0,len(cam['motion']))
            channel=section.get_channels_by_type(ue.MovieSceneScriptingFloatChannel)[0]
            for i, value in enumerate(keys):
                channel.add_key(ue.FrameNumber(i),float(value),interpolation=ue.MovieSceneKeyInterpolation.LINEAR)
        require(lib.save_loaded_asset(seq,False),'Lighting keys save failed')
    actors.set_selected_level_actors([])
    editor.set_level_viewport_camera_info(*pose(cam,0))
    require(levels.save_current_level(),'Scene save failed')




def grab(world,cam,indices,out,light,by_name,parts):
    from ue_reflection import prepare, refresh
    probes=prepare(light.get('planes',[]),by_name)
    out.mkdir()
    ue.AutomationLibrary.finish_loading_before_screenshot()
    target=ue.RenderingLibrary.create_render_target2d(world,cam['width'],cam['height'],ue.TextureRenderTargetFormat.RTF_RGBA8)
    props(target,target_gamma=2.2)
    check_target(target,cam['width'],cam['height'])
    actor=actors.spawn_actor_from_class(ue.SceneCapture2D,*pose(cam,indices[0]))
    try:
        c=props(actor.get_component_by_class(ue.SceneCaptureComponent2D),capture_every_frame=False,
                capture_on_movement=False,always_persist_rendering_state=True,capture_source=ue.SceneCaptureSource.SCS_FINAL_COLOR_LDR,texture_target=target)
        previous=None
        for i in indices:
            for part in parts:
                if 'translation' in part:
                    obj=by_name[part['name']]
                    target_position=part_location(part,i)
                    obj.set_actor_location(target_position,False,True)
                    require((obj.get_actor_location()-target_position).length()<.01, 'Preview position '+part['name'])
            actor.set_actor_location_and_rotation(*pose(cam,i),False,True)
            props(c,fov_angle=angle(cam['motion'][i]))
            if light.get('exposure') or light.get('white_temp_keys'):
                volume=by_name['ShotLighting']
                settings=volume.get_editor_property('settings')
                if light.get('exposure'):
                    props(settings,auto_exposure_bias=light['exposure'][i])
                if light.get('white_temp_keys'):
                    props(settings,white_temp=float(light['white_temp_keys'][i]))
                props(c,post_process_settings=settings,post_process_blend_weight=1.)
                props(volume,settings=settings)
            refresh(probes,i,previous,cam['motion'],angle)
            previous=i
            c.capture_scene()
            name=f'{i:04}.png'
            ue.RenderingLibrary.export_render_target(world,target,str(out),name)
            require((out/name).is_file(),name)
            check_png(out/name,cam['width'],cam['height'])
    finally:
        actors.destroy_actor(actor)
        ue.RenderingLibrary.release_render_target2d(target)


def verify_and_render(job,scene,out):
    require(levels.load_level(MAP),'Map reload failed')
    world=editor.get_editor_world()
    require(world.get_path_name().split('.')[0]==MAP,'Unexpected world')
    all_actors={a.get_actor_label():a for a in actors.get_all_level_actors()}
    ue.AutomationLibrary.finish_loading_before_screenshot()
    records=[]
    for p in scene['parts']:
        a=all_actors[p['name']]
        c=a.get_component_by_class(ue.StaticMeshComponent)
        m=c.get_editor_property('static_mesh')
        require(p['name'] in m.get_name(),p['name'])
        for i,key in enumerate(slots(m)):
            alpha=scene['lighting'].get('pane_opacity',{}).get(p.get('part',p['name']))
            if alpha is None:
                require(c.get_material(i).get_name()=='MI_'+key,'Material binding '+str(key))
            else:
                m=c.get_material(i)
                require(m.get_name()=='MI_Glass_'+p['name'] and m.get_editor_property('parent').get_name()=='MI_'+key
                        and abs(mel.get_material_instance_scalar_parameter_value(m,'Alpha')-alpha)<.0001,
                        'Pane reload mismatch '+p['name'])
        center,half=a.get_actor_bounds(False)
        dp=(center-vec(p['p'])).length()
        ds=(half*2.-vec(p['size'])).length()
        records.append([p['name'],dp,ds])
    (out/'bounds.json').write_text(json.dumps(records),encoding='utf8')
    require(max(max(r[1:]) for r in records)<.5,'Geometry units or axes mismatch, see bounds.json')
    sequence=lib.load_asset(ROOT+'/LS_Shot')
    cam=scene['camera']
    require(sequence.get_playback_end()==len(cam['motion']) and
            sequence.find_tracks_by_type(ue.MovieSceneCameraCutTrack) and 'ShotCamera' in all_actors,'Shot binding')
    zoom=[track for binding in sequence.get_bindings() for track in binding.get_tracks()
          if isinstance(track,ue.MovieSceneFloatTrack) and str(track.get_property_name())=='FieldOfView']
    values=zoom[0].get_sections()[0].get_channels_by_type(ue.MovieSceneScriptingFloatChannel)[0].get_keys()
    require(len(values)==len(cam['motion']) and
            all(abs(key.get_value()-angle(row))<.001 for key,row in zip(values,cam['motion'])),'Lens readback')
    for field, name, tolerance in [('AutoExposureBias','exposure',.0001),('WhiteTemp','white_temp_keys',.005)]:
        expected=scene['lighting'].get(name)
        if not expected or (job['reuse'] and name == 'exposure'):
            continue
        tracks=[t for binding in sequence.get_bindings() for t in binding.get_tracks()
                if isinstance(t,ue.MovieSceneFloatTrack) and str(t.get_property_name())==field]
        require(len(tracks)==1,field+' binding missing or ambiguous')
        keys=tracks[0].get_sections()[0].get_channels_by_type(ue.MovieSceneScriptingFloatChannel)[0].get_keys()
        require(len(keys)==len(cam['motion']) and all(abs(key.get_value()-value)<tolerance
                for key,value in zip(keys,expected)),field+' readback failed')
    flare = None
    if scene['lighting'].get('cinematic') or 'lens_flare_intensity' in scene['lighting']:
        saved = all_actors['ShotLighting'].get_editor_property('settings')
        flare = float(saved.get_editor_property('lens_flare_intensity'))
        require(saved.get_editor_property('override_lens_flare_intensity') and
                abs(flare - scene['lighting'].get('lens_flare_intensity', .03)) < .0001,
                'Lens flare readback failed')
    checked_textures = verify_textures(scene)
    counts=check_translations(sequence,scene['parts'])
    if job['frames']:
        grab(world,cam,job['frames'],out/'ue',scene['lighting'],all_actors,scene['parts'])
    info=dict(checked_textures=checked_textures,translation_keys=counts,engine=ue.SystemLibrary.get_engine_version(),map=MAP,sequence=ROOT+'/LS_Shot',
              pane_instances=len(scene['lighting'].get('pane_opacity',{})),lumen_project=job.get('lumen',False),reloaded=True,checked_meshes=len(records),materials=len(scene['materials']),lens_keys=len(values),
              frames=job['frames'], static_diffuse=bool(scene['lighting'].get('vertex')),
              bloom=scene['lighting'].get('bloom',.17),lens_flare_intensity=flare,
              planes=len(scene['lighting'].get('planes',[])),size=[cam['width'],cam['height']],
              saved_white_temp_keys=len(scene['lighting'].get('white_temp_keys',[])),
              saved_exposure_keys=len(scene['lighting'].get('exposure',[])) if not job['reuse'] else None)
    if any('screen' in m for m in scene['materials'].values()):
        from ue_screen import verify
        info['screens']=verify(sequence,scene,all_actors)
    (out/'ue.json').write_text(json.dumps(info,indent=2),encoding='utf8')




def probe_track(seq,actor,component,plane,cam):
    from ue_reflection import reflected
    binding=seq.add_possessable(actor)
    lens=seq.add_possessable(component)
    lens.set_parent(binding)
    transform=binding.add_track(ue.MovieScene3DTransformTrack).add_section()
    focal=lens.add_track(ue.MovieSceneFloatTrack)
    focal.set_property_name_and_path('FOVAngle','FOVAngle')
    section=focal.add_section()
    for sec in (transform,section):
        sec.set_range(0,len(cam['motion']))
    channels=transform.get_channels_by_type(ue.MovieSceneScriptingDoubleChannel)
    zoom=section.get_channels_by_type(ue.MovieSceneScriptingFloatChannel)[0]
    previous=None
    for i,row in enumerate(cam['motion']):
        pos,rot=reflected(row,plane)
        values=[pos.x,pos.y,pos.z,rot.roll,rot.pitch,rot.yaw]
        if previous:
            for k in (3,4,5):
                values[k]+=360*round((previous[k]-values[k])/360)
        for channel,value in zip(channels,values):
            channel.add_key(ue.FrameNumber(i),value,interpolation=ue.MovieSceneKeyInterpolation.LINEAR)
        zoom.add_key(ue.FrameNumber(i),angle(row),interpolation=ue.MovieSceneKeyInterpolation.LINEAR)
        previous=values
    for ch in channels[6:9]:
        ch.set_default(1.)


def main(job):
    out=Path(job['out'])
    project=Path(ue.Paths.convert_relative_path_to_full(ue.Paths.get_project_file_path())).resolve()
    require(project==Path(job['project']).resolve(),'Unexpected UE project')
    scene=job['scene']
    if not job['reuse']:
        require(not (project.parent/'Content'/'Take').exists() and not lib.does_directory_exist(ROOT),'Packages in use')
        require(levels.new_level(MAP),'Cannot create map')
        objects,textures=read_assets(Path(job['bundle']),scene)
        dbg={name:[slots(mesh),str(mesh.get_bounding_box())] for name,mesh in objects.items()}
        (out/'mesh.json').write_text(json.dumps(dbg,indent=2),encoding='utf8')
        create_scene(scene,objects,textures)
    verify_and_render(job,scene,out)


if __name__=='__main__':
    request=json.loads(Path(os.environ['V2U_JOB']).read_text(encoding='utf8'))
    try:
        main(request)
    except Exception:
        (Path(request['out'])/'exception.txt').write_text(traceback.format_exc(),encoding='utf8')
        raise
