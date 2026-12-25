"""Register new, flat MRQ frame directories. Validate finished movies before releasing temporary frames."""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
from uuid import uuid4


def require(ok, message):
    if not ok:
        raise ValueError(str(message))


def read(p):
    regular(p)
    return json.loads(p.read_text(encoding="utf-8"))


def write(p, obj):
    with p.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def no_link(p):
    s = p.lstat()
    require(not stat.S_ISLNK(s.st_mode) and not (getattr(s, "st_file_attributes", 0) & 0x400),
            f"Link or reparse point: {p}")
    return s


def directory(p):
    require(p.is_absolute() and p.is_dir() and p.resolve(strict=True) == p, f"Unsafe directory: {p}")
    for parent in (p, *p.parents):
        no_link(parent)
    return p


def regular(p):
    s = no_link(p)
    require(stat.S_ISREG(s.st_mode) and s.st_ino, f"Expected a regular file with stable ID: {p}")
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_nlink]


def fingerprint(p):
    directory(p.parent)
    before = regular(p)
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    require(before == regular(p), f"Changed during hashing: {p}")
    return [*before, h.hexdigest()]


def create(p):
    directory(p.parent)
    require(p.name not in ("", ".", "..") and not p.name.endswith((" ", ".")) and ":" not in p.name, p)
    p.mkdir(exist_ok=False)
    return directory(p)


def validate_series(spec):
    seen = set()
    require(spec["ext"] in ("png", "exr", "jpg") and 1 <= spec["digits"] <= 9, "Invalid frame format")
    for prefix, start, count in spec["series"]:
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", prefix), prefix)
        require(prefix.lower() not in seen, "Use distinct prefixes in each directory")
        seen.add(prefix.lower())
        require(int(start) >= 0 and 0 < int(count) <= 1000000, "Invalid start/count")
    require(seen and set(spec["sample"]).issubset(seen), "Unknown sample prefix")


def register(job, args):
    root = args.cache.absolute()
    require(root != job and job not in root.parents and root not in job.parents, "Separate job and cache")
    spec = dict(cache=str(root), series=args.series, digits=args.digits, ext=args.ext,
                sample=[key.lower() for key in args.sample], token=uuid4().hex)
    validate_series(spec)
    if not job.exists():
        write(create(job)/"run.json", dict(id=uuid4().hex, job=str(job)))
    spec["run"] = run_id(job)
    require(not (job/"plan.json").exists(), "Already planned. Create another run.")
    create(root)  # Never adopt a pre-existing render, project or delivery directory.
    write(root/".video-to-ue5-open.json", spec)
    write(job/("batch-" + spec["token"] + ".json"), spec)
    print(root)


def run_id(job):
    run = read(directory(job)/"run.json")
    require(run["job"] == str(job) and re.fullmatch("[0-9a-f]{32}", run["id"]), "Unrecognized job")
    return run["id"]


