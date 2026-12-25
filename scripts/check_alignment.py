"""Compare hand-marked near/far edges and visibility events in synchronized clean views."""
import argparse
import json
import math
from pathlib import Path


def number(x, limit):
    return type(x) in (int, float) and 0 <= x < limit and math.isfinite(x)


def measure_segments(data, width, frames):
    """Sample a shared edge at two fixed columns in each clean plate, y positive down."""
    entries = data.get('segments', [])
    height = data.get('height')
    if not isinstance(entries, list) or (entries and (type(height) is not int or height < 1)):
        raise ValueError("Segments require an array and a positive integer height")
    results, seen = [], set()
    for row in entries:
        if not isinstance(row, list) or len(row) != 8:
            raise ValueError("Expected [name, frame, x0, x1, ref_y0, ref_y1, render_y0, render_y1]")
        label, i, x0, x1, y0, y1, v0, v1 = row
        if (not isinstance(label, str) or not label.strip() or
                type(i) is not int or not 0 <= i < frames or (label.strip(), i) in seen or
                not number(x0, width) or not number(x1, width) or x0 >= x1 or
                not all(number(y, height) for y in (y0, y1, v0, v1))):
            raise ValueError("Segments need a unique name per frame, x0 < x1 and in-frame coordinates")
        seen.add((label.strip(), i))
        ref_angle = math.degrees(math.atan2(y1-y0, x1-x0))
        render_angle = math.degrees(math.atan2(v1-v0, x1-x0))
        results.append(dict(name=label.strip(), frame=i, x0=x0, x1=x1,
                            y0_px=v0-y0, y1_px=v1-y1, reference_deg=ref_angle,
                            render_deg=render_angle, delta_deg=render_angle-ref_angle,
                            opposite_slopes=(y1-y0)*(v1-v0) < 0))
    return sorted(results, key=lambda row: (row['frame'], row['name']))


def check(data, max_error_px=None, max_relative_px=None, max_event_frames=None,
          max_vertical_px=None, max_angle_deg=None):
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    w, n, fps = (data.get(k) for k in ('width', 'frames', 'fps'))
    if (type(w) is not int or w <= 0 or type(n) is not int or n <= 0 or
            not number(fps, math.inf) or not fps):
        raise ValueError("Expected positive integer width and frames, and positive fps")
    segments = measure_segments(data, w, n)
    samples = data.get('samples', [])
    events = data.get('events', [])
    if not isinstance(samples, list) or not isinstance(events, list) or not (events or samples or segments):
        raise ValueError("Supply samples, events or segments as arrays")
    rows, timing, seen, labels = [], [], set(), set()
    for row in samples:
        if (not isinstance(row, list) or len(row) not in (3, 5) or
                type(row[0]) is not int or not 0 <= row[0] < n or row[0] in seen or
                not all(number(x, w) for x in row[1:])):
            raise ValueError("Expected unique [frame, ref_x, render_x, optional far_ref_x, far_render_x]")
        i, a, b, *far = row
        seen.add(i)
        item = dict(frame=i, near_px=b-a)
        if far:
            delta = far[1]-far[0]
            item.update(far_px=delta, relative_px=b-a-delta)
        rows.append(item)
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Expected a named event")
        name, a, b = (event.get(k) for k in ('name', 'reference', 'render'))
        if (not isinstance(name, str) or not name.strip() or name.strip() in labels or
                any(type(i) is not int or not 0 <= i < n for i in (a, b))):
            raise ValueError("Each event needs a unique name and two in-range frame numbers")
        labels.add(name.strip())
        timing.append(dict(name=name.strip(), reference=a, render=b, delta_frames=b-a,
                           delta_seconds=round((b-a)/fps, 6)))
    peaks, failures = {}, []
    for key, values, limit in [
        ('error_px', [abs(r[k]) for r in rows for k in ('near_px', 'far_px') if k in r], max_error_px),
        ('relative_px', [abs(r['relative_px']) for r in rows if 'relative_px' in r], max_relative_px),
        ('event_frames', [abs(t['delta_frames']) for t in timing], max_event_frames),
        ('vertical_px', [abs(q[k]) for q in segments for k in ('y0_px', 'y1_px')], max_vertical_px),
        ('angle_deg', [abs(q['delta_deg']) for q in segments], max_angle_deg),
    ]:
        if values:
            peaks[key] = max(values)
        if limit is not None:
            if not number(limit, math.inf) or not values:
                raise ValueError("A nonnegative limit and measurements are required for "+key)
            if peaks[key] > limit:
                failures.append(key)
    report = dict(width=w, frames=n, fps=fps, samples=sorted(rows, key=lambda r: r['frame']),
                  events=timing, peak_absolute=peaks, exceeded=failures)
    if segments:
        report.update(height=data['height'], segments=segments)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('marks', type=Path)
    p.add_argument('--max-error-px', type=float)
    p.add_argument('--max-relative-px', type=float)
    p.add_argument('--max-event-frames', type=int)
    p.add_argument('--max-vertical-px', type=float)
    p.add_argument('--max-angle-deg', type=float)
    args = p.parse_args()
    result = check(json.loads(args.marks.read_text(encoding='utf-8-sig')),
                   args.max_error_px, args.max_relative_px, args.max_event_frames,
                   args.max_vertical_px, args.max_angle_deg)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(1 if result['exceeded'] else 0)
