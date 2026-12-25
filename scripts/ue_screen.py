"""UE editor helpers for UV-local animated displays in a Level Sequence."""
import unreal as ue

from ue_scene import require

mel = ue.MaterialEditingLibrary


def connect_uv(node, sample, spec):
    """Static atlas layout and a frame number driven by Sequencer, independent of render speed."""
    w, h = spec['tile']
    cols, rows, pad = spec['columns'], spec['rows'], spec['padding']
    inputs = []
    for name in ('PanelUV', 'TileIndex'):
        pin = ue.CustomInput()
        pin.set_editor_property('input_name', name)
        inputs.append(pin)
    uv = node('TextureCoordinate', -1580, 20)
    time = node('ScalarParameter', -1580, 200, parameter_name='DisplayFrame', default_value=0.)
    # Pixel centres and a replicated gutter keep adjacent programme frames out of the filter.
    code = (f"float n = clamp(floor(TileIndex+0.5),0.0,{spec['count']-1}.0);\n"
            f"float2 origin = float2(fmod(n,{cols}.0),floor(n/{cols}.0))*float2({w},{h});\n"
            f"float2 local = {pad}.5 + saturate(PanelUV)*float2({w-2*pad-1},{h-2*pad-1});\n"
            f"return (origin+local)/float2({cols*w},{rows*h});")
    transform = node('Custom', -1320, 30, output_type=ue.CustomMaterialOutputType.CMOT_FLOAT2,
                     inputs=inputs, code=code)
    for src, dest, pin in [(uv, transform, 'PanelUV'), (time, transform, 'TileIndex'), (transform, sample, 'UVs')]:
        require(mel.connect_material_expressions(src, '', dest, pin), 'Screen input '+pin)


def screens(scene):
    return [(k, m['screen']) for k, m in scene['materials'].items() if 'screen' in m]


def tick(sequence, fps, index):
    rate = sequence.get_tick_resolution()
    return round(index * rate.numerator / (rate.denominator * fps))


def add_tracks(sequence, scene, actors):
    for slot, grid in screens(scene):
        name = grid['mesh']
        actor = actors[name]
        component = actor.get_component_by_class(ue.StaticMeshComponent)
        require(component.get_material(0).get_name() == 'MI_'+slot, 'Wrong screen material '+slot)
        # Reuse the parent binding for a translating display.
        parents = [b for b in sequence.get_bindings() if b.get_name() == name]
        require(len(parents) <= 1, 'Ambiguous display actor '+name)
        parent = parents[0] if parents else sequence.add_possessable(actor)
        parent.set_name(name)
        binding = sequence.add_possessable(component)
        binding.set_parent(parent)
        binding.set_name('Screen_'+slot)
        track = binding.add_track(ue.MovieSceneComponentMaterialTrack)
        track.set_material_index(0)
        section = track.add_section()
        section.set_range(0, grid['count'])
        layered = 'ComponentMaterialParameter' in section.get_class().get_name()
        if layered:
            info = ue.MaterialParameterInfo()
            info.set_editor_property('name', 'DisplayFrame')
        for i in range(grid['count']):
            time = ue.FrameNumber(tick(sequence, scene['camera']['fps'], i))
            if layered:
                section.add_scalar_parameter_key(info, time, float(i), '', '')
            else:
                section.add_scalar_parameter_key('DisplayFrame', time, float(i))
        section.set_range(0, grid['count'])


def verify(sequence, scene, actors):
    report = {}
    for slot, grid in screens(scene):
        name = grid['mesh']
        bindings = [b for b in sequence.get_bindings() if b.get_name() == 'Screen_'+slot]
        require(len(bindings) == 1 and bindings[0].get_parent().get_name() == name, 'Screen binding '+slot)
        tracks = [t for t in bindings[0].get_tracks() if isinstance(t, ue.MovieSceneComponentMaterialTrack)]
        require(len(tracks) == 1 and tracks[0].get_material_index() == 0, 'Screen slot '+slot)
        sections = tracks[0].get_sections()
        require(len(sections) == 1, 'Screen section '+slot)
        channels = sections[0].get_channels_by_type(ue.MovieSceneScriptingFloatChannel)
        require(len(channels) == 1, 'Screen channel '+slot)
        keys = channels[0].get_keys()
        fps = scene['camera']['fps']
        require(len(keys) == grid['count'] and all(
            abs(key.get_value()-i) < .001 and
            key.get_time(ue.SequenceTimeUnit.TICK_RESOLUTION).frame_number.value == tick(sequence, fps, i)
            for i, key in enumerate(keys)), 'Screen timeline '+slot)
        component = actors[name].get_component_by_class(ue.StaticMeshComponent)
        mat = component.get_material(0)
        image = mel.get_material_instance_texture_parameter_value(mat, 'Map')
        require(mat.get_name() == 'MI_'+slot and image and image.get_name() == 'Screen_'+slot and
                mat.get_editor_property('parent').get_name() == 'M_Display_'+slot, 'Screen texture '+slot)
        report[slot] = dict(mesh=name, keys=len(keys), atlas=image.get_name(), parameter='DisplayFrame')
    return report
