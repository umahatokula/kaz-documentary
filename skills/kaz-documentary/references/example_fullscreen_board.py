"""Worked example: the Garang test minute (blueprint theme). A board with five full-screen scenes that leave from and
return to pinned cards. Pictures: <episode>/img/fs_*.jpg with their _depth.png. See fullscreen-scenes.md."""
import os, sys
import numpy as np, cv2, math, sys, subprocess, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import fullscreen as FS
from hd import SD, SFont, KS, PXW, PXH, MONO, SERIF   # resolution layer: see hd.py

A = os.environ.get("KAZ_ASSETS", os.path.dirname(os.path.abspath(__file__))) + "/img/"
IMG = {k: A + f"fs_{k}.jpg" for k in ("heli", "cockpit", "pilot", "clearing", "clouds")}
W, H, FPS = 1920, 1080, 30
DUR = 60.0
RED = (208, 49, 45)
WW, WH = 5000, 4100
R = 2.0  # card pixels per world unit

def font(p, s): return ImageFont.truetype(p, int(s))
def clamp(x, a=0, b=1): return max(a, min(b, x))
def ss(x): x = clamp(x); return x * x * (3 - 2 * x)
def ease(x): x = clamp(x); return 4*x*x*x if x < .5 else 1 - (-2*x+2)**3/2
def backout(x, s=1.7): x = clamp(x) - 1; return 1 + (s+1)*x**3 + s*x**2

# ---------- background world ----------
rng = np.random.default_rng(1)
GX, GY, GS = 1050, 450, 320                     # map origin and world px per degree
PROJ = lambda lo, la: (GX + (lo - 28) * GS, GY + (7 - la) * GS)
def build_bg():
    import themes, hd
    bg = themes.base_layer(WH, WW)
    gj = os.environ.get("KAZ_GEO", os.path.join(hd.TK, "countries.geojson"))
    themes.draw_geo_map(bg, PROJ, GX, GY, 9*GS, 10*GS, gj, highlight="UGA")
    pil = Image.fromarray(cv2.cvtColor(np.clip(bg, 0, 255).astype(np.uint8), cv2.COLOR_BGR2RGB)); d = ImageDraw.Draw(pil)
    for txt, lo, la, sz in (("UGANDA", 31.6, 1.6, 120), ("SOUTHERN SUDAN", 29.5, 6.0, 100), ("KENYA", 35.2, 1.0, 90)):
        d.text(PROJ(lo, la), txt, font=font(SERIF, sz), fill=themes.label_color())
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
RWA, CRA, NEW = PROJ(30.9, -.2), PROJ(33.75, 3.92), PROJ(33.80, 4.08)

# ---------- cards ----------
def make_card(path, wworld, border=14, crop=None, gray=False):
    im = Image.open(path).convert("RGB")
    if crop: im = im.crop(crop)
    if gray: im = im.convert("L").convert("RGB")
    pw = int(wworld * R); ph = int(im.height * pw / im.width)
    im = im.resize((pw, ph), Image.LANCZOS)
    b = int(border * R); pad = int(50 * R)
    cw, ch = pw + 2*b, ph + 2*b
    c = Image.new("RGBA", (cw + 2*pad, ch + 2*pad), (0, 0, 0, 0))
    sh = Image.new("L", c.size, 0); ImageDraw.Draw(sh).rectangle([pad, pad + 16*R, pad+cw, pad+ch+16*R], fill=130)
    sh = sh.filter(ImageFilter.GaussianBlur(14*R))
    c.paste((0, 0, 0, 255), (0, 0), sh)
    paper = Image.new("RGBA", (cw, ch), (234, 227, 210, 255))
    paper.paste(im, (b, b))
    c.alpha_composite(paper, (pad, pad))
    a = np.array(c); return cv2.cvtColor(a, cv2.COLOR_RGBA2BGRA)

