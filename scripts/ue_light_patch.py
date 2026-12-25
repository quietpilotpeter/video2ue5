"""Temporary light probes for an already loaded Unreal editor level. Does not save assets."""
import math


def _components(ue, level):
    world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
    if world.get_path_name().split(".")[0] != level:
        raise ValueError("Wrong level for this lighting rig")
    actors = ue.get_editor_subsystem(ue.EditorActorSubsystem).get_all_level_actors()
    for a in actors:
        for actor, comp in [(ue.SkyLight,ue.SkyLightComponent), (ue.DirectionalLight,ue.DirectionalLightComponent),
                            (ue.RectLight,ue.RectLightComponent), (ue.SpotLight,ue.SpotLightComponent),
                            (ue.PointLight,ue.PointLightComponent)]:
            if isinstance(a,actor):
                yield a.get_actor_label(),a.get_component_by_class(comp)
                break


def capture(ue, level, classify):
    """classify(label) returns one group name or None to exclude. Use unique actor labels."""
    rig={}
    for name,c in _components(ue,level):
        group=classify(name)
        if not group:
            continue
        if not c or name in rig:
            raise ValueError("Missing component or duplicate light label "+name)
        rig[name]=dict(group=group,power=float(c.intensity))
    if not rig:
        raise ValueError("Empty rig")
    return rig


def probe(level, rig, changes_ev):
    if not set(changes_ev).issubset({v["group"] for v in rig.values()}):
        raise ValueError("Unknown probe group")
    lights={}
    for name, v in rig.items():
        stops=changes_ev.get(v["group"],0.)
        if not math.isfinite(stops) or abs(stops)>2:
            raise ValueError("Probe outside supported range")
        lights[name]=dict(group=v["group"],before=v["power"],after=v["power"]*2.**stops)
    return dict(level=level, lights=lights)


def render_steps(spec, rig, fit=None):
    """Yield (frame_id, pass_name, relative_output_path, temporary_plan) for an MRQ driver.
    Before fitting, render baselines and perturb one group at a time on fit frames.
    After fitting, do a separate pass with the frozen solution, including the test views.
    """
    level=spec["level"]
    if fit is None:
        passes=[("base",probe(level,rig,{}))]
        for key,ev in spec["controls"].items():
            if key == "base" or key == "corrected" or not .05<=abs(ev)<=2.:
                raise ValueError("Invalid light group name or probe")
            passes.append((key,probe(level,rig,{key:ev})))
    else:
        if (fit.get("action")!="fit" or fit.get("status")!="needs_rerender"
                or fit.get("level")!=level or set(fit["changes_ev"])!=set(spec["controls"])
                or fit["fit_ids"]!=[r["id"] for r in spec["frames"] if r["split"]=="fit"]):
            raise ValueError("Plan does not match this job")
        expected=probe(level,rig,fit["changes_ev"])
        if (expected["lights"].keys()!=fit["lights"].keys() or
                any(expected["lights"][n]["group"]!=row["group"] or
                    not all(math.isclose(expected["lights"][n][k],row[k],rel_tol=1e-6)
                            for k in ("before","after")) for n,row in fit["lights"].items())):
            raise ValueError("Fit differs from current rig")
        passes=[("corrected",fit)]
    used=set()
    queue=[]
    for label,plan in passes:
        for f in spec["frames"]:
            if f["split"] not in ("fit","test"):
                continue
            if label=="base":
                output=f["ue"]
            elif label=="corrected":
                if "corrected" not in f and f["split"]=="fit":
                    continue
                output=f["corrected"]
            elif f["split"]=="fit":
                output=f["probes"][label]
            else:
                continue
            if not output or output in used:
                raise ValueError("Check output filenames")
            used.add(output)
            queue.append((f["id"],label,output,plan))
    return queue


class TemporaryLights:
    """Begin before in-process MRQ. Restore in completion, failure and cancel paths."""
    def __init__(self, ue, plan):
        self.ue,self.plan,self.undo=ue,plan,[]

    def begin(self):
        targets=self.plan["lights"]
        if not targets or self.undo:
            raise ValueError("Empty or already applied")
        found={}
        for name,c in _components(self.ue,self.plan["level"]):
            if name not in targets:
                continue
            if not c or name in found:
                raise ValueError("Missing component or ambiguous label "+name)
            before,after=(float(targets[name][key]) for key in ("before","after"))
            if not (math.isfinite(before) and math.isfinite(after) and 0<=before/4<=after<=4*before
                    and math.isclose(c.intensity,before,rel_tol=1e-5,abs_tol=1e-6)):
                raise ValueError("Light differs from baseline or invalid multiplier "+name)
            found[name]=(c,c.intensity,after)
        if targets.keys()!=found.keys():
            raise ValueError("Missing lights "+str(targets.keys()-found.keys()))
        try:
            for c,before,after in found.values():
                self.undo.append((c,before))
                if before!=after:
                    c.set_intensity(after)
                if not math.isclose(c.intensity,after,rel_tol=1e-5,abs_tol=1e-6):
                    raise RuntimeError("Intensity was not applied")
        except Exception:
            self.restore()
            raise
        return {n:float(v[0].intensity) for n,v in found.items()}

    def restore(self):
        failed=[]
        for c,before in reversed(self.undo):
            try:
                if c.intensity!=before:
                    c.set_intensity(before)
                if not math.isclose(c.intensity,before,rel_tol=1e-5,abs_tol=1e-6):
                    failed.append((c,before))
            except Exception:
                failed.append((c,before))
        self.undo=failed
        if failed:
            raise RuntimeError("Check light restoration before saving or closing")
