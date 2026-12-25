"""Make an offline synchronized still comparison. References existing PNG/JPEG/WebP files."""
import argparse
from languages import add_language, localize_template
import json
import math
import os
from pathlib import Path
from urllib.parse import quote

from PIL import Image


def source(path, out):
    try:
        return quote(Path(os.path.relpath(path, out.parent)).as_posix(), safe="/")
    except ValueError:  # Windows files on another drive
        return path.as_uri()


def rect(values, w, h, label):
    x, y, width, height = map(float, values)
    if (not all(map(math.isfinite, (x, y, width, height))) or
            x < 0 or y < 0 or width <= 0 or height <= 0 or
            x + width > w + 1e-8 or y + height > h + 1e-8):
        raise ValueError(f"{label}: invalid rectangle, expected x y width height within {w} × {h}")
    return [x,y,width,height]


def build(args):
    out = args.out.resolve()
    if out.suffix.lower() != ".html" or out == TEMPLATE.resolve():
        raise ValueError("use a separate .html destination")
    if out.exists() or args.out.is_symlink():
        raise ValueError("choose a fresh HTML destination")
    if len(args.view) < 2:
        raise ValueError("provide at least two --view entries")
    views, regions = [], [dict(name="", box=[0,0,1,1])]
    for spec in args.view:
        if len(spec) not in (3, 6):
            raise ValueError("--view needs a label, path, and full or x y width height")
        label, filename, *bounds = spec
        if not label.strip():
            raise ValueError("give each image a label")
        path = Path(filename).resolve(strict=True)
        if not path.is_file() or path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            raise ValueError("use a PNG, JPEG or WebP file")
        if path == out:
            raise ValueError("output conflicts with a source")
        with Image.open(path) as image:
            if image.format not in ("PNG", "JPEG", "WEBP") or getattr(image,"is_animated",False):
                raise ValueError(f"{label}: expected a PNG, JPEG or WebP still")
            image.load()
            w,h = image.size
            if image.getexif().get(274,1) in (5,6,7,8):
                w,h = h,w
        box = [0,0,w,h] if bounds == ["full"] else rect(bounds,w,h,label)
        if not views:
            aspect = box[2] / box[3]
        if not math.isclose(box[2]/box[3], aspect, rel_tol=0.0001):
            raise ValueError(f"{label}: view aspect mismatch, align the crops first")
        views.append(dict(name=label, url=source(path,out), size=[w,h], box=box))
    for label,*bounds in args.region:
        if not label.strip():
            raise ValueError("give each region a label")
        regions.append(dict(name=label, box=rect(bounds,1,1,label)))
    if getattr(args, "paired_labels", False):
        for item in views + regions[1:]:
            names = item["name"].split(" · ")
            if len(names) != 2 or not all(x.strip() for x in names):
                raise ValueError("Use paired captions in the form English · 中文")
            item["name"], item["zh"] = names
    data = json.dumps(dict(views=views, regions=regions, aspect=aspect), ensure_ascii=False)
    template = localize_template(TEMPLATE.read_text(encoding="utf-8"), getattr(args, "lang", "auto"))
    html = template.replace("__DETAIL_DATA__", data.replace("<", "\\u003c"))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as stream:
        stream.write(html)
    print(out)


TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "detail_compare.html"
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    add_language(parser)
    parser.add_argument("--paired-labels", action="store_true", help="Read all labels as English · 中文")
    parser.add_argument("--view", nargs="+", action="append", required=True, metavar="VIEW",
                        help="label file full OR label file x y width height (oriented source pixels)")
    parser.add_argument("--region", nargs=5, action="append", default=[], metavar=("NAME","X","Y","W","H"),
                        help="named region in fractional coordinates of the aligned view")
    parser.add_argument("--out", type=Path, required=True, help="local HTML, keep images alongside")
    try:
        build(parser.parse_args())
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        parser.error(str(exc))
