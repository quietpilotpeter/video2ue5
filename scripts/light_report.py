"""Package calibrated, matched test frames into a local HTML viewer. Metrics come from the original images."""
import argparse
from languages import add_language, localize_template
import base64
import hashlib
import json
from pathlib import Path
import cv2 as cv
import numpy as np
from light_data import load_job, read, require


def preview(path):
    a = cv.imdecode(np.fromfile(path,np.uint8),cv.IMREAD_COLOR)
    require(a is not None, f"Unreadable image {path}")
    h,w=a.shape[:2]
    if w>1600:
        a=cv.resize(a,(1600,round(1600*h/w)),interpolation=cv.INTER_AREA)
    ok,b=cv.imencode(".jpg",a,[cv.IMWRITE_JPEG_QUALITY,93])
    require(ok, "Preview encoding failed")
    return "data:image/jpeg;base64,"+base64.b64encode(b).decode("ascii"), [w,h]


def pack(name,job,result,located):
    spec,base=load_job(job)
    lookup={r["id"]:r for r in spec["frames"] if r["split"]=="test"}
    out=read(result)
    require(out["action"]=="verify" and out["job_sha256"]==hashlib.sha256(Path(job).read_bytes()).hexdigest(),
            "Select the verification of this exact manifest")
    require(list(lookup)==[r["id"] for r in out["frames"]], "Check test frame IDs and order")
    source=read(located) if located!="-" else {}
    if source:
        require(set(source["sampled"])<=set(f["id"] for f in spec["frames"] if f["split"]!="test"),
                "Source samples overlap test frames")
    out["name"]=name
    out["loc"]=dict(mode=source.get("mode"),status=source.get("status"),
                    count=len(source.get("sources",[])),test=source.get("test"))
    if source.get("sources"):
        out["loc"]["main"]={k:v for k,v in source["sources"][0].items() if k!="observations"}
    for r in out["frames"]:
        for k in ["real","ue","corrected"]:
            r[k],r["size"]=preview(base/lookup[r["id"]][k])
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    add_language(p)
    p.add_argument("out",type=Path)
    p.add_argument("--scene",nargs=4,metavar=("NAME","JOB","VERIFY","SOURCES_OR_DASH"),action="append",required=True)
    a=p.parse_args()
    scenes=[pack(*s) for s in a.scene]
    template=(Path(__file__).resolve().parents[1]/"assets/light_report.html").read_text(encoding="utf8")
    body=json.dumps(scenes,ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    with a.out.open("x",encoding="utf-8") as fp:
        fp.write(localize_template(template, a.lang).replace("__SCENE_DATA__",body))
    print(a.out,[len(x["frames"]) for x in scenes])
