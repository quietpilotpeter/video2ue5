"""Small Blender authoring helpers for editable grouped FBX scenes. Units are metres."""
import math
from pathlib import Path
import bpy
from mathutils import Vector, Euler

_part = "Architecture"


def group(name):
    """Use one meaningful pivot and FBX per assembly. Original objects remain separate in Blender."""
    global _part
    _part = name
    if name not in bpy.data.collections:
        block = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(block)
    return bpy.data.collections[name]


def color(hex6):
    if not isinstance(hex6, str):
        return list(hex6[:3]) + [1.]
    text = hex6.lstrip("#")
    def linear(c):
        x = int(c,16)/255.
        return x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4
    return [linear(text[i:i+2]) for i in (0,2,4)] + [1.]


def image_map(path, *, data=False):
    # Blender stores colour space on the image, so one source can need two datablocks.
    for image in bpy.data.images:
        if (image.source == 'FILE' and bpy.path.abspath(image.filepath) == path
                and image.colorspace_settings.is_data == data):
            return image
    image = bpy.data.images.load(path, check_existing=False)
    if data:
        image.colorspace_settings.name = 'Non-Color'
    return image


def mat(name, hex6, rough=.5, metal=0, tex=None, alpha=1, emit=0, kind='solid', *, normal_tex=None, rough_tex=None):
    found = bpy.data.materials.get(name)
    if found:
        return found
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    c = color(hex6)
    m.diffuse_color = c[:3]+[alpha]
    m.roughness, m.metallic = rough, metal
    m['v2u_rgb'] = c[:3]
    m['v2u_kind'], m['v2u_alpha'], m['v2u_emit'] = kind, float(alpha), float(emit)
    nodes, connect = m.node_tree.nodes, m.node_tree.links.new
    bs = nodes.get('Principled BSDF')
    for key, value in [('Base Color',c),('Roughness',rough),('Metallic',metal),
                       ('Emission Color',c),('Emission Strength',emit),('Alpha',alpha)]:
        bs.inputs[key].default_value = value
    if kind == 'glass':
        bs.inputs['Transmission Weight'].default_value = .88
        bs.inputs['IOR'].default_value = 1.46
    if kind == 'mirror':
        bs.inputs['Metallic'].default_value = 1
    if tex:
        path = str(Path(tex).resolve(strict=True))
        m['v2u_path'] = path
        node = nodes.new("ShaderNodeTexImage")
        node.location = (-690, 310)
        node.image = image_map(path)
        node.interpolation = "Linear"
        mix = nodes.new("ShaderNodeMixRGB")
        mix.blend_type = 'MULTIPLY'
        mix.inputs[0].default_value = 1
        mix.inputs[1].default_value = c
        mix.location = (-420, 300)
        connect(node.outputs[0], mix.inputs[2])
        connect(mix.outputs[0], bs.inputs['Base Color'])
        if emit:
            connect(mix.outputs[0], bs.inputs['Emission Color'])
    if normal_tex or rough_tex:
        if kind != 'solid' or alpha < .999:
            raise ValueError("Surface data maps require an opaque solid")
        for channel, source in (('normal', normal_tex), ('rough', rough_tex)):
            if not source:
                continue
            path = str(Path(source).resolve(strict=True))
            m['v2u_' + channel + '_path'] = path
            sample = nodes.new('ShaderNodeTexImage')
            sample.image = image_map(path, data=True)
            if channel == 'normal':
                sample.location = (-880, -550)
                normal = nodes.new('ShaderNodeNormalMap')
                normal.location = (-460, -550)
                connect(sample.outputs['Color'], normal.inputs['Color'])
                connect(normal.outputs['Normal'], bs.inputs['Normal'])
            else:
                sample.location = (-880, -970)
                connect(sample.outputs['Color'], bs.inputs['Roughness'])
    return m