def make_paper(lines, wworld, hworld):
    pw, ph = int(wworld*R), int(hworld*R); pad = int(50*R)
    c = Image.new("RGBA", (pw+2*pad, ph+2*pad), (0, 0, 0, 0))
    sh = Image.new("L", c.size, 0); ImageDraw.Draw(sh).rectangle([pad, pad+16*R, pad+pw, pad+ph+16*R], fill=130)
    c.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(14*R)))
    p = Image.new("RGBA", (pw, ph), (228, 218, 196, 255)); d = ImageDraw.Draw(p)
    for i in range(0, ph, int(26*R)): d.line([(0, i), (pw, i)], fill=(205, 196, 176), width=2)
    y = 40*R
    for txt, sz in lines:
        d.text((36*R, y), txt, font=font(MONO, sz*R), fill=(40, 36, 32)); y += sz*R*1.7
    c.alpha_composite(p, (pad, pad))
    return cv2.cvtColor(np.array(c), cv2.COLOR_RGBA2BGRA)

def make_stamp(text):
    f = font(SERIF, 120*R); tw = f.getbbox(text)[2] + 60*R; th = 170*R
    c = Image.new("RGBA", (int(tw), int(th)), (0, 0, 0, 0)); d = ImageDraw.Draw(c)
    d.rectangle([6*R, 6*R, tw-6*R, th-6*R], outline=RED+(235,), width=int(9*R))
    d.text((30*R, 12*R), text, font=f, fill=RED+(235,))
    a = np.array(c); noise = rng.random(a.shape[:2]) > .22; a[..., 3] = a[..., 3] * noise
    return cv2.cvtColor(a, cv2.COLOR_RGBA2BGRA)

# card: key -> (img, center world, rot deg, appear time)
CARDS = []
def add(img, cx, cy, rot, t0): CARDS.append(dict(img=img, c=(cx, cy), rot=rot, t0=t0))

# ---------- timeline ----------
# camera keys: t, cx, cy, zoom, rot
K = [(0, 2060, 2640, 1.15, -1), (2.2, 2080, 2600, 1.2, -1),
     (4.4, 2480, 2060, .62, 0), (6.3, 2500, 2040, .65, 0),
     (7.4, 900, 1050, 1.2, -1.5), (9.6, 900, 1050, 1.4, -1),
     (12.4, 3010, 1430, 3.0, 0), (18.4, 3010, 1430, 3.0, 0), (22.6, 2985, 1420, 3.3, 0),
     (23.8, 1160, 2060, 1.0, 1), (26.0, 1160, 2060, 1.06, 1), (31.6, 1120, 2060, 1.0, 1),
     (32.6, 950, 3250, 1.05, 0), (41.3, 950, 3250, 1.2, 0),
     (42.2, 4120, 2000, 1.25, 1), (43.4, 4120, 2000, 1.4, 1), (45.0, 4120, 2900, 1.25, -1), (52.8, 4120, 2900, 1.25, -1),
     (53.7, 3250, 3560, 1.2, 0), (56.6, 3250, 3560, 1.3, 0),
     (58.4, 2500, 2080, .43, 0), (DUR, 2500, 2080, .42, 0)]
def cam(t):
    for i in range(len(K)-1):
        a, b = K[i], K[i+1]
        if a[0] <= t <= b[0]:
            u = ease((t-a[0])/(b[0]-a[0]))
            # zoom interpolate in log space
            z = math.exp(math.log(a[3]) + (math.log(b[3])-math.log(a[3]))*u)
            return (a[1]+(b[1]-a[1])*u, a[2]+(b[2]-a[2])*u, z, a[4]+(b[4]-a[4])*u)
    return K[-1][1:]

# tags: world anchor, text, t0, offset(screen px)
TAGS = [(RWA, "RWAKITURA", .9, (60, 60)), (PROJ(32.3, 2.0), "ROUTE AND LOCATIONS APPROXIMATE", 3.8, (70, 60)), (NEW, "NEW SITE", 3.0, (-230, -90)),
        ((900, 790), "Mi-172 HELICOPTER", 7.2, (-160, -60)),
        (CRA, "CRASH SITE: ZULIA RANGE", 18.7, (-560, 60)), (NEW, "NEW SITE", 19.0, (60, -110)),
        (((CRA[0]+NEW[0])/2, (CRA[1]+NEW[1])/2), "ABOUT 11 MILES", 19.3, (110, 10))]
