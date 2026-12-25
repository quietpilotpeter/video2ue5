"""Generate a local, synchronized comparison player from existing clean CFR video plates."""
import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
from urllib.parse import quote

from languages import LANGUAGES, add_language, localize_template
from footage import checked_plate, require


def chapters(rows, count):
    items = []
    for raw in rows:
        k, pct, label = raw.split(",", 2)
        pos, pct = int(k), float(pct)
        require(0 <= pos < count and 0 <= pct <= 100 and label.strip(), f"Invalid marker {raw}")
        items.append([pos, label.strip(), pct])
    items.sort(key=lambda x: x[0])
    if not items or items[0][0] != 0:
        items.insert(0, [0, "Start", 50])
    require(len({s[0] for s in items}) == len(items), "Duplicate marker index")
    return items


def read_labels(path, frames):
    """Store optional localized captions by field and frame, never by text substitution."""
    if path is None:
        return {}
    labels = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(labels, dict) and labels and set(labels) <= set(LANGUAGES[1:]), "Expected en or zh-CN")
    for entry in labels.values():
        require(isinstance(entry, dict) and set(entry) <= {"title", "leftLabel", "rightLabel", "note", "chapters"},
                "Unknown player field")
        for name, value in entry.items():
            if name == "chapters":
                require(isinstance(value, dict) and set(value) <= {str(k) for k in frames},
                        "Each translated chapter needs a matching --mark")
                require(all(isinstance(v, str) and v.strip() for v in value.values()), "Expected chapter names")
            else:
                require(isinstance(value, str) and (name == "note" or value.strip()), "Expected caption text")
    return labels


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("real", type=Path)
    p.add_argument("render", type=Path)
    p.add_argument("--previous", type=Path)
    p.add_argument("--checks", type=Path, help="Shared video checks directory or a sealed local plan.json")
    p.add_argument("--movie", type=Path, help="Optional link to separate finished comparison")
    p.add_argument("--title")
    p.add_argument("--left")
    p.add_argument("--right")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fps", type=Fraction, default=Fraction(30))
    p.add_argument("--mark", action="append", default=[], metavar="FRAME,PERCENT,NAME")
    p.add_argument("--start", type=int, default=0, help="Initial marker's zero-based frame")
    p.add_argument("--note")
    add_language(p)
    p.add_argument("--labels", type=Path, help="Optional en / zh-CN title, sides, note and chapter names as JSON")
    a = p.parse_args()
    output = a.out.resolve()
    require(a.fps > 0 and output.suffix.lower() == ".html", "Check frame rate and .html path")
    require(not output.exists(), "Choose a new page name")
    def url(path):
        if not path:
            return None
        path = path.resolve(strict=True)
        try:
            return quote(Path(os.path.relpath(path, output.parent)).as_posix(), safe="/")
        except ValueError as exc:
            raise ValueError("Put clips and player on the same drive for relative URLs") from exc
    inputs = [a.real, a.render] + ([a.previous] if a.previous else [])
    require(len(set(x.resolve(strict=True) for x in inputs)) == len(inputs), "Use different comparison clips")
    base = None
    for path in inputs:
        info = checked_plate(path, a.fps, base["size"] if base else None,
                             base["decoded"] if base else None, checks=a.checks)
        require(info["codec"] == "h264" and info["rotation_degrees"] == 0
                and info["first_pts"] == 0 and path.suffix.lower() == ".mp4",
                f"Use normalized, upright zero-based H.264 MP4s for this player: {path}")
        if base is None:
            base = info
        if path == a.render:
            sound = bool(info["audio_tracks"])
    pts = chapters(a.mark, base["decoded"])
    require(a.start in [v[0] for v in pts], "--start must coincide with a marker")
    cfg = dict(title=a.title, leftLabel=a.left, rightLabel=a.right, note=a.note, fps=float(a.fps), frames=base["decoded"],
               width=base["size"][0], height=base["size"][1], sound=sound,
               real=url(a.real), current=url(a.render), prev=url(a.previous), movie=url(a.movie),
               pts=pts, start=next(i for i, v in enumerate(pts) if v[0] == a.start))
    src = (Path(__file__).resolve().parents[1]/"assets/player.html").read_text(encoding="utf8")
    require(src.count("/*CONFIG*/null") == 1, "Missing player template marker")
    cfg["labels"] = read_labels(a.labels, [k for k, *_ in pts])
    cfg["autoStart"] = not any(int(row.split(",", 1)[0]) == 0 for row in a.mark)
    src = localize_template(src, a.lang)
    page = src.replace("/*CONFIG*/null", json.dumps(cfg, ensure_ascii=True).replace("<", "\\u003c"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf8") as target:
        target.write(page)
    print(output, base["size"], base["decoded"], "frames", len(pts), "chapters")


if __name__ == "__main__":
    main()
