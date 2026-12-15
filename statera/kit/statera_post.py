#!/usr/bin/env python3
"""Statera Sigma social post renderer.

Usage:
  python3 -I statera_post.py BANK.json POST_ID OUT_DIR

Reads one post from the bank and writes:
  kind "png"  -> OUT_DIR/<id>.png  (1080x1350, Instagram feed post)
  kind "anim" -> OUT_DIR/<id>.mp4  (1080x1920 Reel, ~9 s, silent)
                 OUT_DIR/<id>.gif  (540x960 animated GIF for web / sharing)
                 OUT_DIR/<id>_cover.png (last frame, for the Reel cover)

Headline words wrapped in *stars* are drawn in gold.
"""
import json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

MONT = "/usr/share/fonts/truetype/google-fonts/ofl/montserrat/Montserrat[wght].ttf"
SANS = "/usr/share/fonts/truetype/google-fonts/ofl/sourcesans3/SourceSans3[wght].ttf"

DARK = (22, 58, 45)        # #163A2D
DARK2 = (30, 77, 59)       # #1E4D3B
CREAM = (245, 239, 227)    # #F5EFE3
GOLD = (212, 170, 58)      # #D4AA3A
MUTED = (190, 205, 195)

_cache = {}
def font(path, size, wght):
    k = (path, size, wght)
    if k not in _cache:
        f = ImageFont.truetype(path, size)
        try:
            f.set_variation_by_axes([wght])
        except Exception:
            pass
        _cache[k] = f
    return _cache[k]

def spaced(d, xy, text, f, fill, track):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + track
    return x

def spaced_w(d, text, f, track):
    return sum(d.textlength(c, font=f) + track for c in text) - track

def wrap(d, words, f, maxw):
    lines, cur = [], []
    for w in words:
        test = " ".join(x.replace("*", "") for x in cur + [w])
        if cur and d.textlength(test, font=f) > maxw:
            lines.append(cur); cur = [w]
        else:
            cur.append(w)
    if cur: lines.append(cur)
    return lines

def ease(p):
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3

def blend(c, a, bg=DARK):
    return tuple(int(bg[i] + (c[i] - bg[i]) * a) for i in range(3))

def background(W, H):
    im = Image.new("RGB", (W, H), DARK)
    d = ImageDraw.Draw(im)
    # soft diagonal lighter band
    for i in range(0, H, 4):
        a = max(0.0, 1 - abs(i - H * 0.35) / (H * 0.6)) * 0.35
        d.rectangle([0, i, W, i + 4], fill=blend(DARK2, a))
    # faint gold rings, bottom right
    for r, a in ((W * 0.55, 0.10), (W * 0.42, 0.07), (W * 0.29, 0.05)):
        cx, cy = W * 1.02, H * 0.98
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=blend(GOLD, a, DARK), width=3)
    return im

def layout(post, W, H, sizes=(112, 104, 96, 88, 80, 72)):
    """Compute every element's position once; frames only vary opacity/offset."""
    m = 96
    maxw = W - 2 * m
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    els = []
    # header wordmark
    fw1, fw2 = font(MONT, 40, 800), font(MONT, 40, 600)
    els.append(("wordmark", m, m))
    y = m + 40 + 60
    # eyebrow
    if post.get("eyebrow"):
        els.append(("eyebrow", m, y, post["eyebrow"].upper()))
        y += 34 + 36
    # headline: shrink to fit at most 4 lines
    words = post["headline"].split()
    for size in sizes:
        fh = font(MONT, size, 800)
        lines = wrap(tmp, words, fh, maxw)
        if len(lines) <= 4: break
    lh = int(size * 1.12)
    gold = False
    for i, ln in enumerate(lines):
        els.append(("head", m, y, ln, size, i, gold))
        for w in ln:
            if w.startswith("*"): gold = True
            if w.rstrip(".,?!:").endswith("*") or w.endswith("*"): gold = False
        y += lh
    y += 34
    # sub
    if post.get("sub"):
        fs = font(SANS, 46, 400)
        for ln in wrap(tmp, post["sub"].split(), fs, maxw):
            els.append(("sub", m, y, " ".join(ln)))
            y += 60
        y += 30
    # bullets
    for i, b in enumerate(post.get("bullets", [])):
        fb = font(SANS, 44, 600)
        blines = wrap(tmp, b.split(), fb, maxw - 90)
        els.append(("bullet", m, y, [" ".join(l) for l in blines], i + 1))
        y += 58 * len(blines) + 30
    # CTA
    if post.get("cta"):
        y += 20
        els.append(("cta", m, y, post["cta"]))
        y += 110
    content_h = y - (m + 100)
    els.append(("footer", m, H - m - 20, post.get("footer", "www.staterasigma.com")))
    return els, content_h

