"""Compose matched, already graded Rec.709 video plates. Optional pre-rendered coda and stereo soundtrack."""
import argparse
from fractions import Fraction
import math
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from footage import check, checked_plate, require


def curve(n, fps, keys):
    if keys:
        pairs = [(int(k), float(v)) for k, v in (s.split(",") for s in keys)]
        require(all(0 <= k < n and 0 <= v <= 100 for k, v in pairs), "Key out of range")
        require(all(a[0] < b[0] for a, b in zip(pairs, pairs[1:])), "List keys in increasing frame order")
    else:
        # Leave some full-view time on either side. End on the render.
        cycles = max(1, round((n/float(fps)-1.6)/6.2))
        poses = [50]+[100, 0]*cycles
        pairs = list(zip(np.linspace(0, n-1, len(poses)), poses))
    values = np.full(n, pairs[0][1]/100)
    for (l, x), (r, y) in zip(pairs, pairs[1:]):
        times = np.arange(math.ceil(l), math.ceil(r))
        t = (times-l)/(r-l)
        if not keys:
            t = np.clip((t-.09)/.82, 0., 1.)
        values[times] = (x+(y-x)*(.5-.5*np.cos(t*np.pi)))/100
    values[math.ceil(pairs[-1][0]):] = pairs[-1][1]/100
    return values


