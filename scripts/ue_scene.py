"""UE editor entry for build_scene.py. Create new packages, reload, check bindings and optionally capture."""
import json
import math
import os
from pathlib import Path
import traceback

import unreal as ue


def require(test, why):
    if not test:
        raise RuntimeError(why)


def vec(p, scale=100.):
    return ue.Vector(p[1]*scale, p[0]*scale, p[2]*scale)


def tint(hexcode):
    def linear(i):
        s = int(hexcode[i:i+2], 16)/255.
        return s/12.92 if s <= .04045 else ((s+.055)/1.055)**2.4
    return ue.LinearColor(linear(0), linear(2), linear(4), 1.)


def camera_pose(d, i):
    origin = vec(d["eyes"][i])
    if "rotations" in d:
        _, down, forward = zip(*d["rotations"][i])
        rotation = ue.MathLibrary.make_rot_from_xz(vec(forward, 1.), vec(down, -1.))
    else:
        rotation = ue.MathLibrary.find_look_at_rotation(origin, vec(d["target"]))
    return origin, rotation


def make_sequence(tools, folder, camera, scene):
    seq = tools.create_asset("LS_Shot", folder, ue.LevelSequence, ue.LevelSequenceFactoryNew())
    n = len(scene["eyes"])
    seq.set_display_rate(ue.FrameRate(scene["fps"], 1))
    seq.set_playback_start(0)
    seq.set_playback_end(n)
    binding = seq.add_possessable(camera)
    transform = binding.add_track(ue.MovieScene3DTransformTrack).add_section()
    transform.set_range(0, n)
    channels = transform.get_channels_by_type(ue.MovieSceneScriptingDoubleChannel)
    previous = None
    for i in range(n):
        pos, rot = camera_pose(scene, i)
        values = [pos.x, pos.y, pos.z, rot.roll, rot.pitch, rot.yaw]
        if previous:
            for k in (3, 4, 5):
                values[k] += 360 * round((previous[k]-values[k])/360)
        for channel, value in zip(channels, values):
            channel.add_key(ue.FrameNumber(i), value, interpolation=ue.MovieSceneKeyInterpolation.LINEAR)
        previous = values
    for ch in channels[6:9]:
        ch.set_default(1.)
    if "fovs" in scene:
        component = camera.get_component_by_class(ue.CameraComponent)
        lens = seq.add_possessable(component)
        lens.set_parent(binding)
        focal = lens.add_track(ue.MovieSceneFloatTrack)
        focal.set_property_name_and_path("FieldOfView", "FieldOfView")
        section = focal.add_section()
        section.set_range(0, n)
        zoom = section.get_channels_by_type(ue.MovieSceneScriptingFloatChannel)[0]
        for i, value in enumerate(scene["fovs"]):
            zoom.add_key(ue.FrameNumber(i), value, interpolation=ue.MovieSceneKeyInterpolation.LINEAR)
    cut = seq.add_track(ue.MovieSceneCameraCutTrack).add_section()
    cut.set_range(0, n)
    cut.set_camera_binding_id(seq.get_binding_id(binding))
    require(ue.EditorAssetLibrary.save_loaded_asset(seq, False), "Sequence save failed")


def check_target(target, width, height):
    # PostEditChange on a transient target can clamp either dimension in unattended sessions.
    def extent():
        return (target.get_editor_property('size_x'), target.get_editor_property('size_y'))
    if extent() != (width, height):
        ue.RenderingLibrary.resize_render_target2d(target, width, height)
    require(extent()==(width,height), 'Render target was clamped to '+str(extent()))


def check_png(file, width, height):
    import struct
    with file.open('r+b') as stream:
        require(stream.read(8)==b'\x89PNG\r\n\x1a\n', 'PNG export failed')
        end=file.stat().st_size
        for i in range(100000):
            size,tag=struct.unpack('>I4s',stream.read(8))
            require(stream.tell()+size+4<=end,'Short PNG chunk')
            if not i:
                require(tag==b'IHDR' and size==13,'Missing image header')
                dims=struct.unpack('>II',stream.read(8))
                require(dims==(width,height),'Unexpected export size '+str(dims))
                stream.seek(-8,1)
            stream.seek(size+4,1)
            if tag==b'IEND':
                # Some engine builds append the unused capacity of the output array.
                if stream.tell()<end:
                    stream.truncate()
                return
        raise RuntimeError('No PNG end marker')