def mesh(name, verts, faces, m, uv=None, smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(list(verts), [], list(faces))
    data.update()
    ob = bpy.data.objects.new(name, data)
    ob['part'] = _part
    group(_part).objects.link(ob)
    if m:
        data.materials.append(m)
    if smooth:
        data.polygons.foreach_set("use_smooth", [True]*len(data.polygons))
    if uv is not None:
        layer = data.uv_layers.new(name="UVMap")
        if len(uv) == len(data.vertices):
            flat = [t for loop in data.loops for t in uv[loop.vertex_index]]
        else:
            flat = [t for row in uv for t in row]
        layer.data.foreach_set('uv', flat)
    return ob


def _pose(ob, p, rot, bevel=0., seg=3):
    ob.location = p
    ob.rotation_euler = Euler(tuple(math.radians(a) for a in rot),'XYZ')
    if bevel > 0:
        b = ob.modifiers.new("Fillet",'BEVEL')
        b.width, b.segments, b.harden_normals = bevel, seg, True
        ob.modifiers.new("Normals",'WEIGHTED_NORMAL')
    return ob


def box(name,p,size,m,bevel=0,rot=(0,0,0),seg=3):
    x,y,z = [a*.5 for a in size]
    vs = [(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),
          (-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    faces = [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    ob = mesh(name,vs,faces,m,uv=[(0,0),(1,0),(1,1),(0,1)]*6)
    return _pose(ob,p,rot,min(bevel,min(size)*.495),seg)


def ball(name,p,size,m,rot=(0,0,0),seg=24,rings=14):
    vs,fs,uv = [],[],[]
    x,y,z = [t*.5 for t in size]
    for row in range(1,rings):
        lat = math.pi*(row/rings-.5)
        rr = math.cos(lat)
        for j in range(seg):
            a = j*math.tau/seg
            vs.append((x*rr*math.cos(a),y*rr*math.sin(a),z*math.sin(lat)))
    lo = len(vs)
    vs.extend([(0,0,-z),(0,0,z)])
    for row in range(rings):
        for j in range(seg):
            q, t = (row-1)*seg+j, (row-1)*seg+(j+1)%seg
            a,b,u,v = j/seg,(j+1)/seg,row/rings,(row+1)/rings
            if not row:
                fs.append((lo,t+seg,q+seg))
                uv.extend([((a+b)/2,0),(b,v),(a,v)])
            elif row==rings-1:
                fs.append((q,t,lo+1))
                uv.extend([(a,u),(b,u),((a+b)/2,1)])
            else:
                fs.append((q,t,t+seg,q+seg))
                uv.extend([(a,u),(b,u),(b,v),(a,v)])
    return _pose(mesh(name,vs,fs,m,uv,True),p,rot)


def rod(name,a,b,r,m,r2=None,seg=20,bevel=0):
    a,b = Vector(a),Vector(b)
    d = b-a
    h = max(d.length*.5,.000001)
    ring = [(math.cos(j*math.tau/seg),math.sin(j*math.tau/seg)) for j in range(seg)]
    rr = r if r2 is None else max(r2,.000001)
    vs = [(x*radius,y*radius,z) for radius,z in ((r,-h),(rr,h)) for x,y in ring]
    fs,uv=[],[]
    for j in range(seg):
        k = (j+1)%seg
        fs.append((j,k,k+seg,j+seg))
        uv.extend([(j/seg,0),((j+1)/seg,0),((j+1)/seg,1),(j/seg,1)])
    fs.extend([tuple(reversed(range(seg))),tuple(range(seg,2*seg))])
    uv.extend([(.5+.5*x,.5+.5*y) for x,y in reversed(ring)])
    uv.extend([(.5+.5*x,.5+.5*y) for x,y in ring])
    ob = mesh(name,vs,fs,m,uv)
    for f in ob.data.polygons[:seg]:
        f.use_smooth = True
    _pose(ob,(a+b)*.5,(0,0,0),bevel)
    ob.rotation_euler = d.to_track_quat('Z','Y').to_euler()
    return ob


def tube(name,points,r,m,closed=False,seg=8):
    pts = [Vector(t) for t in points]
    if closed and (pts[0]-pts[-1]).length < 1e-7:
        pts.pop()
    n = len(pts)
    vs,fs,uv = [],[],[]
    normal = None
    lengths = [0.]
    for a,b in zip(pts,pts[1:]+(pts[:1] if closed else [])):
        lengths.append(lengths[-1]+(b-a).length)
    if seg < 3 or n < (3 if closed else 2) or any(b<=a for a,b in zip(lengths,lengths[1:])):
        raise ValueError("Use distinct tube points and at least three sides")
    for i,p in enumerate(pts):
        prev = pts[i-1] if i or closed else p
        after = pts[(i+1)%n] if i < n-1 or closed else p
        tangent = (after-prev).normalized()
        if tangent.length < 1e-6:
            tangent = Vector((0,0,1))
        if normal is None or abs(normal.dot(tangent))>.99:
            normal = tangent.orthogonal().normalized()
        normal = (normal-normal.dot(tangent)*tangent).normalized()
        bitangent = tangent.cross(normal)
        for j in range(seg):
            a = math.tau*j/seg
            vs.append(p+r*(normal*math.cos(a)+bitangent*math.sin(a)))
            if i<n-1 or closed:
                a0,a1 = i*seg, ((i+1)%n)*seg
                k = (j+1)%seg
                fs.append((a0+j,a0+k,a1+k,a1+j))
                u,v = j/seg,(j+1)/seg
                start,end = lengths[i]/lengths[-1],lengths[i+1]/lengths[-1]
                uv.extend([(u,start),(v,start),(v,end),(u,end)])
    if not closed:
        fs.extend([tuple(reversed(range(seg))),tuple(range((n-1)*seg,n*seg))])
        disk = [(.5+.5*math.cos(math.tau*j/seg),.5+.5*math.sin(math.tau*j/seg)) for j in range(seg)]
        uv.extend(reversed(disk))
        uv.extend(disk)
    ob = mesh(name,vs,fs,m,uv,True)
    if not closed:
        for cap in ob.data.polygons[-2:]:
            cap.use_smooth = False
    return ob