def overlays(w, h, font_path, left_label, right_label):
    u = min(w/3840, h/2160)
    px = lambda n: max(1, round(n*u))
    font = ImageFont.truetype(font_path, px(65)) if font_path else ImageFont.load_default(size=px(65))
    require(font_path or (left_label.isascii() and right_label.isascii()), "Specify --font for non-ASCII labels")
    def badge(text, color):
        width = max(px(258), math.ceil(font.getlength(text)) + px(120))
        require(width <= w*.44, "Choose a shorter corner label")
        im = Image.new("RGBA", (width, px(122)))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, im.width-1, im.height-1), px(24), fill=(11, 18, 22, 207),
                            outline=(255, 255, 255, 84), width=px(2))
        d.ellipse((px(32), px(50), px(54), px(72)), fill=color)
        x, y, r, b = d.textbbox((0, 0), text, font=font)
        d.text((width/2+px(21)-(r+x)/2, px(61)-(b+y)/2), text, font=font, fill="#fafaf8")
        return np.asarray(im)
    def stamp(dst, source, x, y):
        a = source[:, :, 3:4].astype(np.float32)/255
        roi = dst[y:y+len(source), x:x+source.shape[1]]
        roi[:] = roi*(1-a)+source[:, :, :3]*a
    left = badge(left_label, "#ffd18a")
    right = badge(right_label, "#8fefce")
    im = Image.new("RGBA", (px(128), px(128)))
    d = ImageDraw.Draw(im)
    d.ellipse((px(3), px(3), px(125), px(125)), fill=(18, 28, 32, 236), outline="white", width=px(4))
    for sign in (-1, 1):
        d.line([(px(64+sign*t), px(y)) for t, y in ((14, 48), (29, 64), (14, 80))],
               fill="white", width=px(6))
    grip = np.asarray(im)
    def blend(a, b, fraction):
        x = round(fraction*w)
        out = np.empty_like(b)
        out[:, :x] = a[:, :x]
        out[:, x:] = b[:, x:]
        if x >= left.shape[1]+px(127):
            stamp(out, left, px(99), px(84))
        if w-x >= right.shape[1]+px(127):
            stamp(out, right, w-px(99)-right.shape[1], px(84))
        if 0 < x < w:
            out[:, max(0, x-px(2)):x+px(2)] = 253
            if min(x, w-x) > px(68):
                stamp(out, grip, x-grip.shape[1]//2, (h-len(grip))//2)
        return out
    return blend


def portrait_pair(w, h, font_path, left_label, right_label):
    """Fit both complete upright images on a landscape UHD canvas with labels in the margins."""
    import cv2
    width, height, gap = 3840, 2160, 8
    panel = round(height*w/h)
    margin = width//2-gap-panel
    require(0 < w < h and panel > 0 and margin >= 315,
            "Use tall portrait plates with enough side space for labels")
    backing = Image.new("RGB", (width, height), "#101416")
    d = ImageDraw.Draw(backing)
    for side, (label, ink) in enumerate(((left_label,"#ffd294"),(right_label,"#96e6cb"))):
        require(label and (font_path or label.isascii()), "Pass --font for non-ASCII labels")
        for size in range(82, 29, -2):
            face = ImageFont.truetype(font_path,size) if font_path else ImageFont.load_default(size=size)
            if face.getlength(label) <= margin*.78:
                break
        require(face.getlength(label) <= margin*.78, "Choose a shorter side label")
        x = margin//2 if not side else width-margin//2
        d.rounded_rectangle((x-42,height//2-103,x+42,height//2-96),3,fill=ink)
        d.text((x,height//2),label,font=face,fill="#f3f0eb",anchor="mm")
    template = np.asarray(backing)
    def pair(a,b,_):
        out = template.copy()
        for x,rgb in ((margin,a),(width//2+gap,b)):
            require(rgb.shape == (h,w,3), "Side-by-side input size changed")
            view = out[:,x:x+panel]
            cv2.resize(rgb,(panel,height),dst=view,
                       interpolation=cv2.INTER_AREA if h>height else cv2.INTER_CUBIC)
        return out
    return pair


def frames(path):
    with av.open(str(path)) as src:
        src.streams.video[0].codec_context.thread_count = 4
        for f in src.decode(video=0):
            yield f.to_ndarray(format="rgb24", src_colorspace=1, dst_colorspace=1)


def soundtrack(path, n, total, fps):
    with av.open(str(path)) as src:
        require(src.streams.audio, "Audio track missing")
        chunks = []
        decoded = 0
        for frame in src.decode(audio=0):
            require(frame.sample_rate == 48000 and len(frame.layout.channels) == 2,
                    "Prepare contiguous stereo audio at 48 kHz")
            if frame.pts is not None:
                require(abs(float(frame.pts*frame.time_base)-decoded/48000) < .001,
                        "Align audio to frame zero and remove discontinuities first")
            buf = frame.to_ndarray()
            if not frame.format.is_planar:
                buf = buf.reshape(-1, 2).T
            if buf.dtype.kind == "i":
                buf = buf.astype(np.float32)/float(-np.iinfo(buf.dtype).min)
            require(buf.dtype.kind == "f", "Use signed PCM, AAC or float audio")
            decoded += frame.samples
            chunks.append(buf.astype(np.float32, copy=True))
        require(chunks, "No audio samples")
    audio = np.concatenate(chunks, axis=1)
    count = round(total*48000/fps)
    main = round(n*48000/fps)
    require(min(abs(audio.shape[1]-k) for k in (main, count)) <= 1024, "Use a main-length or full-length soundtrack")
    out = np.zeros((2, count), np.float32)
    end = min(audio.shape[1], count)
    out[:, :end] = audio[:, :end]
    fade = min(2400, end)
    out[:, end-fade:end] *= np.linspace(1, 0, fade)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("real", type=Path)
    p.add_argument("render", type=Path)
    p.add_argument("--tail", type=Path, help="Optional pre-rendered UE showcase clip")
    p.add_argument("--checks", type=Path, help="Shared video checks directory or a sealed local plan.json")
    p.add_argument("--sound", type=Path, help="First audio stream from an aligned stereo file. Omit for silent.")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fps", type=Fraction, default=Fraction(30))
    p.add_argument("--key", action="append", default=[], metavar="FRAME,REAL_PERCENT")
    p.add_argument('--portrait-pair',action='store_true',
                   help='Show two complete portrait clips on a 3840x2160 canvas without a wipe')
    p.add_argument("--font", help="Optional TrueType or OpenType font with the needed glyphs")
    p.add_argument("--left", default="Source")
    p.add_argument("--right", default="UE5")
    p.add_argument('--pan-camera', type=Path, help='Optional motion JSON or manifest for display pan blur on the UE side')
    p.add_argument('--shutter', type=float, default=.3, help='Fraction of a frame for --pan-camera')
    p.add_argument('--preset', default='medium', choices=['veryfast','fast','medium','slow'])
    a = p.parse_args()
    require(not a.portrait_pair or not (a.key or a.tail),
            "A portrait pair cannot use divider keys or a full-width tail")
    rate = a.fps
    require(rate > 0 and a.out.suffix.lower() == ".mp4", "Need positive fps and MP4 output")
    tmp = a.out.with_suffix(".partial.mp4")
    require(not a.out.exists() and not tmp.exists(), "Choose a new file name")
    require(a.real.resolve() != a.render.resolve(), "Use distinct real and rendered clips")
    base = checked_plate(a.real, rate, checks=a.checks)
    size, n = base["size"], base["decoded"]
    w, h = size
    require(min(w, h) >= 300 and not (w%2 or h%2) and n >= 3, "Use even-sized video and at least 3 frames")
    info = [base, checked_plate(a.render, rate, size, n, checks=a.checks)]
    if a.tail:
        info.append(checked_plate(a.tail, rate, size, checks=a.checks))
    for m in info:
        require(not m["rotation_degrees"] and m["first_pts"] == 0 and
                all(m[k] == 1 for k in ("transfer", "matrix", "primaries")),
                "Use upright, zero-based SDR plates tagged BT.709")
    total = n + (info[-1]["decoded"] if a.tail else 0)
    samples = soundtrack(a.sound, n, total, rate) if a.sound else None
    positions = curve(n, rate, a.key)
    blend = (portrait_pair if a.portrait_pair else overlays)(w, h, a.font, a.left, a.right)
    output_size = [3840,2160] if a.portrait_pair else size
    def sequence():
        rendered = frames(a.render)
        if a.pan_camera:
            from pan_shutter import blur_clip
            rendered = blur_clip(rendered, a.pan_camera, w, n, a.shutter)
        for x, left, right in zip(positions, frames(a.real), rendered, strict=True):
            yield blend(left, right, x)
        if a.tail:
            yield from frames(a.tail)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with av.open(str(tmp), "w", format="mp4", options={"movflags": "+faststart"}) as dst:
        v = dst.add_stream("libx264", rate=rate)
        c = v.codec_context
        c.width, c.height = output_size
        c.pix_fmt = "yuv420p"
        c.colorspace = c.color_primaries = c.color_trc = c.color_range = 1
        c.options = {"crf": "14", "preset": a.preset, "g": str(round(rate*2))}
        if samples is not None:
            snd = dst.add_stream("aac", rate=48000)
            snd.codec_context.layout = "stereo"
            snd.codec_context.bit_rate = 224000
            pos = 0
        for i, rgb in enumerate(sequence()):
            f = av.VideoFrame.from_ndarray(rgb, format="rgb24").reformat(format="yuv420p", src_colorspace=1, dst_colorspace=1)
            f.pts, f.time_base = i, 1/rate
            for pkt in v.encode(f):
                dst.mux(pkt)
            if samples is not None:
                while pos < round((i+1)*48000/rate):
                    t = av.AudioFrame.from_ndarray(np.ascontiguousarray(samples[:, pos:pos+1024]), format="fltp", layout="stereo")
                    t.pts, t.sample_rate, t.time_base = pos, 48000, Fraction(1, 48000)
                    pos += t.samples
                    for pkt in snd.encode(t):
                        dst.mux(pkt)
            if i%120 == 0:
                print(i, "/", total, flush=True)
        for stream in ([v, snd] if samples is not None else [v]):
            for pkt in stream.encode():
                dst.mux(pkt)
    check(tmp, rate, output_size, total, samples is not None)
    require(not a.out.exists(), "Output path is now occupied")
    tmp.rename(a.out)
    print(a.out, output_size, total, "frames")


if __name__ == "__main__":
    main()
