"""Read-only UE editor helpers for a classic MRQ job and component material instances.

Import inside the rendering editor. No callbacks, asset edits or console writes on import.
"""
import json
import os
from pathlib import Path
import time

GROUPS = ("ViewDistance", "AntiAliasing", "Shadow", "GlobalIllumination", "Reflection",
          "PostProcess", "Texture", "Effects", "Foliage", "Shading")
CVARS = tuple("sg." + group + "Quality" for group in GROUPS) + (
    "r.ScreenPercentage", "r.DynamicRes.OperationMode", "r.AntiAliasingMethod",
    "r.TemporalAASamples", "r.TemporalAA.Upsampling", "r.Tonemapper.Sharpen",
    "r.MotionBlurQuality", "r.TextureStreaming", "r.Shadow.Virtual.Enable",
    "r.Shadow.Virtual.MaxPhysicalPages", "r.DynamicGlobalIlluminationMethod",
    "r.ReflectionMethod", "r.Lumen.DiffuseIndirect.Allow", "r.Lumen.Reflections.Allow",
    "r.Lumen.Reflections.DownsampleFactor", "r.Lumen.TranslucencyReflections.FrontLayer.Enable",
    "r.RayTracing", "r.Lumen.HardwareRayTracing",
)
AA_FIELDS = ("override_anti_aliasing", "anti_aliasing_method", "spatial_sample_count",
             "temporal_sample_count", "engine_warm_up_count", "render_warm_up_count",
             "render_warm_up_frames", "use_camera_cut_for_warm_up")


def read_settings(ue, config, shot, cvars=CVARS):
    """Use the shot override, primary setting or UE default, in that order."""
    lib = ue.MoviePipelineLibrary
    aa = lib.find_or_get_default_setting_for_shot(ue.MoviePipelineAntiAliasingSetting, config, shot)
    values = {}
    for key in AA_FIELDS:
        value = aa.get_editor_property(key)
        values["mrq." + key] = str(value) if key == "anti_aliasing_method" else value
    size = lib.get_effective_output_resolution(config, shot)
    values["mrq.output_with_overscan"] = [size.x, size.y]
    for key in cvars:
        value = ue.SystemLibrary.get_console_variable_string_value(key)
        values[key] = value if value != "" else None
    return values


class RenderProbe:
    """One job in the current Slate process. Call stop() on completion, error or cancellation."""

    def __init__(self, job_name, output, cvars=CVARS):
        import unreal as ue
        self.ue = ue
        self.name = str(job_name)
        self.path = Path(output)
        if not self.name.strip() or not self.path.is_absolute():
            raise ValueError("Specify a unique MRQ job name and an absolute, new JSONL file")
        self.cvars = tuple(dict.fromkeys(cvars))
        self.last = self.pipeline = self.handle = self.error = None
        self.rows = 0

    def start(self):
        if self.handle is not None:
            raise RuntimeError("Already observing")
        self.path.open("x", encoding="utf-8").close()
        self.handle = self.ue.register_slate_post_tick_callback(self._tick)
        return self

    def stop(self):
        if self.handle is not None:
            self.ue.unregister_slate_post_tick_callback(self.handle)
            self.handle = None
        self.pipeline = None
        return {"records": self.rows, "error": self.error, "log": str(self.path)}

    def _tick(self, delta):
        try:
            self.sample()
        except Exception as exc:
            self.error = repr(exc)
            self.stop()
            self.ue.log_error("MRQ observation stopped: " + self.error)

    def sample(self):
        ue = self.ue
        lib = ue.MoviePipelineLibrary
        producing = ue.MovieRenderPipelineState.PRODUCING_FRAMES
        if self.pipeline is None:
            found = [p for p in ue.ObjectIterator(ue.MoviePipeline)
                     if lib.get_pipeline_state(p) == producing and str(lib.get_job_name(p)) == self.name]
            if not found:
                return
            if len(found) != 1:
                raise RuntimeError("Ambiguous active MRQ job")
            self.pipeline = found[0]
        p = self.pipeline
        if lib.get_pipeline_state(p) != producing:
            self.stop()
            return
        shot = lib.get_current_executor_shot(p)
        if shot is None or lib.get_current_segment_state(p) != ue.MovieRenderShotState.RENDERING:
            return
        metrics = lib.get_current_segment_work_metrics(p)
        frame = metrics.output_frame_index
        point = (shot.get_path_name(), frame)
        if point == self.last:
            return
        values = read_settings(ue, p.get_pipeline_primary_config(), shot, self.cvars)
        row = dict(time=time.time(), pid=os.getpid(), job=self.name, shot=point[0],
                   segment=[str(t) for t in lib.get_current_segment_name(p)],
                   output_index=frame, segment_frames=metrics.total_output_frame_count, settings=values)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.last = point
        self.rows += 1


def audit(path, job_name, expected, *, shot=None):
    """Compare every observed sample against an explicit subset. Report missing data and drift."""
    if not expected or any(v is None for v in expected.values()):
        raise ValueError("Use actual target values for critical settings")
    first = {}
    changed = set()
    missing = set()
    mismatches = {}
    coverage = {}
    with Path(path).open(encoding="utf-8-sig") as f:
        for line in f:
            r = json.loads(line)
            if r["job"] != job_name:
                raise ValueError("Unexpected job in log")
            if shot is not None and shot != r["shot"]:
                continue
            key = r["shot"]
            s = r["settings"]
            coverage.setdefault(key, set()).add(r["output_index"])
            baseline = first.setdefault(key, s)
            changed.update(k for k in set(baseline) | set(s) if baseline.get(k) != s.get(k))
            missing.update(k for k, v in s.items() if v is None)
            for k, wanted in expected.items():
                if s.get(k) is None:
                    missing.add(k)
                if s.get(k) != wanted and k not in mismatches:
                    mismatches[k] = dict(shot=key, index=r["output_index"], wanted=wanted, got=s.get(k))
    if not coverage:
        raise ValueError("No rendering samples for this job/shot")
    spans = {k: dict(first=min(v), last=max(v), observed=len(v)) for k, v in coverage.items()}
    return dict(shots=spans, mismatches=mismatches, changed=sorted(changed), unknown=sorted(missing))


def check_slots(targets):
    """Check saved/reopened mesh component slots and global texture parameters against a source manifest.

    targets yields (component, slot_index, expected_material_object_path, {parameter: texture_object_path}).
    """
    import unreal as ue
    rows = []
    for component, slot, expected_material, textures in targets:
        if not expected_material or not textures or not all(textures.values()):
            raise ValueError("Each target needs full material and texture paths")
        if slot < 0 or slot >= component.get_num_materials():
            raise ValueError(f"Invalid material slot {slot} on {component.get_path_name()}")
        mat = component.get_material(slot)
        actual = mat.get_path_name() if mat else None
        found = {}
        for name in textures:
            tex = None
            if isinstance(mat, ue.MaterialInstanceConstant):
                tex = ue.MaterialEditingLibrary.get_material_instance_texture_parameter_value(mat, name)
            found[name] = tex.get_path_name() if tex else None
        rows.append(dict(component=component.get_path_name(), slot=slot, material=actual, textures=found,
                         expected_material=expected_material, expected_textures=textures,
                         matches=(actual == expected_material and found == textures)))
    if not rows:
        raise ValueError("No material targets supplied")
    return rows
