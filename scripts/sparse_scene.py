"""Convert one registered pycolmap part to editable markers and an ordered camera inspection reel."""
from pathlib import Path
import argparse
import json

import numpy as np
import pycolmap as co
from build_scene import validate, require


def sparse(folder, number, limit):
    report = json.loads((folder/"report.json").read_text(encoding="utf8"))
    part = next((v for v in report["parts"] if v["folder"] == f"part_{number}"), None)
    require(part is not None and 3 <= limit <= 3000, "Check --part and --points")
    poses = json.loads((folder/part["folder"]/"keyposes.json").read_text(encoding="utf8"))
    model = co.Reconstruction(str(folder/"sparse"/str(number)))
    frames = part["registered"]
    centres, rotations, f = [np.asarray(values) for values in zip(*(poses[i] for i in frames))]
    require(np.ptp(f) < .01, "This preview assumes constant focal length")
    # Rebase in a right-handed space. First camera looks along +Y, its up vector becomes +Z.
    right, down, front = rotations[0].T
    basis = np.stack([right, front, -down])
    points = sorted(model.points3D.items(), key=lambda kv: (-kv[1].track.length(), kv[1].error, kv[0]))
    xyz = np.array([v.xyz for _, v in points])
    dist = np.linalg.norm(xyz-np.median(centres, axis=0), axis=1)
    scale = 4./float(np.median(dist))
    origin = centres[0]
    eyes = ((centres-origin) @ basis.T)*scale
    dots = ((xyz-origin) @ basis.T)*scale
    valid = np.flatnonzero((dist*scale < 25.) & (dist*scale > .05))
    # Sample across track lengths rather than clustering around the most textured object.
    sample = np.linspace(0, len(valid)-1, min(limit, len(valid)), dtype=int)
    pieces = []
    for j in valid[sample]:
        key, point = points[j]
        col = "".join(f"{int(round(int(channel)/51)*51):02x}" for channel in point.color)
        pieces.append(dict(name=f"P_{key}", shape="box", rgb=col, p=dots[j].tolist(),
                           rot=[0, 0, 0], size=[.033]*3))
    w, h = report["keyframe_size"]
    data = dict(version=1, fps=6, width=w, height=h, focal=float(f[0]*w/960), objects=pieces,
                target=[0, 50, 0], eyes=eyes.tolist(), rotations=(basis@rotations).tolist(),
                source_indices=frames, source_fps=report["fps"], arbitrary_scale=scale,
                note="Unscaled sparse review. One frame per registered pose. Gaps are skipped.")
    return validate(data)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("solve", type=Path)
    p.add_argument("--part", type=int, required=True)
    p.add_argument("--points", type=int, default=500)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    data = sparse(a.solve, a.part, a.points)
    with a.out.open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
    print(len(data["objects"]), "markers,", len(data["eyes"]), "poses, arbitrary scale")