def inventory(job):
    run = run_id(job)
    files, samples, caches = {}, set(), set()
    for entry in sorted(job.glob("batch-*.json")):
        spec = read(entry)
        validate_series(spec)
        root = directory(Path(spec["cache"]))
        require(root not in caches and root != job and job not in root.parents and root not in job.parents, root)
        require(spec["run"] == run and entry.name == "batch-" + spec["token"] + ".json"
                and read(root/".video-to-ue5-open.json") == spec, f"Registration mismatch: {root}")
        caches.add(root)
        for prefix, start, count in spec["series"]:
            start, count = int(start), int(count)
            for i in range(count):
                name = f"{prefix}_{start+i:0{spec['digits']}d}.{spec['ext']}"
                p = root/name
                require(p.parent == root and p not in files, p)
                info = regular(p)
                require(info[2] > 0, f"Empty frame: {p}")
                files[p] = info
                if prefix.lower() in spec["sample"] and i in (0, count//2, count-1):
                    samples.add(p)
    require(files, "No registered frames")
    return files, samples, caches


def protect(p, keep):
    s = no_link(p)
    if stat.S_ISDIR(s.st_mode):
        directory(p)
        children = list(p.iterdir())
        for child in children:
            protect(child, keep)
    else:
        keep.add(p)


def classify(files, keep):
    """Only unlink groups whose every hard link is registered and disposable."""
    ids = Counter(tuple(v[:2]) for v in files.values())
    pinned = {tuple(v[:2]) for p, v in files.items() if p in keep or v[-1] != ids[tuple(v[:2])]}
    delete = {p: v for p, v in files.items() if tuple(v[:2]) not in pinned}
    return delete, set(files) - set(delete)


def totals(delete):
    unique = {}
    for p, v in delete.items():
        unique.setdefault(p.anchor, {})[tuple(v[:2])] = v[2]
    return {drive: sum(values.values()) for drive, values in unique.items()}


def plan(job, args):
    from footage import check
    require(not (job/"plan.json").exists(), "Plan already exists")
    files, samples, caches = inventory(job)
    keep = set()
    for path in args.keep:
        p = path.absolute()
        require(p != job and job not in p.parents and p not in job.parents
                and p not in caches and not any(p in c.parents for c in caches), "Use specific source files or subtrees")
        protect(p, keep)
    sources = {p for p in keep if not caches.intersection(p.parents)}
    require(sources, "Specify original sources outside the frame sequences")
    keep.update(samples)
    delete, reserved = classify(files, keep)
    keep.update(reserved)
    movies = {}
    for name, w, h, fps, count, sound in args.movie:
        p = Path(name).absolute()
        require(p.suffix.lower() in (".mp4", ".mov", ".mkv") and p not in movies
                and job not in p.parents and not caches.intersection(p.parents), p)
        require(Fraction(fps) > 0 and int(count) > 0 and sound in ("audio", "silent"), "Bad movie parameters")
        signature = fingerprint(p)
        info = check(p, Fraction(fps), (int(w), int(h)), int(count), sound == "audio")
        require(regular(p) == signature[:5], f"Movie changed: {p}")
        movies[p] = (info, signature)
    require(sources - movies.keys(), "Supply the original source as well as the movies")
    for p in delete:
        magic = {".png": b"\x89PNG\r\n\x1a\n", ".exr": b"\x76\x2f\x31\x01", ".jpg": b"\xff\xd8\xff"}[p.suffix]
        with p.open("rb") as f:
            require(f.read(len(magic)) == magic, f"Unexpected frame format: {p}")
    hashes = {str(p): fingerprint(p) for p in sorted(keep - movies.keys())}
    hashes.update({str(p): sig for p, (_, sig) in movies.items()})
    require(inventory(job)[0] == files, "Render files changed during validation")
    summary = dict(paths=len(delete), unique_bytes=totals(delete), kept_frames=len(reserved), movies=len(movies))
    record = dict(run=run_id(job), verified=[v[0] for v in movies.values()], protected=hashes,
                  delete={str(p): v for p, v in delete.items()}, summary=summary)
    write(job/"plan.json", record)
    write(job/"seal.json", fingerprint(job/"plan.json"))
    print(json.dumps(summary, ensure_ascii=False))


def verify_protected(record):
    for name, sig in record["protected"].items():
        require(fingerprint(Path(name)) == sig, f"Protected file changed: {name}")


def apply(job):
    run = run_id(job)
    if (job/"result.json").exists():
        result = read(job/"result.json")
        require(result["run"] == run, "Mismatched result")
        print(json.dumps(result, ensure_ascii=False))
        return
    require(not (job/"started.json").exists(), "Interrupted run. Review deleted.txt and remaining frames.")
    seal = read(job/"seal.json")
    require(fingerprint(job/"plan.json") == seal, "Plan changed")
    record = read(job/"plan.json")
    require(record["run"] == run and record["verified"] and record["protected"], "Unverified plan")
    verify_protected(record)
    files, samples, caches = inventory(job)
    keep = set(map(Path, record["protected"]))
    delete, reserved = classify(files, keep | samples)
    require(reserved <= keep and {str(p): v for p, v in delete.items()} == record["delete"],
            "Changed frame list, shared link, or replaced file")
    before = {drive: shutil.disk_usage(drive).free for drive in totals(delete)}
    write(job/"started.json", dict(run=run, free=before))
    seen = Counter()
    with (job/"deleted.txt").open("x", encoding="utf-8") as log:
        for p, info in delete.items():  # Regenerated from owned names, never from a text file of arbitrary paths.
            require(p.parent in caches and p.resolve(strict=True) == p, p)
            current = regular(p)
            key = tuple(info[:2])
            require(current[:4] == info[:4] and current[-1] == info[-1] - seen[key], f"Changed before unlink: {p}")
            p.unlink()
            seen[key] += 1
            print(p, file=log, flush=True)
    verify_protected(record)
    result = dict(record["summary"], run=run, protected_verified=len(keep),
                  free_delta={drive: shutil.disk_usage(drive).free-v for drive, v in before.items()})
    write(job/"result.json", result)
    print(json.dumps(result, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    new, dry, commit = [modes.add_parser(a) for a in ("reserve", "plan", "apply")]
    for mode in (new, dry, commit):
        mode.add_argument("job", type=Path)
    new.add_argument("cache", type=Path)
    new.add_argument("--series", nargs=3, action="append", required=True, metavar=("PREFIX", "FIRST", "COUNT"))
    new.add_argument("--digits", type=int, default=5)
    new.add_argument("--ext", choices=["png", "exr", "jpg"], default="png")
    new.add_argument("--sample", action="append", default=[], help="Keep first/middle/last of this prefix")
    dry.add_argument("--movie", nargs=6, action="append", required=True,
                     metavar=("VIDEO", "W", "H", "FPS", "FRAMES", "audio|silent"))
    dry.add_argument("--keep", type=Path, nargs="+", required=True, help="Source files, source trees and linked stills")
    commit.add_argument("--confirm-delete", action="store_true", required=True,
                        help="Release only registered frames after checking plan.json")
    args = parser.parse_args()
    job = args.job.absolute()
    if args.action == "reserve":
        register(job, args)
    elif args.action == "plan":
        plan(job, args)
    else:
        apply(job)


if __name__ == "__main__":
    main()
