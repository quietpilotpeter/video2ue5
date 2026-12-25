"""Offline viewer of real frames and matched UE trials, with decoded visual decisions."""
from pathlib import Path
import argparse
from languages import add_language, localize_template
import json
from light_data import load_job, read, require
from light_calibrate import sha
from light_report import preview


def pack(title, job, report, vote_path):
    spec,base=load_job(job)
    raw=read(report)
    require(raw["action"]=="compare" and raw["job_sha256"]==sha(job),"Select matching verification")
    rows={r["id"]:r for r in spec["frames"] if r["split"]=="test"}
    require(list(rows)==[r["id"] for r in raw["frames"]],"Different views")
    votes={}
    if vote_path!="-":
        audit=read(vote_path)
        require(audit["job_sha256"]==sha(job) and audit["report_sha256"]==sha(report),"Unmatched visual review")
        votes={r["id"]:r for r in audit["frames"]}
        require(set(votes)==set(rows),"Incomplete review")
        raw["decision"]=audit["decision"]
    raw.update(name=title,notes=spec.get("visual_notes",""),fit=sum(r["split"]=="fit" for r in spec["frames"]),
               level=spec.get("level","").split("/")[-1],priority=spec.get("review_first",[]))
    attrs={"real":"real","base":"ue","old":"previous","new":"corrected"}
    label={v:k for k,v in attrs.items()}
    for frame in raw["frames"]:
        src=rows[frame["id"]]
        frame["images"]={}
        for name in ["real",*frame["scores"]]:
            path=base/src[attrs[name]]
            require(frame["files"][name]==sha(path),"Preview source changed since verification")
            frame["images"][name],frame["size"]=preview(path)
        if votes:
            verdict=votes[frame["id"]].copy()
            frame["vote"]=dict(best=[label[k] for k in verdict["best"]],
                               reject=[label[k] for k in verdict["reject"]],
                               labels={k:label[v] for k,v in (verdict.get("labels") or {}).items()},
                               reason=verdict["reason"])
    return raw


if __name__=="__main__":
    opt=argparse.ArgumentParser(description=__doc__)
    add_language(opt)
    opt.add_argument("out",type=Path)
    opt.add_argument("--scene",nargs=4,action="append",required=True,
                     metavar=("TITLE","JOB","VERIFICATION","REVIEW_OR_DASH"))
    opt.add_argument("--first",help="Show this first-scene frame initially",type=int)
    opt.add_argument("--reviewer")
    args=opt.parse_args()
    data=dict(scenes=[pack(*a) for a in args.scene],first=args.first,reviewer=args.reviewer)
    if args.first is not None:
        require(args.first in [r["id"] for r in data["scenes"][0]["frames"]],"Initial frame not present")
    body=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    source=Path(__file__).resolve().parents[1]/"assets/light_compare.html"
    with args.out.open("x",encoding="utf8") as fp:
        fp.write(localize_template(source.read_text(encoding="utf8"), args.lang).replace("__DATA__",body))
    print(args.out, [len(a['frames']) for a in data["scenes"]])
