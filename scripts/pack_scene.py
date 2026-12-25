"""Inside Blender, pack visible meshes into named static assemblies and a local appearance manifest."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re
import sys

import bpy
from mathutils import Vector, Matrix


def key(text):
    raw = re.sub(r'[^A-Za-z0-9_]+', '_', text).strip('_')
    return (raw or "Mesh")[:55]


def export_tex(material, out, textures, channel=None):
    source = material.get("v2u_path")
    if channel:
        source = material.get('v2u_' + channel + '_path')
        if not source:
            return None
    if not source and material.use_nodes:
        nodes = material.node_tree.nodes
        bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and bsdf.inputs["Base Color"].is_linked:
            n = bsdf.inputs["Base Color"].links[0].from_node
            if n.type == 'TEX_IMAGE' and n.image:
                source = bpy.path.abspath(n.image.filepath)
    if not source:
        return None
    source = bpy.path.abspath(source)
    # Each UE texture has one compression mode, even when several roles share a file.
    identity = source, channel
    if identity in textures:
        return textures[identity]
    path = Path(source)
    name = f"T_{len(textures):03}_{key(path.stem)}"
    suffix = path.suffix.lower()
    if suffix not in ('.png','.tga','.jpg','.jpeg','.bmp'):
        raise ValueError(f"Use PNG, TGA, JPEG or BMP for {source}")
    new = out/(name+suffix)
    if path.is_file():
        import shutil
        shutil.copyfile(path, new)
    else:
        image = next((n.image for n in material.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image
                      and bpy.path.abspath(n.image.filepath) == source), None)
        if not image or not image.packed_file:
            raise FileNotFoundError(source)
        new.write_bytes(image.packed_file.data)
    textures[identity] = new.name
    return new.name


def export_material(m, out, textures):
    tex = export_tex(m,out,textures)
    rgb = list(m.get("v2u_rgb", m.diffuse_color[:3]))
    rough, metal = m.roughness, m.metallic
    if "v2u_rgb" not in m and m.use_nodes:
        bs = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs:
            rgb = [1.,1.,1.] if tex else list(bs.inputs["Base Color"].default_value[:3])
            rough = bs.inputs["Roughness"].default_value
            metal = bs.inputs["Metallic"].default_value
    maps = {}
    for channel in ('normal', 'rough'):
        name = export_tex(m, out, textures, channel)
        if name:
            maps[channel + '_tex'] = name
    return dict(**maps, label=m.name, rgb=rgb, rough=rough, metal=metal, tex=tex,
                kind=m.get('v2u_kind','solid'), alpha=m.get('v2u_alpha',1.), emit=m.get('v2u_emit',0.))


def sample_translations(scene, by_part, count, weights):
    """Sample tagged rigid assemblies in world metres, relative to the first pose."""
    moving = {name: group for name,group in by_part.items() if any(o.get('v2u_translate') for o in group)}
    if not moving:
        return {}
    if weights and weights.get("vertex"):
        raise ValueError("Use dynamic lighting for translating objects")
    if count != scene.frame_end-scene.frame_start+1:
        raise ValueError("Part motion must cover the camera range")
    result = {name: [] for name in moving}
    initial = {}
    try:
        for frame in range(scene.frame_start, scene.frame_end+1):
            scene.frame_set(frame)
            dg = bpy.context.evaluated_depsgraph_get()
            for name,group in moving.items():
                common = None
                for obj in group:
                    m = obj.evaluated_get(dg).matrix_world.copy()
                    first = initial.setdefault(obj, m)
                    if any(abs(m[i][j]-first[i][j]) > 1e-5 for i in range(3) for j in range(3)):
                        raise ValueError("Rotation/scale changed in translation-only part "+name)
                    delta = m.translation-first.translation
                    if common is not None and (common-delta).length > .0001:
                        raise ValueError("Split objects with different translations into separate parts: "+name)
                    common = delta
                result[name].append(list(common))
    finally:
        scene.frame_set(scene.frame_start)
    return result


def pack(out, camera, weights=None, bake_python=None, environment_dir=None):
    if not bpy.app.background:
        raise RuntimeError("Run only in a background copy of a saved project")
    out = Path(out).resolve()
    out.mkdir(parents=True,exist_ok=False)
    if weights and weights.get('environments'):
        if not environment_dir:
            raise ValueError('Supply --environment-dir for authored equirectangular probe maps')
        import shutil
        source=Path(environment_dir).resolve(strict=True)
        for name in set(weights['environments'].values()):
            image=(source/name).resolve(strict=True)
            if (not re.fullmatch(r'Env_[A-Za-z0-9_]+[.](png|jpg)',name)
                    or not image.is_file() or image.parent!=source):
                raise ValueError('Expected a local Env_name.png or Env_name.jpg')
            shutil.copyfile(image,out/name)
    scene = bpy.context.scene
    scene.frame_set(scene.frame_start)
    if abs(scene.unit_settings.scale_length-1) > 1e-6:
        raise ValueError("Use metres at unit scale 1")
    by_part = defaultdict(list)
    for ob in list(scene.objects):
        if not ob.hide_render and ob.type in ('MESH','CURVE','FONT','SURFACE') and not ob.get('v2u_skip'):
            name = ob.get("part") or ob.name
            by_part[name].append(ob)
    if not by_part:
        raise ValueError("No exportable geometry")
    translations = sample_translations(scene, by_part, len(camera["motion"]), weights)
    materials, textures, records = {},{},[]
    dg = bpy.context.evaluated_depsgraph_get()
    staged = bpy.data.collections.new("Transfer")
    scene.collection.children.link(staged)
    fallback = bpy.data.materials.new("Matte")
    # Evaluate modifiers once. Avoid altering the original blend file or its hierarchy.
    groups = []
    for index,(label, objects) in enumerate(by_part.items()):
        group = []
        for src in objects:
            ev = src.evaluated_get(dg)
            data = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
            if not data or not data.polygons:
                continue
            if not data.materials:
                data.materials.append(fallback)
            for i, m in enumerate(data.materials):
                if not m:
                    data.materials[i] = m = fallback
                if m not in materials:
                    info = export_material(m,out,textures)
                    newmat = bpy.data.materials.new(f"V2U_{len(materials):04}")
                    materials[m] = (newmat,info)
                data.materials[i] = materials[m][0]
            if data.uv_layers:
                data.uv_layers.active.name = "UVMap"
            else:
                data.uv_layers.new(name="UVMap")
            data.transform(ev.matrix_world)
            if ev.matrix_world.to_3x3().determinant() < 0:
                data.flip_normals()
            ob = bpy.data.objects.new("Temp",data)
            staged.objects.link(ob)
            group.append(ob)
        if group:
            groups.append((f"SM_{index:04}_{key(label)}",label,group))
    bpy.context.view_layer.update()
    all_objects = []
    bpy.ops.object.select_all(action='DESELECT')
    for name,label,group in groups:
        active = group[0]
        if len(group)>1:
            with bpy.context.temp_override(active_object=active, object=active,
                     selected_objects=group, selected_editable_objects=group):
                if 'FINISHED' not in bpy.ops.object.join():
                    raise RuntimeError("Failed to merge "+name)
        active.name = name
        active.data.name = name
        all_objects.append(active)
        records.append(dict(name=active.name, part=label, components=len(group)))
    bpy.context.view_layer.update()
    if weights and weights.get('vertex'):
        if not bake_python:
            raise ValueError('A static diffuse pass needs --bake-python')
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from bake_vertices import bake
        bake(all_objects,{v[0].name:v[1] for v in materials.values()},weights,bake_python)
        bpy.context.view_layer.update()
    for ob,row in zip(all_objects,records):
        box = list(zip(*ob.bound_box))
        c = Vector([(max(a)+min(a))/2 for a in box])
        ob.data.transform(Matrix.Translation(-c))
        row["p"] = list(c)
        if row["part"] in translations:
            row["translation"] = translations[row["part"]]
        row["size"] = [max(a)-min(a) for a in box]
        row["slots"] = [m.name for m in ob.data.materials]
        row["faces"] = len(ob.data.polygons)
        if not all(math.isfinite(v) for v in row["size"]+row["p"]):
            raise ValueError(f"Nonfinite bounds for {row['name']}")
    bpy.ops.object.select_all(action='DESELECT')
    for ob in all_objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = all_objects[0]
    bpy.context.view_layer.update()
    dest = out/"assembly.fbx"
    result = bpy.ops.export_scene.fbx(filepath=str(dest), use_selection=True, object_types={'MESH'},
        colors_type='LINEAR',global_scale=1., apply_unit_scale=True, apply_scale_options='FBX_SCALE_NONE',
        use_space_transform=False, axis_forward='-Y',axis_up='Z', use_mesh_modifiers=False,
        bake_anim=False, mesh_smooth_type='FACE', add_leaf_bones=False, path_mode='STRIP')
    if 'FINISHED' not in result:
        raise RuntimeError("FBX export failed")
    manifest = dict(version=2 if translations else 1, parts=records, materials={v[0].name:v[1] for v in materials.values()},
                    camera=camera, lighting=weights or {})
    (out/"manifest.json").write_text(json.dumps(manifest,indent=1,allow_nan=False),encoding='utf8')
    print("Packed",len(records),"assemblies",len(materials),"paints",len(textures),"images",flush=True)
    return manifest


def read_camera(scene):
    cam = scene.camera
    if not cam or cam.data.type != 'PERSP':
        raise ValueError("An active perspective camera is required")
    render = scene.render
    if (render.pixel_aspect_x!=render.pixel_aspect_y or render.fps_base != 1 or
            cam.data.sensor_fit == 'VERTICAL' or
            (render.resolution_y > render.resolution_x and cam.data.sensor_fit == 'AUTO')):
        raise ValueError("Use square pixels, horizontal sensor fit and an integer FPS")
    motion = []
    for frame in range(scene.frame_start,scene.frame_end+1):
        scene.frame_set(frame)
        obj = cam.evaluated_get(bpy.context.evaluated_depsgraph_get())
        m = obj.matrix_world.copy()
        if abs(obj.data.shift_x)+abs(obj.data.shift_y)>1e-6:
            raise ValueError("Lens shift is not supported")
        basis = m.to_quaternion().to_matrix() @ Matrix.Diagonal((1.,-1.,-1.))
        motion.append([list(m.translation),[list(r) for r in basis],960.*obj.data.lens/obj.data.sensor_width])
    return dict(width=render.resolution_x,height=render.resolution_y,fps=render.fps,motion=motion)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--lights',type=Path)
    parser.add_argument('--bake-python',type=Path)
    parser.add_argument('--environment-dir',type=Path)
    a = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    lighting = json.loads(a.lights.read_text(encoding='utf8')) if a.lights else None
    pack(a.out,read_camera(bpy.context.scene),lighting,a.bake_python,a.environment_dir)
