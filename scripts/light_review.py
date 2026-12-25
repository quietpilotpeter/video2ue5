"""Create blinded matching sheets and decode visual decisions after review. No uploads or model API calls."""
import argparse
from pathlib import Path
import json
import secrets
import cv2 as cv
import numpy as np
from light_data import require,read,write,load_job
from light_calibrate import sha


def sheets(job,folder,width=720):
    spec,base=load_job(job)
    require(320<=width<=1920,"Choose a review width of 320 to 1920")
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=False)
    keys,template,originals={},[],{}
    def thumb(path,label):
        x=cv.imdecode(np.fromfile(base/path,np.uint8),cv.IMREAD_COLOR)
        require(x is not None,"Unreadable review image")
        im=cv.resize(x,(width,round(width*x.shape[0]/x.shape[1])),interpolation=cv.INTER_AREA)
        h=34
        out=cv.copyMakeBorder(im,h,0,0,0,cv.BORDER_CONSTANT,value=(30,25,22))
        cv.putText(out,label,(10,24),cv.FONT_HERSHEY_SIMPLEX,.60,(236,242,243),1,cv.LINE_AA)
        return out
    for row in spec["frames"]:
        if row["split"]!="test":continue
        i=row["id"]
        choices=["ue","corrected"]+(["previous"] if "previous" in row else [])
        secrets.SystemRandom().shuffle(choices)
        key=dict(zip("ABC",choices))
        keys[str(i)]=key
        originals[str(i)]={k:sha(base/row[k]) for k in ["real",*choices]}
        images=[thumb(row["real"],"Reference   /   "+str(i))]
        images.extend(thumb(row[k],label) for label,k in key.items())
        if len(images)==3:
            images.append(np.full_like(images[0],24))
        page=np.vstack([np.hstack(images[:2]),np.hstack(images[2:])])
        ok,buf=cv.imencode(".jpg",page,[cv.IMWRITE_JPEG_QUALITY,96])
        require(ok,"Could not encode contact sheet")
        buf.tofile(folder/f"view_{i:05}.jpg")
        template.append(dict(id=i,best=[],reject=[],reason=""))
    require(keys,"No review frames")
    write(folder/"votes.json",template)
    write(folder.parent/(folder.name+"_key.json"),dict(manifest=sha(job),map=keys,originals=originals,
          images={p.name:sha(p) for p in folder.glob("view_*.jpg")}))


def decide(job,report,folder,votes):
    key=read(folder.parent/(folder.name+"_key.json"))
    metrics=read(report)
    require(metrics["action"]=="compare" and key["manifest"]==metrics["job_sha256"]==sha(job),"Manifest mismatch")
    require({str(r["id"]) for r in metrics["frames"]}==set(key["map"]),"Different set of test frames")
    if "originals" in key:
        names={"base":"ue","old":"previous","new":"corrected","real":"real"}
        for r in metrics["frames"]:
            require({names[k]:v for k,v in r["files"].items()}==key["originals"][str(r["id"])],
                    "Review did not use the measured images")
    require(all(sha(folder/name)==digest for name,digest in key["images"].items()),"Review images changed")
    panel=read(votes)
    require(len(panel)==len(key["map"]) and {str(r["id"]) for r in panel}==set(key["map"]),"Missing or duplicate votes")
    result=[]
    for row in panel:
        labels=key["map"][str(row["id"])]
        require(row["reason"].strip() and row["best"] and set(row["best"]).isdisjoint(row["reject"])
                and set(row["best"]+row["reject"])<=set(labels),"Complete each visual review first")
        result.append(dict(id=row["id"],labels=labels,best=[labels[k] for k in row["best"]],
                           reject=[labels[k] for k in row["reject"]],reason=row["reason"]))
    veto=[r["id"] for r in result if "corrected" in r["reject"]]
    worse=[r["id"] for r in result if "ue" in r["best"] and "corrected" not in r["best"]]
    lost=[r["id"] for r in result if "corrected" not in r["best"]]
    ties=[r["id"] for r in result if "corrected" in r["best"] and len(r["best"])>1]
    flags=metrics["flags"]
    return dict(job_sha256=key["manifest"],report_sha256=sha(report),votes_sha256=sha(votes),
                frames=result,visual_veto=veto,prefer_original=worse,other_preferred=lost,ties=ties,
                decision="review_or_retain_original" if flags or veto or lost or len(ties)==len(result)
                else "candidate_for_motion_test")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("job",type=Path)
    cli.add_argument("folder",type=Path)
    cli.add_argument("--width",type=int,default=720)
    cli.add_argument("--decode",nargs=3,metavar=("COMPARISON","VOTES","OUTPUT"),type=Path)
    args=cli.parse_args()
    if args.decode:
        metrics,votes,out=args.decode
        write(out,decide(args.job,metrics,args.folder,votes))
    else:
        sheets(args.job,args.folder,args.width)
