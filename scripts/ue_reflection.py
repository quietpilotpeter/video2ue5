"""Planar probes for authored flat reflective surfaces. Run in UE editor Python only."""
import unreal as ue
from ue_scene import vec, require, check_target

mel=ue.MaterialEditingLibrary
lib=ue.EditorAssetLibrary
tools=ue.AssetToolsHelpers.get_asset_tools()


def target_asset(root, label, w, h):
    factory=ue.TextureRenderTargetFactoryNew()
    target=tools.create_asset('RT_'+label,root+'/Planar',ue.TextureRenderTarget2D,factory)
    target.set_editor_property('size_x',w)
    target.set_editor_property('size_y',h)
    target.set_editor_property('render_target_format',ue.TextureRenderTargetFormat.RTF_RGBA16F)
    target.set_editor_property('clear_color',ue.LinearColor(0.,0.,0.,1.))
    check_target(target,w,h)
    require(lib.save_loaded_asset(target,False),'Probe target save failed')
    return target


def mirror_master(root,target,thin=False):
    base=tools.create_asset('M_PlaneThin' if thin else 'M_Plane',root+'/Planar',ue.Material,ue.MaterialFactoryNew())
    base.set_editor_property('two_sided',True)
    if thin:
        base.set_editor_property('blend_mode',ue.BlendMode.BLEND_TRANSLUCENT)
    base.set_editor_property('shading_model',ue.MaterialShadingModel.MSM_UNLIT)
    def node(kind,x,y,**params):
        ob=mel.create_material_expression(base,getattr(ue,'MaterialExpression'+kind),x,y)
        for k,v in params.items():
            ob.set_editor_property(k,v)
        return ob
    def connect(a,b,pin,output=''):
        require(mel.connect_material_expressions(a,output,b,pin),'Wire '+pin)
    screen=node('ScreenPosition',-1300,0)
    axes=node('Constant2Vector',-1300,190,r=-1.,g=1.)
    flip=node('Multiply',-1080,0)
    connect(screen,flip,'A')
    connect(axes,flip,'B')
    shift=node('Constant2Vector',-1050,190,r=1.,g=0.)
    uv=node('Add',-860,0)
    connect(flip,uv,'A')
    connect(shift,uv,'B')
    if thin:
        # Optional warping from the two horizontal components of the surface normal.
        normal=node('PixelNormalWS',-1420,420)
        mask=node('ComponentMask',-1230,420,r=True,g=True,b=False,a=False)
        connect(normal,mask,'')
        k=node('ScalarParameter',-1220,660,parameter_name='Ripple',default_value=0.)
        delta=node('Multiply',-910,445)
        connect(mask,delta,'A')
        connect(k,delta,'B')
        source=uv
        uv=node('Add',-760,267)
        connect(source,uv,'A')
        connect(delta,uv,'B')
        alpha=node('ScalarParameter',-315,680,parameter_name='Coverage',default_value=.15)
        require(mel.connect_material_property(alpha,'',ue.MaterialProperty.MP_OPACITY),'Reflectance mask')
    # Resolve a small disk in the planar capture, independent of display resolution.
    tex=node('TextureObjectParameter',-830,0,parameter_name='Reflection',texture=target,
             sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    spread=node('VectorParameter',-830,121,parameter_name='Spread',
                default_value=ue.LinearColor(0.,0.,0.,0.))
    shader="""
float2 Q = clamp(Coord, .0002, .9998);
float3 rgb = Texture2DSampleLevel(Planar, PlanarSampler, Q, 0).rgb;
if (max(Radius.x, Radius.y) > 0) {
    float3 sum = rgb * 2.;
    [unroll] for (int j=0; j<16; ++j) {
        float angle = (float)j * 2.39996323;
        float2 offset = float2(cos(angle), sin(angle)) * sqrt((j+.5)/16.) * Radius.xy;
        sum += Texture2DSampleLevel(Planar, PlanarSampler, clamp(Q + offset, .0002, .9998), 0).rgb;
    }
    rgb = sum / 18.;
}
return rgb;
"""
    def inlet(k):
        value=ue.CustomInput()
        value.set_editor_property('input_name',k)
        return value
    sample=node('Custom',-565,0,output_type=ue.CustomMaterialOutputType.CMOT_FLOAT3,
                inputs=[inlet(k) for k in ('Planar','Coord','Radius')],
                code=shader)
    connect(tex,sample,'Planar')
    connect(uv,sample,'Coord')
    connect(spread,sample,'Radius')
    tint=node('VectorParameter',-405,-190,parameter_name='Tint',default_value=ue.LinearColor(1.,1.,1.,1.))
    painted=node('Multiply',-150,0)
    connect(sample,painted,'A')
    connect(tint,painted,'B')
    gain=node('ScalarParameter',-620,340,parameter_name='Gain',default_value=.75)
    color=node('Multiply',-310,40)
    connect(painted,color,'A')
    connect(gain,color,'B')
    require(mel.connect_material_property(color,'',ue.MaterialProperty.MP_EMISSIVE_COLOR),'Probe output')
    mel.recompile_material(base)
    require(lib.save_loaded_asset(base,False),'Mirror save failed')
    return base


def reflected(row,plane):
    p,r,_=row
    u=vec(plane['normal'],1.)
    u=u/u.length()
    origin=vec(plane['p'])
    def bounce(v):
        return v-u*(2.*(u.x*v.x+u.y*v.y+u.z*v.z))
    _,down,forward=zip(*r)
    pos=origin+bounce(vec(p)-origin)
    rot=ue.MathLibrary.make_rot_from_xz(bounce(vec(forward,1.)),bounce(vec(down,-1.)))
    return pos,rot


def add_probes(root,cam,planes,scene,instances,actors,angle,make_track,part_actors):
    bases={}
    for i,plane in enumerate(planes):
        name=f'Plane_{i:03}'
        slot=next(k for k,m in scene['materials'].items() if m['label']==plane['material'])
        width=plane.get('width',1024)
        target=target_asset(root,name,width,round(width*cam['height']/cam['width']))
        thin='opacity' in plane
        if thin not in bases:
            bases[thin]=mirror_master(root,target,thin)
        base=bases[thin]
        inst=instances[slot]
        mel.set_material_instance_parent(inst,base)
        mel.set_material_instance_texture_parameter_value(inst,'Reflection',target)
        mel.set_material_instance_scalar_parameter_value(inst,'Gain',plane.get('gain',.75))
        x,y=plane.get('soften',[0.,0.])
        mel.set_material_instance_vector_parameter_value(inst,'Spread',ue.LinearColor(x,y,0.,0.))
        mel.set_material_instance_vector_parameter_value(inst,'Tint',ue.LinearColor(*plane.get('tint',[1.,1.,1.]),1.))
        if thin:
            mel.set_material_instance_scalar_parameter_value(inst,'Coverage',plane['opacity'])
            mel.set_material_instance_scalar_parameter_value(inst,'Ripple',plane.get('ripple',0.))
        mel.update_material_instance(inst)
        require(mel.get_material_instance_texture_parameter_value(inst,'Reflection')==target,'Probe RT readback')
        require(lib.save_loaded_asset(inst,False),'Probe instance save failed')
        a=actors.spawn_actor_from_class(ue.SceneCapture2D,*reflected(cam['motion'][0],plane))
        a.set_actor_label(name)
        c=a.get_component_by_class(ue.SceneCaptureComponent2D)
        u=vec(plane['normal'],1.)
        u=u/u.length()
        for prop,val in dict(capture_every_frame=True,capture_on_movement=False,texture_target=target,
                             capture_source=ue.SceneCaptureSource.SCS_SCENE_COLOR_HDR,
                             enable_clip_plane=True,clip_plane_normal=u,
                             clip_plane_base=vec(plane['p'])+u*plane.get('offset_cm',.24),
                             fov_angle=angle(cam['motion'][0])).items():
            c.set_editor_property(prop,val)
        if plane.get('omit_parts'):
            hidden=[part_actors[k] for k in plane['omit_parts']]
            for item in hidden:
                c.get_editor_property('hidden_actors').append(item)
            require(len(c.get_editor_property('hidden_actors'))==len(hidden),'Probe filtering')
        make_track(a,c,plane)


def prepare(planes,by_name):
    all_probes=[]
    for i,plane in enumerate(planes):
        actor=by_name[f'Plane_{i:03}']
        c=actor.get_component_by_class(ue.SceneCaptureComponent2D)
        require(c.get_editor_property('enable_clip_plane') and c.get_editor_property('texture_target'),
                'Missing planar probe after reload')
        require(len(c.get_editor_property('hidden_actors'))==len(plane.get('omit_parts',[])),
                'Probe visibility was not saved')
        c.set_editor_property('capture_every_frame',False)
        all_probes.append((plane,actor,c))
    return all_probes


def capture_plan(planes,i,previous):
    """Prime nested views after seeks or re-entry. Emit only the requested output frame."""
    def on(p,t):
        return 'ranges' not in p or any(lo<=t<=hi for lo,hi in p['ranges'])
    active=[k for k,p in enumerate(planes) if on(p,i)]
    if not active:
        return [],()
    # A mirror can see a transparent plane whose texture still belongs to another shot.
    # Keep the current active set while replaying a bounded amount of probe history.
    if len(active)>1 and (previous!=i-1 or any(not on(planes[k],i-1) for k in active)):
        return active,(max(0,i-2),max(0,i-1),i)
    return active,(i,)


def refresh(probes,i,previous,motion,angle):
    active,steps=capture_plan([p for p,_,_ in probes],i,previous)
    for t in steps:
        row=motion[t]
        fov=angle(row)
        for k in active:
            plane,a,c=probes[k]
            a.set_actor_location_and_rotation(*reflected(row,plane),False,True)
            c.set_editor_property('fov_angle',fov)
            c.capture_scene()
