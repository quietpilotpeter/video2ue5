"""Apply a bounded camera look in a dedicated Unreal editor session. Never save assets."""
import math
import json
import hashlib
from pathlib import Path

# Values are additive to an existing unbound PostProcessVolume.
FIELDS = {"temp":("white_temp",900.),"tint":("white_tint",.12),"exposure":("auto_exposure_bias",.85),
          "contrast":("color_contrast",.23),"sat":("color_saturation",.28),"lift":("color_offset",.025)}


def bounds_for(spec,part):
    """Narrow global probe limits by look. A [0,0] range protects the original setting."""
    camera=spec.get("camera_controls",{})
    limits=spec.get("camera_bounds",{})
    overrides=part.get("bounds",{})
    if (set(limits)|set(overrides))-set(camera):
        raise ValueError("Bound without a measured probe")
    out={}
    for k,v in camera.items():
        x=abs(v)
        lo,hi=limits.get(k,[0. if k=="lift" else -x,x])
        a,b=overrides.get(k,[lo,hi])
        if not -x-1.e-7<=lo<=a<=0<=b<=hi<=x+1.e-7:
            raise ValueError("Keep zero feasible and stay within measured limits for "+k)
        out[k]=(a,b)
    return out


def camera_at(plan, frame):
    """Evaluate camera offsets at a source frame, independently of NumPy and the editor."""
    q=plan["curves"]
    prev=q[0]
    for part in q:
        first,last=part["span"]
        if frame<first and prev is not part:
            u=(frame-prev["span"][1])/(first-prev["span"][1])
            t=u*u*(3.-2.*u)
            return {k:(1.-t)*prev["deltas"][k]+t*v for k,v in part["deltas"].items()}
        if frame<=last:
            return dict(part["deltas"])
        prev=part
    return dict(prev["deltas"])


def render_steps(job_path,rig,candidate_path=None):
    """Return (id, pass, path, light plan, camera deltas) for serial MRQ jobs."""
    from ue_light_patch import probe
    job_path=Path(job_path)
    raw=job_path.read_bytes()
    spec=json.loads(raw.decode("utf-8-sig"))
    level=spec["level"]
    lights=spec.get("controls",{})
    camera=spec.get("camera_controls",{})
    keys=set(lights)|set(camera)
    if set(lights)&(set(FIELDS)|{"base","corrected","old","real","after","before"}) or not keys:
        raise ValueError("Invalid or empty probe list")
    if any(k not in FIELDS or not 0<abs(v)<=FIELDS[k][1] for k,v in camera.items()):
        raise ValueError("Invalid camera probe")
    if any(not .05<=abs(ev)<=2 for ev in lights.values()):
        raise ValueError("Invalid lighting probe")
    if {x["group"] for x in rig.values()}!=set(lights):
        raise ValueError("Capture only the requested light groups")
    rows=spec["frames"]
    if candidate_path is None:
        passes=[("base",probe(level,rig,{}),{})]
        passes.extend((k,probe(level,rig,{k:v}),{}) for k,v in lights.items())
        passes.extend((k,probe(level,rig,{}),{k:v}) for k,v in camera.items())
    else:
        plan=json.loads(Path(candidate_path).read_text(encoding="utf-8-sig"))
        if (plan["action"]!="balance" or plan["job_sha256"]!=hashlib.sha256(raw).hexdigest() or
                plan["level"]!=level or set(plan["lights_ev"])!=set(lights) or
                plan["fit_ids"]!=[r["id"] for r in rows if r["split"]=="fit"] or
                plan["test_ids"]!=[r["id"] for r in rows if r["split"]=="test"]):
            raise ValueError("Job differs from candidate")
        for name,ev in plan["lights_ev"].items():
            if abs(ev)>min(spec.get("max_stops",.20),abs(lights[name]))+1.e-6:
                raise ValueError("Excessive lighting change")
        windows=spec.get("looks") or [dict(span=[0,max(r["id"] for r in rows)])]
        if len(windows)!=len(plan["curves"]):
            raise ValueError("Bad curve length")
        for part,curve in zip(windows,plan["curves"]):
            if curve["span"]!=part["span"] or set(curve["deltas"])!=set(camera):
                raise ValueError("Wrong calibration window")
            for k,(lo,hi) in bounds_for(spec,part).items():
                if not lo-1.e-6<=curve["deltas"][k]<=hi+1.e-6:
                    raise ValueError("Protected control changed")
        temp=probe(level,rig,plan["lights_ev"])
        if temp["lights"]!=plan["lights"]:
            raise ValueError("Recapture the rig before fitting")
        passes=[("corrected",temp,None)]
    queue=[]
    used={(job_path.parent/r[k]).resolve() for r in rows for k in ("real","previous","mask","source_mask") if r.get(k)}
    if candidate_path is not None:
        used.update((job_path.parent/name).resolve() for r in rows if r["split"]!="source"
                    for name in [r["ue"],*r.get("probes",{}).values()])
    for label,lights_plan,setting in passes:
        for r in rows:
            if r["split"] not in ("fit","test"):continue
            i=r["id"]
            if label=="base":
                out=r["ue"]
            elif label=="corrected":
                if r["split"]=="fit" and not r.get("corrected"):continue
                out=r["corrected"]
            elif r["split"]=="fit":
                out=r["probes"][label]
            else:continue
            look=setting if setting is not None else camera_at(plan,i)
            if setting is None:
                recorded=plan["look"][str(i)]
                if set(look)!=set(camera) or set(recorded)!=set(camera):
                    raise ValueError("Wrong camera controls")
                for k,x in look.items():
                    v=abs(camera[k])
                    lo,hi=spec.get("camera_bounds",{}).get(k,[0 if k=="lift" else -v,v])
                    if not (-v-1.e-6<=lo<=0<=hi<=v+1.e-6 and lo-1.e-6<=x<=hi+1.e-6 and
                            math.isclose(x,recorded[k],abs_tol=1.e-7)):
                        raise ValueError("Invalid camera curve")
            dest=(job_path.parent/out).resolve()
            if not out or dest in used:raise ValueError("Overlapping render output paths")
            used.add(dest)
            queue.append((i,label,out,lights_plan,dict(look)))
    return queue


