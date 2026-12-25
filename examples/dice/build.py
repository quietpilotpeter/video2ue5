"""Create an editable Cycles macro study in a fresh directory. Run in Blender background mode."""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shell import shell

# Approximate transmission colours for one face. All material inputs are authored.
RESIN = {"Blue":(.00015,.047,.58), "Violet":(.754,.048,.785), "Red":(.99,.002,.016),
         "Plum":(.438,.006,.615), "Green":(.0001,.914,.0003), "Lemon":(1.,.975,.001)}


def material(name, color, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color,1.)
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs['Base Color'].default_value = (*color, 1.)
    bs.inputs['Roughness'].default_value = roughness
    if name != "Paper":
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        grain = nodes.new('ShaderNodeTexNoise')
        grain.location = (-720,-140)
        grain.inputs['Scale'].default_value = 115 if name.startswith('Ivory') else 78
        grain.inputs['Detail'].default_value = 3.
        bump = nodes.new('ShaderNodeBump')
        bump.location = (-400,-140)
        bump.inputs['Distance'].default_value = .000009
        bump.inputs['Strength'].default_value = .57 if name.startswith('Ivory') else .09
        links.new(grain.outputs['Fac'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'],bs.inputs['Normal'])
    if name.startswith('Ivory'):
        speck = nodes.new("ShaderNodeValToRGB")
        speck.location = (-430,440)
        low, mid = speck.color_ramp.elements
        low.position = .206
        low.color = (.028,.019,.011,1.)
        mid.position = .289
        mid.color = (*color,1.)
        high = speck.color_ramp.elements.new(.77)
        high.color = (.82,.79,.73,1.)
        links.new(grain.outputs['Fac'],speck.inputs[0])
        links.new(speck.outputs[0],bs.inputs['Base Color'])
        geo = nodes.new('ShaderNodeNewGeometry')
        geo.location = (50,570)
        back = nodes.new('ShaderNodeEmission')
        back.location = (30,-580)
        back.inputs[0].default_value = (.665,.625,.58,1.)
        back.inputs[1].default_value = .56 if name.endswith('light') else .19
        mix = nodes.new("ShaderNodeMixShader")
        mix.location = (400,100)
        nodes['Material Output'].location = (640,120)
        links.new(geo.outputs['Backfacing'],mix.inputs[0])
        links.new(bs.outputs[0],mix.inputs[1])
        links.new(back.outputs[0],mix.inputs[2])
        links.new(mix.outputs[0],nodes['Material Output'].inputs['Surface'])
    return mat, bs


def resin(name, rgb):
    # A shadow-only transmission approximation lets coloured light reach the paper.
    mat, bs = material(name, rgb, .105 if name in ('Lemon','Green') else .074)
    tree = mat.node_tree
    bs.inputs['Transmission Weight'].default_value = 1.
    bs.inputs['IOR'].default_value = 1.49
    bs.inputs['Coat Weight'].default_value = .15
    bs.inputs['Coat Roughness'].default_value = .067
    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    clear.inputs[0].default_value = (*[.26*c**.235 for c in rgb],1.)
    clear.location = (20,-500)
    path = tree.nodes.new("ShaderNodeLightPath")
    path.location = (50,430)
    mix = tree.nodes.new("ShaderNodeMixShader")
    mix.location = (380,120)
    tree.nodes['Material Output'].location = (630,110)
    tree.links.new(path.outputs["Is Shadow Ray"],mix.inputs[0])
    tree.links.new(bs.outputs[0],mix.inputs[1])
    tree.links.new(clear.outputs[0],mix.inputs[2])
    tree.links.new(mix.outputs[0],tree.nodes["Material Output"].inputs['Surface'])
    return mat


def aim(obj, target):
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()


def studio(scene, edge):
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.92,.95,1.,1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = .092
    def softbox(name, pos, side, strength, color):
        data = bpy.data.lights.new(name,'AREA')
        data.shape = 'DISK'
        data.size = edge*side
        data.energy = strength*edge**2
        if name == 'Sweep':
            data.diffuse_factor = 0.
            data.transmission_factor = 0.
            data.shape = 'RECTANGLE'
            data.size = edge*17
            data.size_y = edge*3.4
        data.color = color
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = Vector(pos)*edge
        aim(obj,(0,edge,edge))
    key = bpy.data.lights.new("Key", "SUN")
    key.energy = 5.09
    key.angle = .145
    key.color = (1.,.98,.99)
    obj = bpy.data.objects.new(key.name,key)
    scene.collection.objects.link(obj)
    obj.location = Vector((5.94,8.2,5.45))*edge
    aim(obj,(0,edge,0))
    softbox('Overhead',(-3.1,2.7,8.),6.,70,(.98,.96,1.))
    softbox('Sweep',(-2.0,13.,3.6),6.,116,(1.,1.,1.))
    softbox('Fill',(2.,-4.,3.),3.,9,(1.,.95,.91))


def build(scene, layout):
    edge = layout['edge_mm_assumed']*.001
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'MILLIMETERS'
    bpy.ops.mesh.primitive_plane_add(size=12.)
    floor = bpy.context.object
    floor.name = 'Paper'
    floor.data.materials.append(material("Paper",(.68,.665,.70),.85)[0])
    # Approximate the diffuse colour seen through the resin on the reverse of the paint.
    enamel = material('Ivory enamel',(.52,.5,.445),.32)[0]
    pale = material('Ivory light',(.60,.58,.54),.32)[0]
    for part in layout["parts"]:
        label = part["name"]
        verts, faces, paint = shell(label,layout['pitch'], edge)
        mesh = bpy.data.meshes.new(label)
        mesh.from_pydata(verts,[],faces)
        if mesh.validate():
            raise ValueError('Invalid mesh '+label)
        mesh.materials.append(resin(label, RESIN[label]))
        mesh.materials.append(pale if label in ('Green', 'Lemon') else enamel)
        mesh.polygons.foreach_set('material_index',paint)
        mesh.polygons.foreach_set('use_smooth',[True]*len(paint))
        mesh.update()
        obj = bpy.data.objects.new(label, mesh)
        scene.collection.objects.link(obj)
        obj.location = Vector((part['x'], part['y'], part['layer']+.5))*edge
        obj.rotation_euler.z = part['yaw']
        if label == "Violet":
            # Small inclusion visible through the front face. Its depth is an estimate.
            bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=.022*edge)
            air = bpy.context.object
            air.name = 'Inclusion'
            air.parent = obj
            air.location = Vector((.153, -.438, .06))*edge
            air.scale = (.86,1.,1.25)
            air.data.flip_normals()
            air.data.polygons.foreach_set("use_smooth",[True]*len(air.data.polygons))
            bubble, glass = material('Air interface',(1.,1.,1.),.025)
            glass.inputs['Transmission Weight'].default_value = 1.
            glass.inputs['IOR'].default_value = 1.49
            air.data.materials.append(bubble)
    studio(scene,edge)
    s = layout['camera']
    target = Vector((0.,0.,edge*s['target']))
    a = s['elevation']
    lens = bpy.data.cameras.new('Match')
    lens.clip_start = .001
    lens.lens = lens.sensor_width*s['focal_px']/layout['frame'][0]
    lens.dof.use_dof = True
    lens.dof.aperture_fstop = 23
    lens.dof.focus_distance = (s['distance']+.35)*edge
    cam = bpy.data.objects.new('Match', lens)
    scene.collection.objects.link(cam)
    cam.location = target+Vector((0,-math.cos(a),math.sin(a)))*edge*s['distance']
    aim(cam,target)
    scene.camera = cam
    other = bpy.data.objects.new("Low angle",lens.copy())
    scene.collection.objects.link(other)
    other.location = Vector((-10.,-17.,3.1))*edge
    other.data.dof.focus_distance = 20.4*edge
    other.data.lens = 135
    aim(other,Vector((.1, .9, 1.))*edge)
    return other


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--layout',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--width',type=int,default=2400)
    ap.add_argument('--samples',type=int,default=64)
    ap.add_argument('--optix',action='store_true')
    ap.add_argument('--side',action='store_true')
    args = ap.parse_args(sys.argv[sys.argv.index('--')+1:])
    if not bpy.app.background or not 96 <= args.width <= 8192 or not 1 <= args.samples <= 4096:
        ap.error('Use background mode with valid resolution and sample count')
    if args.width % 3:
        ap.error("Use a width divisible by 3 for the 3:2 viewer")
    layout = json.loads(args.layout.read_text(encoding='utf-8'))
    folder = args.out.resolve()
    folder.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    other = build(scene,layout)
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = args.width
    scene.render.resolution_y = round(args.width*2/3)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = 'RGB'
    scene.view_settings.view_transform = 'Standard'
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 14
    scene.cycles.transmission_bounces = 12
    scene.cycles.glossy_bounces = 7
    scene.cycles.sample_clamp_indirect = 6
    scene.render.use_stamp = False
    scene.render.filepath = "//match.png"
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'dice.blend'),compress=True)
    if args.optix:
        pref = bpy.context.preferences.addons['cycles'].preferences
        pref.compute_device_type = 'OPTIX'
        pref.refresh_devices()
        for dev in pref.devices:
            dev.use = dev.type == 'OPTIX'
        if not any(d.use for d in pref.devices):
            raise RuntimeError("OptiX unavailable. Retry in a fresh folder without --optix.")
        scene.cycles.device = 'GPU'
    for name,cam in [('match',scene.camera)]+([('side',other)] if args.side else []):
        scene.camera = cam
        scene.render.filepath = str(folder/(name+'.png'))
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
