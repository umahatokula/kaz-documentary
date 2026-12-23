"""Full-screen scenes for the Kaz board: a pinned picture grows until it fills the screen and becomes the
scene, plays with camera and depth movement, then shrinks back onto its pin on the board.

The board is for structure (timelines, links, maps, documents). Full screen is for events that happened.
Because the picture leaves from its own pinned card and returns to a card, the film keeps one continuous camera.

Library use, inside a board engine (see references/fullscreen-scenes.md):
    import fullscreen as FS
    SCENES = FS.Scenes([
      dict(img="img/fs_heli.jpg", card="heli", t0=8.4, t1=12.3, move="push", focus=(.58, .6), weather="rain"),
      dict(img="img/fs_cockpit.jpg", t0=12.3, t1=18.2, move="handheld", exit_card="cockpit"),
    ], quad_of)            # quad_of(card_key, t) -> 4 screen points (design px) of the card's picture: tl,tr,br,bl
    if not SCENES.covers(t): ...draw the board...          # skip board work while a scene fills the screen
    frame = SCENES.apply(frame, t)                         # after overlays, before vignette and grain

Scene fields (times in seconds):
  img        16:9 picture, 2560 px wide or more for the 1440p master
  t0, t1     first and last moment of the scene. Growth starts at t0, the return ends at t1
  card       pinned card it grows from (omit when it follows another scene directly)
  exit_card  card it shrinks back to (default: card). Scenes that touch (t1 == next t0) join with `join`
  grow, back seconds for the grow / return (default .9 / .8)
  join       how it starts after a touching scene: "dissolve" (default), "cut", "dip" (through black)
  move       push | pull | left | right | up | handheld | still        amount: strength, default 1
  focus      (x, y) 0..1, the point the move works around (default centre)
  depth      parallax strength, default 1 (0 turns it off). Uses <img>_depth.png, made by the `depth` command
  weather    rain | mist | dust (optional, light layers)
  border     paper border as a share of the picture width (default .0175 = 14 on an 800-wide card)
  in, speed  for a video clip (.mp4/.mov): where it starts in the clip (s) and its playback speed (default 0, 1)
  flip       True mirrors the picture (re-use a clip without it reading as a repeat)
  caption    short typed line in a tape box, top left, once the scene is open (a place and date, whose version it is)
  fade_in    True: no card; the scene fades up from black (the first shot of a film or chapter)
  fade_out   True: no exit card; the scene fades to black
  label      small corner text, default "AI RECONSTRUCTION". Never remove it from a realistic AI picture

Commands:
  python3 fullscreen.py prompts shots.json [out.txt]   image prompts for Google Flow, one fixed look for all
  python3 fullscreen.py check   shots.json IMG_DIR     sizes, shape and missing files
  python3 fullscreen.py depth   IMG [IMG ...]          write <img>_depth.png (needs onnxruntime; downloads once)
"""
import json, math, os, sys
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from hd import KS, PXW, PXH, MONO

W, H = 1920, 1080
PAPER = (210, 227, 234)     # BGR, same paper as the pinned cards
LABEL = "AI RECONSTRUCTION"
DEPTH_URL = "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx"


def clamp(x, a=0., b=1.): return max(a, min(b, x))
def ss(x): x = clamp(x); return x * x * (3 - 2 * x)
def ease(x): x = clamp(x); return 4*x*x*x if x < .5 else 1 - (-2*x+2)**3/2


def depth_path(img): return os.path.splitext(img)[0] + "_depth.png"
def is_video(p): return os.path.splitext(p)[1].lower() in (".mp4", ".mov", ".m4v", ".webm")