def draw_frame(base, els, post, W, H, t, shift):
    """t: seconds into the animation (None = everything visible)."""
    im = base.copy()
    d = ImageDraw.Draw(im)
    # reveal schedule
    sched, k = {}, 0.4
    for idx, e in enumerate(els):
        if e[0] in ("wordmark", "footer"):
            sched[idx] = 0.0
        elif e[0] == "eyebrow":
            sched[idx] = 0.2
        elif e[0] == "head":
            sched[idx] = k; k += 0.35
        elif e[0] == "sub":
            sched[idx] = k; k += 0.25
        elif e[0] == "bullet":
            k += 0.25; sched[idx] = k; k += 0.55
        elif e[0] == "cta":
            k += 0.3; sched[idx] = k; k += 0.5
    for idx, e in enumerate(els):
        p = 1.0 if t is None else ease((t - sched[idx]) / 0.6)
        if p <= 0: continue
        dy = int((1 - p) * 40)
        kind = e[0]
        if kind == "wordmark":
            x = spaced(d, (e[1], e[2]), "STATERA", font(MONT, 40, 800), blend(CREAM, p), 3)
            spaced(d, (x + 16, e[2]), "SIGMA", font(MONT, 40, 600), blend(GOLD, p), 3)
            d.rectangle([e[1], e[2] + 62, e[1] + 120, e[2] + 66], fill=blend(GOLD, p))
        elif kind == "eyebrow":
            spaced(d, (e[1], e[2] + shift + dy), e[3], font(MONT, 32, 700), blend(GOLD, p), 5)
        elif kind == "head":
            _, x, y, words, size, _i, _g = e
            fh = font(MONT, size, 800)
            gold = e[6]
            for w in words:
                if w.startswith("*"): gold = True
                col = GOLD if gold else CREAM
                if w.endswith("*") or w.rstrip(".,?!:").endswith("*"): gold = False
                clean = w.replace("*", "")
                d.text((x, y + shift + dy), clean, font=fh, fill=blend(col, p))
                x += d.textlength(clean + " ", font=fh)
        elif kind == "sub":
            d.text((e[1], e[2] + shift + dy), e[3], font=font(SANS, 46, 400), fill=blend(MUTED, p))
        elif kind == "bullet":
            _, x, y, blines, n = e
            yy = y + shift + dy
            d.ellipse([x, yy + 4, x + 56, yy + 60], fill=blend(GOLD, p))
            num = str(n); fn = font(MONT, 30, 800)
            d.text((x + 28 - d.textlength(num, font=fn) / 2, yy + 13), num, font=fn, fill=DARK)
            for j, ln in enumerate(blines):
                d.text((x + 90, yy + 2 + 58 * j), ln, font=font(SANS, 44, 600), fill=blend(CREAM, p))
        elif kind == "cta":
            _, x, y, txt = e
            fc = font(MONT, 38, 700)
            w = spaced_w(d, txt, fc, 1) + 96
            yy = y + shift + dy
            d.rounded_rectangle([x, yy, x + w, yy + 90], radius=45, fill=blend(GOLD, p))
            spaced(d, (x + 48, yy + 22), txt, fc, blend(DARK, 1, blend(GOLD, p)), 1)
        elif kind == "footer":
            d.text((e[1], e[2]), e[3], font=font(SANS, 36, 600), fill=blend(MUTED, p * 0.9))
    return im

def fit(post, W, H):
    avail = H - 96 - 100 - 96 - 90   # header, footer and gaps
    allsizes = (112, 104, 96, 88, 80, 72, 66, 60)
    for i in range(len(allsizes)):
        els, ch = layout(post, W, H, allsizes[i:])
        if ch <= avail:
            break
    return els, ch, max(0, (avail - ch) // 2)

def render(post, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    pid = post["id"]
    if post["kind"] == "png":
        W, H = 1080, 1350
        els, ch, shift = fit(post, W, H)
        im = draw_frame(background(W, H), els, post, W, H, None, shift)
        out = os.path.join(out_dir, pid + ".png")
        im.save(out)
        return [out]
    # animated reel
    W, H, fps, dur = 1080, 1920, 15, 9.0
    els, ch, shift = fit(post, W, H)
    base = background(W, H)
    mp4 = os.path.join(out_dir, pid + ".mp4")
    gif = os.path.join(out_dir, pid + ".gif")
    cover = os.path.join(out_dir, pid + "_cover.png")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                           "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
                           "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", "30",
                           "-c:a", "aac", "-movflags", "+faststart", mp4], stdin=subprocess.PIPE)
    gif_frames = []
    n = int(dur * fps)
    for i in range(n):
        fr = draw_frame(base, els, post, W, H, i / fps, shift)
        ff.stdin.write(fr.tobytes())
        if i % 2 == 0:
            gif_frames.append(fr.resize((540, 960), Image.LANCZOS).quantize(colors=64))
        if i == n - 1:
            fr.save(cover)
    ff.stdin.close(); ff.wait()
    gif_frames[0].save(gif, save_all=True, append_images=gif_frames[1:],
                       duration=int(2000 / fps), loop=0)
    return [mp4, gif, cover]

if __name__ == "__main__":
    bank, pid, out = sys.argv[1], sys.argv[2], sys.argv[3]
    posts = {p["id"]: p for p in json.load(open(bank))["posts"]}
    for f in render(posts[pid], out):
        print(f)