LINES = [(CRA, NEW, 19.2, .7, "string"), ((1300, 1050), CRA, 56.9, .8, "string"), (CRA, (3720, 2000), 57.1, .8, "string"), (CRA, (3720, 2850), 57.3, .8, "string")]
ROUTE = [RWA, PROJ(31.8, 1.2), PROJ(32.8, 2.8), CRA]
ELLS = [(CRA, 22, 18, 18.6, .4)]

def to_screen(p, C):
    cx, cy, z, r = C; a = math.radians(-r)
    x, y = (p[0]-cx)*z, (p[1]-cy)*z
    return (x*math.cos(a) - y*math.sin(a) + W/2, x*math.sin(a) + y*math.cos(a) + H/2)

def world_M(C):
    cx, cy, z, r = C; a = math.radians(-r); c, s = math.cos(a)*z, math.sin(a)*z
    return (KS*np.array([[c, -s, W/2 - c*cx + s*cy], [s, c, H/2 - s*cx - c*cy]], np.float64)).astype(np.float32)

def blend(frame, bgra, M):
    w = cv2.warpAffine(bgra, M, (PXW, PXH), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    a = w[..., 3:4].astype(np.float32) / 255
    frame[:] = frame * (1 - a) + w[..., :3] * a

def card_M(cd, C, extra_scale=1, dy=0):
    h, w = cd["img"].shape[:2]
    rr = math.radians(cd["rot"]); k = extra_scale / cd.get("R", R)
    c, s = math.cos(rr)*k, math.sin(rr)*k
    L = np.array([[c, -s, cd["c"][0] - (c*w/2 - s*h/2)], [s, c, cd["c"][1] + dy - (s*w/2 + c*h/2)], [0, 0, 1]])
    Wm = np.vstack([world_M(C), [0, 0, 1]])
    return (Wm @ L)[:2].astype(np.float32)

def wobble_ellipse(c, rx, ry, frac, C, seed=0):
    n = int(90*frac)+2; pts = []
    for i in range(n):
        th = -2.3 + 2*math.pi*1.08*(i/89)*1
        jit = 1 + .04*math.sin(i*.7+seed)
        pts.append(to_screen((c[0]+rx*jit*math.cos(th), c[1]+ry*jit*math.sin(th)), C))
    return np.array(pts, np.int32)

def draw_overlays(img, t, C):
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)); d = SD(ImageDraw.Draw(pil, "RGBA"))
    z = C[2]
    for c, rx, ry, t0, du in ELLS:
        if t < t0: continue
        pts = wobble_ellipse(c, rx, ry, clamp((t-t0)/du), C, seed=t0)
        d.line([tuple(p) for p in pts], fill=RED+(240,), width=max(3, int(5*z)), joint="curve")
    for A_, B_, t0, du, kind in LINES:
        if t < t0: continue
        u = ease((t-t0)/du); a = to_screen(A_, C); b0 = to_screen(B_, C)
        b = (a[0]+(b0[0]-a[0])*u, a[1]+(b0[1]-a[1])*u + math.sin(u*math.pi)*25*z)
        d.line([a, b], fill=RED+(230,), width=max(2, int(4*z)))
        for p in (a, b): d.ellipse([p[0]-7, p[1]-7, p[0]+7, p[1]+7], fill=RED+(255,))
    if t > 2.3:  # flight route
        u = clamp((t-2.3)/3.4)  ; pts = [to_screen(p, C) for p in ROUTE]
        segs = len(pts)-1; L = u*segs
        for i in range(segs):
            if L <= i: break
            f = min(1, L-i); a, b = pts[i], pts[i+1]; b = (a[0]+(b[0]-a[0])*f, a[1]+(b[1]-a[1])*f)
            n = int(math.dist(a, b)//14)
            for k in range(0, n, 2):
                p, q = k/max(n, 1), min(1, (k+1)/max(n, 1))
                d.line([(a[0]+(b[0]-a[0])*p, a[1]+(b[1]-a[1])*p), (a[0]+(b[0]-a[0])*q, a[1]+(b[1]-a[1])*q)], fill=RED+(240,), width=7)
    fm = SFont(MONO, 30)
    for anchor, txt, t0, off in TAGS:
        if t < t0: continue
        life = 1 - ss((t-t0-7)/.5)
        
        if life <= 0: continue
        LA = int(235*life)
        n = min(len(txt), int((t-t0)*22)); s = txt[:n]
        if n < len(txt) or int(t*2.5) % 2 == 0 and t-t0 < 3: s += "_"
        p = to_screen(anchor, C); q = (p[0]+off[0], p[1]+off[1])
        if not (-400 < q[0] < W+100 and -100 < q[1] < H+100): continue
        tw = fm.getbbox(txt + "_")[2]
        d.line([p, (q[0], q[1]+22)], fill=RED+(LA,), width=2)
        d.ellipse([p[0]-6, p[1]-6, p[0]+6, p[1]+6], fill=RED+(LA,))
        d.rectangle([q[0]-10, q[1]-4, q[0]+tw+10, q[1]+44], fill=(14, 14, 14, LA))
        d.text((q[0], q[1]+2), s, font=fm, fill=(235, 235, 228, LA))
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)