class Clip:
    """Sequential frame reader for a video clip; seeks only when asked to jump."""
    def __init__(self, path):
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened(): raise FileNotFoundError(path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30; self.n = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.cur, self.frame = -1, None

    def at(self, sec):
        i = max(0, min(self.n - 1, int(round(sec * self.fps))))
        if i == self.cur: return self.frame
        if not (self.cur < i <= self.cur + 8): self.cap.set(cv2.CAP_PROP_POS_FRAMES, i); self.cur = i - 1
        while self.cur < i:
            ok, f = self.cap.read()
            if not ok: break
            self.cur += 1; self.frame = f
        return self.frame

    def length(self): return self.n / self.fps


def frame_of(path, sec=0.):
    """One frame of a picture or clip (BGR)."""
    if not is_video(path): return cv2.imread(path)
    c = Clip(path); return c.at(min(sec, c.length() - 1 / c.fps))


def label(f, txt, scale=None):
    """Small corner label, placed the same on a full-screen scene and on its pinned print."""
    if not txt: return f
    k = scale or f.shape[1] / W; fm = ImageFont.truetype(MONO, max(6, int(26 * k))); tw = fm.getlength(txt)
    x0, y0, x1, y1 = [int(v) for v in (44*k, 992*k, 44*k + tw + 24*k, 1034*k)]
    roi = Image.fromarray(cv2.cvtColor(f[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)); d = ImageDraw.Draw(roi, "RGBA")
    d.rectangle([0, 0, x1-x0, y1-y0], fill=(14, 14, 14, 165)); d.text((12*k, 6*k), txt, font=fm, fill=(235, 235, 228, 235))
    f = f.copy(); f[y0:y1, x0:x1] = cv2.cvtColor(np.array(roi), cv2.COLOR_RGB2BGR)
    return f


def print_of(img, txt=LABEL, width=1600, sec=0., flip=False, out=None):
    """Path of a labelled 16:9 print of an AI picture or a clip frame (at `sec`), for make_card(): pinned AI pictures
    carry the label too. For a clip, pass the scene's `in` and `flip` so the print matches the scene's first frame."""
    out = out or (os.path.splitext(img)[0] + (f"_{sec:g}{'f' if flip else ''}" if is_video(img) else "") + "_print.png")
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(img):
        im = crop169(frame_of(img, sec)); im = cv2.flip(im, 1) if flip else im
        tmp = f"{out[:-4]}.{os.getpid()}.png"                       # render chunks run in parallel
        cv2.imwrite(tmp, label(cv2.resize(im, (width, width*9//16), interpolation=cv2.INTER_AREA), txt)); os.replace(tmp, out)
    return out


def crop169(im):
    h, w = im.shape[:2]
    if w / h > 16/9: k = int(round(h*16/9)); return im[:, (w-k)//2:(w-k)//2+k]
    k = int(round(w*9/16)); return im[(h-k)//2:(h-k)//2+k]


class Scenes:
    def __init__(self, scenes, quad_of):
        self.s = sorted([dict(dict(grow=.9, back=.8, join="dissolve", move="push", amount=1., focus=(.5, .5), depth=1.,
                                   weather=None, label=LABEL, border=.0175, speed=1., flip=False, caption=None, fade_in=False, fade_out=False), **s) for s in scenes], key=lambda s: s["t0"])
        self.quad_of = quad_of
        for i, s in enumerate(self.s):
            prev = self.s[i-1] if i else None; nxt = self.s[i+1] if i+1 < len(self.s) else None
            s["after"] = prev if prev and abs(prev["t1"] - s["t0"]) < 1e-3 else None
            s["before"] = nxt if nxt and abs(nxt["t0"] - s["t1"]) < 1e-3 else None
            s.setdefault("exit_card", s.get("card"))
            s.setdefault("in", 0.)
            if is_video(s["img"]): s["depth"] = 0
            if not s["after"] and not s.get("card") and not s["fade_in"]: raise ValueError(f"scene at {s['t0']}: needs a card to grow from")
            if not s["before"] and not s["exit_card"] and not s["fade_out"]: raise ValueError(f"scene at {s['t0']}: needs exit_card to return to")
            if nxt and nxt["t0"] < s["t1"] - 1e-3: raise ValueError(f"scenes overlap at {nxt['t0']}")
        yy, xx = np.mgrid[:PXH, :PXW].astype(np.float32)
        self.xx, self.yy = xx, yy
        self._pic = {}
        rng = np.random.default_rng(11)
        self.drops = rng.random((420, 4))
        n = cv2.resize(rng.random((14, 24)).astype(np.float32), (PXW * 2, PXH), interpolation=cv2.INTER_CUBIC)
        self.fog = cv2.GaussianBlur(n, (0, 0), 30 * KS)
        self.motes = rng.random((90, 4))

    # ---- which scene, and does it hide the board ----
    def at(self, t):
        for s in self.s:
            if s["t0"] <= t < s["t1"]: return s

    def _open(self, s, t):
        """0 = on the pin, 1 = fills the screen."""
        a = 1. if s["after"] or s["fade_in"] else ease((t - s["t0"]) / s["grow"])
        b = 1. if s["before"] or s["fade_out"] else 1 - ease((t - (s["t1"] - s["back"])) / s["back"])
        return min(a, b)

    def covers(self, t):
        s = self.at(t)
        return bool(s) and self._open(s, t) >= .9999

    # ---- pictures ----
    def _load(self, s):
        p = s["img"]
        if p not in self._pic and is_video(p):
            if len(self._pic) > 5: self._pic.pop(next(iter(self._pic)))
            self._pic[p] = (Clip(p), None)
        if p not in self._pic:
            im = cv2.imread(p)
            if im is None: raise FileNotFoundError(p)
            im = crop169(im)
            d = None
            if os.path.exists(depth_path(p)):
                d = cv2.imread(depth_path(p), 0).astype(np.float32) / 255
                d = cv2.resize(d, (PXW, PXH), interpolation=cv2.INTER_CUBIC) - .5
            if len(self._pic) > 3: self._pic.pop(next(iter(self._pic)))
            self._pic[p] = (im, d)
        return self._pic[p]

    def _cam(self, s, t):
        """zoom, pan x, pan y (fractions of the frame), eased very slowly across the whole scene."""
        u = clamp((t - s["t0"]) / (s["t1"] - s["t0"])); a = s["amount"]; m = s["move"]
        e = .5 * u + .5 * ss(u)                                     # never fully stops, never jumps
        z, px, py = 1.05, 0., 0.
        if m == "push": z = 1.04 + .10 * a * e
        elif m == "pull": z = 1.04 + .10 * a * (1 - e)
        elif m in ("left", "right"): z = 1.10; px = (e - .5) * .07 * a * (1 if m == "right" else -1)
        elif m == "up": z = 1.10; py = -(e - .5) * .07 * a
        elif m == "handheld":
            z = 1.07 + .05 * a * e
            px = a * (.0030 * math.sin(t*2.3) + .0018 * math.sin(t*5.1+1)); py = a * (.0030 * math.sin(t*2.9+2) + .0016 * math.sin(t*6.3))
        return z, px, py

    def picture(self, s, t, o=1.):
        """The scene itself at full size (uint8 BGR). o: how far open it is; at 0 it matches the pinned print exactly."""
        im, d = self._load(s)
        if isinstance(im, Clip):
            f = im.at(s["in"] + (t - s["t0"]) * s["speed"])
            im = cv2.resize(crop169(f), (PXW, PXH), interpolation=cv2.INTER_AREA if f.shape[1] > PXW else cv2.INTER_LINEAR)
        if s["flip"]: im = cv2.flip(im, 1)
        h, w = im.shape[:2]
        z, px, py = self._cam(s, t); z, px, py = 1 + (z - 1) * o, px * o, py * o; fx, fy = s["focus"]
        k = w / PXW / z                                             # source px per screen px
        mx = np.float32((fx + px) * w); my = np.float32((fy + py) * h)
        ox = np.clip(mx - fx * PXW * k, 0, w - PXW * k); oy = np.clip(my - fy * PXH * k, 0, h - PXH * k)
        if d is not None and s["depth"] > 0:
            # near things move more than far ones: scale and slide grow with depth
            u = clamp((t - s["t0"]) / (s["t1"] - s["t0"])) - .5; g = s["depth"] * o
            par = 1 - d * .045 * g * u * 2 * (1 if s["move"] != "pull" else -1)
            sl = d * (.012 * g * math.sin(u * math.pi) if s["move"] not in ("left", "right") else .03 * g * u * (1 if s["move"] == "right" else -1)) * w
            cx, cy = fx * PXW, fy * PXH
            X = ox + ((self.xx - cx) * par + cx) * k + sl; Y = oy + ((self.yy - cy) * par + cy) * k
            out = cv2.remap(im, X, Y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        else:
            out = cv2.warpAffine(im, np.float32([[k, 0, ox], [0, k, oy]]), (PXW, PXH), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT)
        if s["weather"] and o > .02:
            w_ = self._weather(out, s["weather"], t); out = w_ if o >= .9999 else cv2.addWeighted(w_, o, out, 1 - o, 0)
        return label(out, s["label"])

    def _weather(self, f, kind, t):
        if kind == "rain":
            lay = np.zeros((PXH, PXW), np.uint8)
            for a, b, c, e in self.drops:
                sp = 1500 + 1300 * c; L = 14 + 34 * c
                y = (b * 1400 + t * sp) % 1400 - 160; x = a * 2400 - 40 - y * .22
                p = (int(x * KS), int(y * KS)); q = (int((x - L*.22) * KS), int((y + L) * KS))
                cv2.line(lay, p, q, int(40 + 70 * c), max(1, int(round(KS))), cv2.LINE_AA)
            lay = cv2.GaussianBlur(lay, (0, 0), .8 * KS)
            f = cv2.add(f, cv2.cvtColor(cv2.convertScaleAbs(lay, alpha=.42), cv2.COLOR_GRAY2BGR))
        elif kind == "mist":
            sh = int(t * 34 * KS) % PXW
            m = (np.clip(self.fog[:, sh:sh+PXW] - .42, 0, 1) * .62)[..., None]
            f = (f * (1 - m) + np.float32([168, 170, 166]) * m).astype(np.uint8)
        elif kind == "dust":
            lay = np.zeros((PXH, PXW), np.uint8)
            for a, b, c, e in self.motes:
                x = (a * 2000 + t * (12 + 30*c) + 18*math.sin(t*.7+e*9)) % 2000 - 40; y = (b * 1140 - t * (6 + 12*e) + 12*math.sin(t*.9+c*9)) % 1140 - 30
                cv2.circle(lay, (int(x*KS), int(y*KS)), max(1, int((1 + 2.4*c)*KS)), int(60 + 90*e), -1, cv2.LINE_AA)
            f = cv2.add(f, cv2.cvtColor(cv2.GaussianBlur(lay, (0, 0), 1.4*KS), cv2.COLOR_GRAY2BGR))
        return f

    # ---- compositing ----
    def _caption(self, f, s, t):
        txt = s["caption"]
        if not txt: return f
        t0 = (s["t0"] if s["after"] or s["fade_in"] else s["t0"] + s["grow"]) + .35
        if t < t0: return f
        n = min(len(txt), int((t - t0) * 24)); a = 1 - ss((t - (s["t1"] - (0 if s["before"] else s["back"]) - .45)) / .4)
        if a <= 0 or n <= 0: return f
        k = f.shape[1] / W; fm = ImageFont.truetype(MONO, int(30 * k)); tw = fm.getlength(txt + "_")
        x0, y0, x1, y1 = [int(v) for v in (60*k, 62*k, 60*k + tw + 30*k, 116*k)]
        roi = Image.fromarray(cv2.cvtColor(f[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)); d = ImageDraw.Draw(roi, "RGBA")
        d.rectangle([0, 0, x1-x0, y1-y0], fill=(14, 14, 14, int(215*a)))
        d.rectangle([0, 0, int(6*k), y1-y0], fill=(208, 49, 45, int(235*a)))
        cur = "_" if n < len(txt) or int(t * 2.5) % 2 == 0 else ""
        d.text((18*k, 10*k), txt[:n] + cur, font=fm, fill=(235, 235, 228, int(240*a)))
        f = f.copy(); f[y0:y1, x0:x1] = cv2.cvtColor(np.array(roi), cv2.COLOR_RGB2BGR)
        return f

    def apply(self, frame, t):
        s = self.at(t)
        if not s: return frame
        o = self._open(s, t); pic = self.picture(s, t, o)
        if s["fade_in"] and not s["after"] and t - s["t0"] < .8: pic = cv2.convertScaleAbs(pic, alpha=ss((t - s["t0"]) / .8))
        if s["fade_out"] and not s["before"] and s["t1"] - t < .8: pic = cv2.convertScaleAbs(pic, alpha=ss((s["t1"] - t) / .8))
        if o >= .9999: pic = self._caption(pic, s, t)
        if s["after"]:
            p = s["after"]; u = (t - s["t0"])
            if s["join"] == "dissolve" and u < .7:
                pic = cv2.addWeighted(self.picture(p, p["t1"] - 1e-3), 1 - ss(u/.7), pic, ss(u/.7), 0)
            elif s["join"] == "dip" and u < .5: pic = cv2.convertScaleAbs(pic, alpha=ss(u/.5))
        if s["before"] and s["before"]["join"] == "dip" and s["t1"] - t < .4:
            pic = cv2.convertScaleAbs(pic, alpha=ss((s["t1"]-t)/.4))
        if o >= .9999: return pic
        opening = t < (s["t0"] + s["t1"]) / 2
        card = s.get("card") if opening and not s["after"] else s["exit_card"]
        q = np.float32(self.quad_of(card, t)) * KS
        full = np.float32([[0, 0], [PXW, 0], [PXW, PXH], [0, PXH]])
        now = q + (full - q) * o
        # paper border travels with the picture and leaves the screen as it opens
        c = now.mean(0); side = np.linalg.norm(now[1] - now[0]); b = side * s["border"]
        ex, ey = (now[1]-now[0]) / side, (now[3]-now[0]) / np.linalg.norm(now[3]-now[0])
        outer = now + b * np.float32([-ex-ey, ex-ey, ex+ey, -ex+ey])
        out = frame.astype(np.uint8) if frame.dtype != np.uint8 else frame.copy()
        if o > .02:                                                 # lifting off the board: shadow and dimming
            sh = np.full((PXH//4, PXW//4), 255, np.uint8)
            cv2.fillConvexPoly(sh, ((outer + np.float32([0, (20 + 60*o)*KS])) / 4).astype(np.int32), 110)
            sh = cv2.resize(cv2.GaussianBlur(sh, (0, 0), 7*KS), (PXW, PXH))
            dim = 1 - .45 * ss(o * 1.5)
            out = cv2.multiply(out, cv2.cvtColor(sh, cv2.COLOR_GRAY2BGR), scale=dim/255)
        cv2.fillConvexPoly(out, (outer * 16).astype(np.int32), PAPER, cv2.LINE_AA, 4)
        M = cv2.getPerspectiveTransform(full, now)
        small = cv2.warpPerspective(pic, M, (PXW, PXH), flags=cv2.INTER_AREA if o < .5 else cv2.INTER_LINEAR)
        m = np.zeros((PXH, PXW), np.uint8); cv2.fillConvexPoly(m, (now * 16).astype(np.int32), 255, cv2.LINE_AA, 4)
        a = cv2.cvtColor(m, cv2.COLOR_GRAY2BGR)
        out = cv2.add(cv2.multiply(out, 255 - a, scale=1/255), cv2.multiply(small, a, scale=1/255))
        return out

    # ---- sound and checks ----
    def cues(self):
        """whoosh times for sound_bed.py: one on each grow and each return."""
        w = []
        for s in self.s:
            if not s["after"] and not s["fade_in"]: w.append(round(s["t0"] + .1, 2))
            if not s["before"] and not s["fade_out"]: w.append(round(s["t1"] - s["back"], 2))
        return w

    def busy(self):
        """[start, end] ranges for promo.py's busy.json: keep subscribe prompts off full-screen scenes."""
        return [[s["t0"], s["t1"]] for s in self.s]

    def share(self, total): return sum(s["t1"] - s["t0"] for s in self.s) / total


def card_quad(card_img, center, rot, R, to_screen, border=14, pad=50):
    """Screen corners of the picture area of a make_card() card. card_img: its BGRA array; to_screen(world point)."""
    h, w = card_img.shape[:2]; hw, hh = w/2/R - pad - border, h/2/R - pad - border
    a = math.radians(rot); ca, sa = math.cos(a), math.sin(a)
    return [to_screen((center[0] + x*ca - y*sa, center[1] + x*sa + y*ca)) for x, y in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]


# ---------- prompts for Google Flow ----------
RULES = ("No text, no captions, no logos, no flags or insignia, no watermark. Any people are anonymous and seen from behind, far away or in "
         "silhouette, with no visible face. No injury, no blood, no bodies, no wreckage in close-up. Wide 16:9.")


def prompts(spec):
    """spec: {"look": "...one sentence for the whole episode...", "shots": [{"file", "line", "scene"}]}"""
    return [(s["file"], s.get("line", ""), " ".join([spec["look"].rstrip(". ") + ".", s["scene"].rstrip(". ") + ".", RULES])) for s in spec["shots"]]


def check(spec, folder):
    bad = 0
    for s in spec["shots"]:
        p = os.path.join(folder, s["file"])
        if not os.path.exists(p): print(f"MISSING  {s['file']}"); bad += 1; continue
        w, h = Image.open(p).size; notes = []
        if w < 2560: notes.append(f"only {w}px wide: soft at 1440p, generate at 2K")
        if abs(w/h - 16/9) > .03: notes.append(f"{w}x{h} is not 16:9, will be cropped")
        if not os.path.exists(depth_path(p)): notes.append("no depth map yet")
        bad += w < 2560; print(f"{'CHECK' if notes else 'OK   '}    {s['file']}  {w}x{h}  {'; '.join(notes)}")
    return bad


def make_depth(paths):
    import onnxruntime as ort, urllib.request
    mp = os.environ.get("KAZ_DEPTH_MODEL") or os.path.join(os.path.expanduser("~"), ".cache", "kaz", "depth_anything_v2_small.onnx")
    if not os.path.exists(mp):
        os.makedirs(os.path.dirname(mp), exist_ok=True); print("Downloading the depth model (99 MB, once)...")
        urllib.request.urlretrieve(DEPTH_URL, mp + ".part"); os.replace(mp + ".part", mp)
    net = ort.InferenceSession(mp, providers=["CPUExecutionProvider"])
    for p in paths:
        im = cv2.imread(p); x = cv2.resize(im, (924, 518), interpolation=cv2.INTER_AREA)[..., ::-1].astype(np.float32) / 255
        x = (x - np.float32([.485, .456, .406])) / np.float32([.229, .224, .225])
        d = net.run(None, {net.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0].squeeze()
        lo, hi = np.percentile(d, (1, 99)); d = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)
        d = cv2.GaussianBlur(cv2.dilate(d, np.ones((7, 7))), (0, 0), 5)     # soft, slightly grown edges: no tearing
        cv2.imwrite(depth_path(p), (d * 255).astype(np.uint8)); print("depth:", depth_path(p))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "prompts":
        txt = "\n\n".join(f"{f}\n  covers: {l}\n{p}" for f, l, p in prompts(json.load(open(sys.argv[2]))))
        open(sys.argv[3], "w").write(txt + "\n") if len(sys.argv) > 3 else print(txt)
    elif cmd == "check": sys.exit(1 if check(json.load(open(sys.argv[2])), sys.argv[3]) else 0)
    elif cmd == "depth": make_depth(sys.argv[2:])
    else: print(__doc__)