def volume(ue, level, label=None):
    world=ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
    if world.get_path_name().split(".")[0]!=level:
        raise ValueError("Wrong world")
    actors=ue.get_editor_subsystem(ue.EditorActorSubsystem).get_all_level_actors()
    pots=[a for a in actors if isinstance(a,ue.PostProcessVolume) and a.get_editor_property("enabled")
          and a.get_editor_property("unbound") and (label is None or a.get_actor_label()==label)]
    if len(pots)!=1:
        raise ValueError("Specify a unique, active, unbound post process volume")
    return pots[0]


def capture(ue, level, label=None):
    pp=volume(ue,level,label)
    st=pp.get_editor_property("settings")
    data={"level":level,"volume":pp.get_actor_label(),"settings":{},
          "meter":str(st.get_editor_property("auto_exposure_method")),
          "meter_override":bool(st.get_editor_property("override_auto_exposure_method"))}
    for name,(attr,_) in FIELDS.items():
        v=st.get_editor_property(attr)
        val=[float(getattr(v,k)) for k in "xyzw"] if attr.startswith("color_") else float(v)
        data["settings"][name]=dict(value=val,override=bool(st.get_editor_property("override_"+attr)))
    return data


class TemporaryLook:
    """Use after validating camera overrides. Keep alive until async MRQ finishes."""
    def __init__(self,ue,original):
        self.ue,self.original,self.changed=ue,original,False

    def read(self):
        o=self.original
        return capture(self.ue,o["level"],o["volume"])

    def _write(self,values):
        o=self.original
        pp=volume(self.ue,o["level"],o["volume"])
        st=pp.get_editor_property("settings")
        for name,item in values.items():
            attr=FIELDS[name][0]
            v=item["value"]
            st.set_editor_property("override_"+attr,item["override"])
            st.set_editor_property(attr,self.ue.Vector4(*v) if isinstance(v,list) else float(v))
        pp.set_editor_property("settings",st)

    def begin(self,deltas):
        if self.changed or self.read()!=self.original:
            raise RuntimeError("Look no longer matches the recorded baseline")
        mods={}
        for name,delta in deltas.items():
            if name not in FIELDS or not math.isfinite(delta) or abs(delta)>FIELDS[name][1]+1e-7:
                raise ValueError("Invalid look step "+name)
            if abs(delta)<1e-8:
                continue
            if name=="exposure" and ("MANUAL" not in self.original["meter"] or not self.original["meter_override"]):
                raise ValueError("Fix exposure before calibrating")
            v=self.original["settings"][name]["value"]
            nv=v[:3]+[v[3]+delta] if isinstance(v,list) else v+delta
            mods[name]=dict(override=True,value=nv)
        if not mods:
            return self.read()
        self.changed=True
        try:
            self._write(mods)
            state=self.read()
            for name,item in mods.items():
                v=state["settings"][name]
                actual,wanted=v["value"],item["value"]
                if isinstance(wanted,list):
                    actual,wanted=actual[3],wanted[3]
                if not v["override"] or not math.isclose(actual,wanted,rel_tol=1e-6,abs_tol=1e-6):
                    raise RuntimeError("Failed to apply "+name)
            return state
        except Exception:
            self.restore()
            raise

    def restore(self):
        if self.changed:
            self._write(self.original["settings"])
            if self.read()!=self.original:
                raise RuntimeError("Failed to restore camera settings")
            self.changed=False