def text_center(d, y, s, f, fill):
    w = f.getbbox(s)[2]; d.text(((W-w)/2, y), s, font=f, fill=fill)

def screen_overlays(img, t):
    out = img.astype(np.float32)
    if .3 < t < 2.6:
        a = ss((t-.3)/.3) * (1-ss((t-2.1)/.4)); out *= 1 - .45*a
        pil = Image.fromarray(cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_BGR2RGB)); d = SD(ImageDraw.Draw(pil, "RGBA")); al = int(255*a)
        text_center(d, 360, "30 JULY", SFont(MONO, 46), (220, 220, 210, al)); text_center(d, 430, "2005", SFont(SERIF, 190), (240, 236, 225, al))
        return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    if 32.4 < t < 42.2:
        a = ss((t-32.6)/.5) * (1-ss((t-41.8)/.4)); out *= 1 - .5*a
        pil = Image.fromarray(cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_BGR2RGB)); d = SD(ImageDraw.Draw(pil, "RGBA")); al = int(255*a)
        m = SFont(MONO, 38); big = SFont(SERIF, 250)
        b = 1 - .55*ss((t-35.6)/.4)
        d.text((390, 300), "EARLY REPORTS", font=m, fill=(220, 220, 212, int(al*b))); d.text((420, 350), "14", font=big, fill=(240, 236, 225, int(al*b)))
        if t > 36.4: u = ease((t-36.4)/.35); d.line([(400, 520), (400+320*u, 520-40*u)], fill=RED+(al,), width=10)
        if t > 35.5: d.text((1060, 300), "FINAL REPORT"[:int((t-35.5)*18)], font=m, fill=(220, 220, 212, al))
        if t > 36.7: k = int(255*a*ss((t-36.7)/.25)); d.text((1090, 350), "13", font=big, fill=(240, 236, 225, k))
        for i, (tt, x) in enumerate(((38.1, "3 flight crew"), (39.6, "1 cabin attendant"), (40.7, "9 passengers"))):
            if t > tt: d.text((1060, 680+i*58), ("> " + x)[:int((t-tt)*36)], font=m, fill=(235, 235, 228, al))
        return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    return np.clip(out, 0, 255).astype(np.uint8)

CARD = {}
def build():
    def pic(k, w, cx, cy, rot, t0):
        im = make_card(FS.print_of(IMG[k]), w); add(im, cx, cy, rot, t0); CARD[k] = CARDS[-1]
    pic("heli", 800, 900, 1050, -3, 5.9)
    pic("pilot", 800, 860, 2080, 3, 0)
    pic("clearing", 820, 4120, 2000, 3, 0)
    pic("clouds", 820, 4120, 2900, -3, 0)
    global R; R0 = R; R = 6.0                    # a small print pinned by the crash site, sharp at high zoom
    im = make_card(FS.print_of(IMG["cockpit"]), 190, border=4); R = R0
    CARDS.append(dict(img=im, c=(3150, 1452), rot=2, t0=13.5, R=6.0)); CARD["cockpit"] = CARDS[-1]
    add(make_paper([("CAPTAIN", 24), ("COL. PETER NYAKAIRU", 34), ("", 12), ("PERSONAL PILOT TO", 24), ("PRESIDENT MUSEVENI", 24), ("", 12), ("30+ YEARS ON", 24), ("HELICOPTERS", 24)], 520, 420), 1570, 2060, -2, 23.4)
    add(make_paper([("VISUAL FLIGHT RULES", 40), ("", 16), ("FLY BY WHAT YOU CAN SEE,", 26), ("NOT BY INSTRUMENTS", 26)], 660, 320), 3250, 3560, 2, 53.0)