def capture(world, actors, scene, indices, out, fov):
    out.mkdir()
    ue.AutomationLibrary.finish_loading_before_screenshot()
    target = ue.RenderingLibrary.create_render_target2d(world, scene['width'], scene['height'],
                                                         ue.TextureRenderTargetFormat.RTF_RGBA8)
    target.set_editor_property("target_gamma", 2.2)
    check_target(target, scene["width"], scene["height"])
    actor = actors.spawn_actor_from_class(ue.SceneCapture2D, *camera_pose(scene, indices[0]))
    try:
        c = actor.get_component_by_class(ue.SceneCaptureComponent2D)
        c.set_editor_property("capture_every_frame", False)
        c.set_editor_property("capture_on_movement", False)
        c.set_editor_property("capture_source", ue.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
        c.set_editor_property("texture_target", target)
        c.set_editor_property("fov_angle", fov)
        for i in indices:
            if "fovs" in scene:
                c.set_editor_property("fov_angle", float(scene["fovs"][i]))
            actor.set_actor_location_and_rotation(*camera_pose(scene, i), False, True)
            c.capture_scene()
            name = f"{i:04}.png"
            ue.RenderingLibrary.export_render_target(world, target, str(out), name)
            require((out/name).is_file(), "Failed to capture "+name)
            check_png(out/name, scene["width"], scene["height"])
    finally:
        actors.destroy_actor(actor)
        ue.RenderingLibrary.release_render_target2d(target)


def build(job):
    out = Path(job["out"])
    root = job["folder"]
    project = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.get_project_file_path())).resolve()
    require(project == Path(job["project"]).resolve(), "Wrong project")
    import re
    require(re.fullmatch(r"/Game/(?:[A-Za-z][A-Za-z0-9_]*/)*[A-Za-z][A-Za-z0-9_]*", root), "Bad package root")
    directory = project.parent/"Content"/root[6:]
    require(directory.resolve() == directory and not directory.exists(), "Package destination in use")
    scene = job["scene"]
    lib = ue.EditorAssetLibrary
    tools = ue.AssetToolsHelpers.get_asset_tools()
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    path = root+"/L_Scene"
    require(not lib.does_directory_exist(root), "Pick a new UE folder")
    require(levels.new_level(path), "Could not create map")
    world = editor.get_editor_world()
    require(world.get_path_name().split(".")[0] == path, "Unexpected editor world")
    mel = ue.MaterialEditingLibrary
    base = tools.create_asset("M_Paint", root+"/Paint", ue.Material, ue.MaterialFactoryNew())
    param = mel.create_material_expression(base, ue.MaterialExpressionVectorParameter, -620, 0)
    param.set_editor_property("parameter_name", "Pigment")
    param.set_editor_property("default_value", ue.LinearColor(.3, .3, .3, 1.))
    require(mel.connect_material_property(param, "", ue.MaterialProperty.MP_BASE_COLOR), "Paint connection")
    bounce = mel.create_material_expression(base, ue.MaterialExpressionMultiply, -280, 200)
    bounce.set_editor_property("const_b", .32)
    mel.connect_material_expressions(param, "", bounce, "A")
    mel.connect_material_property(bounce, "", ue.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(base)
    require(lib.save_loaded_asset(base, False), "Master paint save failed")
    meshes = {k: lib.load_asset("/Engine/BasicShapes/"+v)
              for k, v in (("box", "Cube"), ("sphere", "Sphere"), ("cylinder", "Cylinder"))}
    palette = {}
    for piece in scene["objects"]:
        code = piece["rgb"].upper()
        if code not in palette:
            inst = tools.create_asset("MI_"+code, root+"/Paint", ue.MaterialInstanceConstant,
                                      ue.MaterialInstanceConstantFactoryNew())
            require(inst, "Could not create paint")
            mel.set_material_instance_parent(inst, base)
            mel.set_material_instance_vector_parameter_value(inst, "Pigment", tint(code))
            value = mel.get_material_instance_vector_parameter_value(inst, "Pigment")
            require(max(abs(getattr(value, k)-getattr(tint(code), k)) for k in "rgb") < .0001,
                    "Paint parameter readback failed")
            mel.update_material_instance(inst)
            require(lib.save_loaded_asset(inst, False), "Material save failed")
            palette[code] = inst
        x, y, z = piece["rot"]
        actor = actors.spawn_actor_from_class(ue.StaticMeshActor, vec(piece["p"]),
                                              ue.Rotator(roll=y, pitch=x, yaw=-z))
        actor.set_actor_label(piece["name"])
        comp = actor.get_component_by_class(ue.StaticMeshComponent)
        comp.set_mobility(ue.ComponentMobility.MOVABLE)
        comp.set_static_mesh(meshes[piece["shape"]])
        comp.set_material(0, palette[code])
        actor.set_actor_scale3d(vec(piece["size"], 1.))
    for label, direction, energy, color in [
            ("Daylight", [1, .61, -.56], 3.5, "FFE1BA"),
            ("Bounce", [-.45, 1., -.45], 1.5, "D6E7FF")]:
        rot = ue.MathLibrary.find_look_at_rotation(ue.Vector(), vec(direction))
        light = actors.spawn_actor_from_class(ue.DirectionalLight, ue.Vector(0, 0, 320), rot)
        light.set_actor_label(label)
        comp = light.get_component_by_class(ue.DirectionalLightComponent)
        comp.set_mobility(ue.ComponentMobility.MOVABLE)
        comp.set_intensity(energy)
        comp.set_light_color(tint(color))
        comp.set_cast_shadows(label == "Daylight")
    # Fixed exposure makes independent frame captures comparable.
    pp = actors.spawn_actor_from_class(ue.PostProcessVolume, ue.Vector())
    pp.set_editor_property("unbound", True)
    settings = pp.get_editor_property("settings")
    for key, value in (("auto_exposure_method", ue.AutoExposureMethod.AEM_MANUAL),
                       ("auto_exposure_apply_physical_camera_exposure", False),
                       ("auto_exposure_bias", .15), ("motion_blur_amount", 0.)):
        settings.set_editor_property("override_"+key, True)
        settings.set_editor_property(key, value)
    pp.set_editor_property("settings", settings)
    camera = actors.spawn_actor_from_class(ue.CameraActor, *camera_pose(scene, 0))
    camera.set_actor_label("ShotCamera")
    fov = 2*math.degrees(math.atan(scene["width"]/(2*scene["focal"])))
    lens = camera.get_component_by_class(ue.CameraComponent)
    lens.set_field_of_view(scene["fovs"][0] if "fovs" in scene else fov)
    lens.set_aspect_ratio(scene["width"]/scene["height"])
    make_sequence(tools, root, camera, scene)
    actors.set_selected_level_actors([])
    editor.set_level_viewport_camera_info(*camera_pose(scene, 0))
    require(levels.save_current_level(), "Map save failed")
    require(levels.load_level(path), "Could not reload map")
    world = editor.get_editor_world()
    require(world.get_path_name().split(".")[0] == path, "Unexpected map after reload")
    by_name = {a.get_actor_label(): a for a in actors.get_all_level_actors()}
    geometry = []
    for piece in scene["objects"]:
        actor = by_name[piece["name"]]
        comp = actor.get_component_by_class(ue.StaticMeshComponent)
        require(comp.get_editor_property("static_mesh") == meshes[piece["shape"]], "Mesh mismatch")
        require(comp.get_material(0) == palette[piece["rgb"].upper()], "Paint mismatch")
        pos = vec(piece["p"])
        pos_error = (actor.get_actor_location()-pos).length()
        scale_error = (actor.get_actor_scale3d()-vec(piece['size'], 1.)).length()
        x, y, z = piece['rot']
        intended = ue.Rotator(roll=y, pitch=x, yaw=-z)
        forward = ue.MathLibrary.get_forward_vector(intended)
        up = ue.MathLibrary.get_up_vector(intended)
        axis_error = max((actor.get_actor_forward_vector()-forward).length(),
                         (actor.get_actor_up_vector()-up).length())
        geometry.append(dict(name=piece['name'], position_cm=pos_error, scale_delta=scale_error,
                             axis_delta=axis_error))
        require(pos_error < .1 and scale_error < .0001 and axis_error < .0001,
                'Transform mismatch '+piece['name'])
    seq = lib.load_asset(root+"/LS_Shot")
    require(seq.get_playback_end() == len(scene["eyes"]) and seq.find_tracks_by_type(ue.MovieSceneCameraCutTrack)
            and "ShotCamera" in by_name, "Camera sequence mismatch")
    if "fovs" in scene:
        tracks = [track for binding in seq.get_bindings() for track in binding.get_tracks()
                  if isinstance(track, ue.MovieSceneFloatTrack) and str(track.get_property_name()) == "FieldOfView"]
        require(len(tracks) == 1, "Expected one field of view track")
        keys = tracks[0].get_sections()[0].get_channels_by_type(ue.MovieSceneScriptingFloatChannel)[0].get_keys()
        require(len(keys) == len(scene["fovs"]) and all(abs(k.get_value()-v) < .001
                for k, v in zip(keys, scene["fovs"])), "Field of view readback mismatch")
    if job["frames"]:
        capture(world, actors, scene, job["frames"], out/"ue", fov)
    result = dict(engine=ue.SystemLibrary.get_engine_version(), map=path, sequence=root+"/LS_Shot",
                  reloaded=True, checked_meshes=len(scene["objects"]), materials=len(palette), transforms=geometry,
                  camera_samples=seq.get_playback_end(), frames=job["frames"])
    (out/"ue.json").write_text(json.dumps(result, indent=2), encoding="utf8")


if __name__ == "__main__":
    request = json.loads(Path(os.environ["V2U_JOB"]).read_text(encoding="utf8"))
    try:
        build(request)
    except Exception:
        (Path(request["out"])/"exception.txt").write_text(traceback.format_exc(), encoding="utf8")
        raise