def quad_of(key, t):
    cd = CARD[key]; r = cd.get("R", R)
    return FS.card_quad(cd["img"], cd["c"], cd["rot"], r, lambda p: to_screen(p, cam(t)), border=4 if key == "cockpit" else 14)
SCENES = FS.Scenes([
    dict(img=IMG["heli"], card="heli", t0=8.6, t1=12.5, move="right", focus=(.5, .62), weather="rain"),
    dict(img=IMG["cockpit"], exit_card="cockpit", t0=12.5, t1=18.9, move="handheld", focus=(.45, .5), amount=1.4, border=.021),
    dict(img=IMG["pilot"], card="pilot", t0=26.0, t1=31.5, move="push", focus=(.35, .3)),
    dict(img=IMG["clearing"], card="clearing", t0=42.2, t1=46.7, move="push", focus=(.5, .5), weather="dust"),
    dict(img=IMG["clouds"], exit_card="clouds", t0=46.7, t1=53.0, move="left", weather="mist"),
], quad_of)

def render(frames, out):
    bg = build_bg(); build()
    yy = (np.arange(PXH)/KS)[:, None]; xx = (np.arange(PXW)/KS)[None, :]; vig = 1 - .45*np.clip(((xx-W/2)/(W*.62))**2 + ((yy-H/2)/(H*.62))**2, 0, 1)
    vig = vig[..., None].astype(np.float32)
    grains = [rng.normal(0, 7, (PXH, PXW, 1)).astype(np.float32) for _ in range(6)]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{PXW}x{PXH}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", os.environ.get("KAZ_PRESET", "veryfast"), "-crf", os.environ.get("KAZ_CRF", "18"), "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for fi in frames:
        t = fi / FPS; C = list(cam(t))
        for st in ():  # shakes
            if st < t < st+.35:
                k = (1-(t-st)/.35)*14; C[0] += k*math.sin(t*90)/C[2]; C[1] += k*math.cos(t*77)/C[2]
        if SCENES.covers(t):                       # a full-screen scene hides the board: skip drawing it
            f = SCENES.apply(None, t).astype(np.float32) * vig + grains[fi % 6] * .6
            ff.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes()); continue
        frame = cv2.warpAffine(bg, world_M(C), (PXW, PXH), flags=cv2.INTER_LINEAR, borderValue=(38, 38, 24)).astype(np.float32)
        for cd in CARDS:
            if t < cd["t0"]: continue
            u = (t - cd["t0"]) / .45
            sc = 1.12 - .12*backout(u); dy = -60*(1-ease(u))
            p = to_screen(cd["c"], C); r = max(cd["img"].shape[:2]) / cd.get("R", R) * C[2]
            if p[0]+r < 0 or p[0]-r > W or p[1]+r < 0 or p[1]-r > H: continue
            im = cd["img"]
            if u < 1:
                im = im.copy(); im[..., 3] = (im[..., 3] * ss(u*1.6)).astype(np.uint8)
            blend(frame, im, card_M(dict(cd, img=im), C, sc, dy))
        frame = np.clip(frame, 0, 255).astype(np.uint8)
        frame = draw_overlays(frame, t, C)
        frame = screen_overlays(frame, t)
        frame = SCENES.apply(frame, t)
        f = frame.astype(np.float32)
        f = f * vig + grains[fi % 6]
        if t < .5: f *= t/.5
        if t > DUR-.8: f *= max(0, (DUR-t)/.8)
        ff.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
    ff.stdin.close(); ff.wait()

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "stills":
        ts = [float(x) for x in sys.argv[2].split(",")]
        render([int(t*FPS) for t in ts], "stills.mp4")
    else:
        render(range(int(sys.argv[2]), int(sys.argv[3])), sys.argv[4])
