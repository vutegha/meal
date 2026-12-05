# Montage de la vidéo marketing Tracéo : images générées avec Pillow, envoyées à ffmpeg.
# Usage : python render.py [16x9|9x16] sortie.mp4
import json
import os
import math
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FMT = sys.argv[1] if len(sys.argv) > 1 else "16x9"
OUT = sys.argv[2] if len(sys.argv) > 2 else "out.mp4"
PREVIEW = sys.argv[3] if len(sys.argv) > 3 else None  # "preview" : une image par scène
W, H = (1920, 1080) if FMT == "16x9" else (1080, 1920)
FPS = 30
D = os.path.dirname(os.path.abspath(__file__)) + "/"
# Langue : VLANG=fr (par défaut) ou VLANG=en
LANG = os.environ.get("VLANG", "fr")
EN = LANG == "en"
SUFFIX = "-en" if EN else ""


def T(fr, en):
    return en if EN else fr


SH = D + ("shots-en/" if EN else "shots/")

KIVU = (15, 95, 88)
LAGON = (26, 156, 145)
MANGUE = (229, 154, 47)
ENCRE = (23, 36, 42)
BRUME = (238, 243, 242)
WHITE = (255, 255, 255)
MUTED = (84, 104, 110)


def font(name, size):
    paths = {
        "title": D + "BricolageGrotesque-Bold.ttf",
        "title-r": D + "BricolageGrotesque-Regular.ttf",
        "bold": "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
        "semi": "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf",
        "med": "/usr/share/fonts/opentype/inter/Inter-Medium.otf",
        "reg": "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
    }
    return ImageFont.truetype(paths[name], size)


def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def ease_io(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


VO = json.load(open(D + ("vo-en.json" if EN else "vo.json")))

# ---------------------------------------------------------------- éléments graphiques


def logo_mark(size, progress=1.0, bg=True):
    """Le logo Tracéo : quatre arcs (boucle MEAL) autour d'un point, sur un carré arrondi."""
    S = 4
    s = size * S
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if bg:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 16 / 64), fill=KIVU + (255,))
    c = s / 2
    r = s * 18 / 64
    w = int(s * 7 / 64)
    cols = [(127, 211, 200), MANGUE, WHITE, (185, 230, 224)]
    arc_len = 17 / (2 * math.pi * 18) * 360  # ≈ 54°
    for i, (rot, col) in enumerate(zip([-80, 10, 100, 190], cols)):
        p = ease((progress * 4 - i * 0.6) / 1.6)
        if p <= 0:
            continue
        start = rot
        end = rot + arc_len * p
        R = r + w / 2
        box = [c - R, c - R, c + R, c + R]
        d.arc(box, start, end, fill=col + (255,), width=w)
        # extrémités arrondies
        for a in (start, end):
            x = c + r * math.cos(math.radians(a))
            y = c + r * math.sin(math.radians(a))
            d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=col + (255,))
    pd = ease(progress * 1.4 - 0.2)
    rr = s * 5 / 64 * pd
    if rr > 0:
        d.ellipse([c - rr, c - rr, c + rr, c + rr], fill=MANGUE + (255,))
    return im.resize((size, size), Image.LANCZOS)


def shadow(size, radius, blur, alpha=70, offset=(0, 18)):
    w, h = size
    pad = blur * 3
    im = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([pad + offset[0], pad + offset[1], pad + w + offset[0], pad + h + offset[1]], radius=radius, fill=(10, 30, 35, alpha))
    return im.filter(ImageFilter.GaussianBlur(blur)), pad


class Browser:
    """Fenêtre de navigateur arrondie avec barre d'adresse ; contenu = capture avec zoom lent."""

    def __init__(self, shot, w, h, url="app.traceo", start=None, end=None):
        self.src = Image.open(shot).convert("RGB")
        self.w, self.h = w, h
        self.bar = 44
        self.url = url
        sw, sh = self.src.size
        vh = h - self.bar
        aspect = w / vh
        # rectangles de cadrage (x, y, largeur) en fraction de la capture
        def rect(spec):
            fx, fy, fw = spec
            fw = min(fw, sh * aspect / sw, 1 - fx)
            cw = sw * fw
            fy = min(fy, max(0, 1 - (cw / aspect) / sh))
            ch = cw / aspect
            return (sw * fx, sh * fy, cw, ch)
        self.r0 = rect(start or (0, 0, 1))
        self.r1 = rect(end or (0, 0, 1))
        self.frame = self._chrome()
        self.sh, self.pad = shadow((w, h), 18, 28)
        self.mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(self.mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=18, fill=255)

    def _chrome(self):
        im = Image.new("RGBA", (self.w, self.h), WHITE + (255,))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, self.w, self.bar], fill=(246, 248, 248))
        d.line([0, self.bar, self.w, self.bar], fill=(222, 230, 229), width=2)
        for i, col in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
            d.ellipse([20 + i * 22, 16, 32 + i * 22, 28], fill=col)
        uw = min(460, self.w - 200)
        ux = (self.w - uw) // 2
        d.rounded_rectangle([ux, 9, ux + uw, self.bar - 9], radius=13, fill=WHITE, outline=(222, 230, 229))
        f = font("med", 15)
        d.text((self.w // 2, self.bar // 2), "🔒 " + self.url if False else self.url, font=f, fill=MUTED, anchor="mm")
        return im

    def render(self, p):
        p = ease_io(p)
        x = self.r0[0] + (self.r1[0] - self.r0[0]) * p
        y = self.r0[1] + (self.r1[1] - self.r0[1]) * p
        cw = self.r0[2] + (self.r1[2] - self.r0[2]) * p
        ch = cw * (self.h - self.bar) / self.w
        crop = self.src.resize((self.w, self.h - self.bar), Image.BICUBIC, box=(x, y, x + cw, y + ch))
        im = self.frame.copy()
        im.paste(crop, (0, self.bar))
        out = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        out.paste(im, (0, 0), self.mask)
        return out


class Phone:
    def __init__(self, shot, w, start=0.0, end=0.0, top=0):
        self.src = Image.open(shot).convert("RGB")
        self.w = w
        self.h = int(w * 2.05)
        self.b = int(w * 0.035)
        self.sw = self.w - 2 * self.b
        self.shh = self.h - 2 * self.b
        sw, sh = self.src.size
        self.scale = self.sw / sw
        self.full_h = sh * self.scale
        self.start, self.end, self.top = start, end, top
        self.sh, self.pad = shadow((self.w, self.h), int(w * 0.14), 30, alpha=90)
        self.mask = Image.new("L", (self.sw, self.shh), 0)
        ImageDraw.Draw(self.mask).rounded_rectangle([0, 0, self.sw - 1, self.shh - 1], radius=int(w * 0.11), fill=255)
        self.body = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        ImageDraw.Draw(self.body).rounded_rectangle([0, 0, self.w - 1, self.h - 1], radius=int(w * 0.14), fill=(20, 28, 32, 255))
        self.scaled = self.src.resize((self.sw, int(self.full_h)), Image.LANCZOS)

    def render(self, p):
        p = ease_io(p)
        maxoff = max(0, self.full_h - self.shh)
        off = int(min(maxoff, (self.start + (self.end - self.start) * p) * self.full_h)) + self.top
        off = min(off, int(maxoff))
        crop = self.scaled.crop((0, off, self.sw, off + self.shh))
        im = self.body.copy()
        scr = Image.new("RGBA", (self.sw, self.shh), (0, 0, 0, 0))
        scr.paste(crop, (0, 0), self.mask)
        im.alpha_composite(scr, (self.b, self.b))
        # encoche
        d = ImageDraw.Draw(im)
        nw = int(self.w * 0.28)
        d.rounded_rectangle([(self.w - nw) // 2, self.b + 10, (self.w + nw) // 2, self.b + 10 + int(self.w * 0.065)], radius=20, fill=(20, 28, 32))
        return im


def paste_obj(canvas, obj_img, sh, pad, x, y, alpha=1.0):
    if alpha < 1:
        sh = sh.copy()
        sh.putalpha(sh.getchannel("A").point(lambda v: int(v * alpha)))
        a = obj_img.getchannel("A").point(lambda v: int(v * alpha))
        obj_img = obj_img.copy()
        obj_img.putalpha(a)
    canvas.alpha_composite(sh, (int(x - pad), int(y - pad)))
    canvas.alpha_composite(obj_img, (int(x), int(y)))


def text_block(d, x, y, lines, fnt, fill, t, delay=0.0, stagger=0.12, rise=30, spacing=1.15, anchor="la", canvas=None):
    """Lignes qui montent et apparaissent l'une après l'autre."""
    lh = int(fnt.size * spacing)
    for i, line in enumerate(lines):
        p = ease((t - delay - i * stagger) / 0.6)
        if p <= 0:
            continue
        a = int(255 * p)
        layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((x, y + i * lh + rise * (1 - p)), line, font=fnt, fill=fill + (a,), anchor=anchor)
        canvas.alpha_composite(layer)
    return y + len(lines) * lh


def bg_light(t):
    im = Image.new("RGBA", (W, H), BRUME + (255,))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # grands cercles doux qui dérivent
    cx = W * 0.82 + 40 * math.sin(t * 0.3)
    cy = H * 0.15 + 30 * math.cos(t * 0.25)
    for r, a in [(560, 18), (420, 16)]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=LAGON + (a,))
    im.alpha_composite(layer)
    return im


GRAD_DARK = None


def bg_dark(t):
    global GRAD_DARK
    if GRAD_DARK is None:
        y = np.linspace(0, 1, H)[:, None]
        x = np.linspace(0, 1, W)[None, :]
        g = np.clip(0.6 * y + 0.4 * x, 0, 1)[..., None]
        c0 = np.array(ENCRE, float)
        c1 = np.array((12, 62, 58), float)
        arr = (c0 * (1 - g) + c1 * g).astype(np.uint8)
        GRAD_DARK = Image.fromarray(arr, "RGB").convert("RGBA")
    im = GRAD_DARK.copy()
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx = W * 0.5 + 120 * math.sin(t * 0.35)
    cy = H * 0.5 + 60 * math.cos(t * 0.3)
    gd.ellipse([cx - 380, cy - 380, cx + 380, cy + 380], fill=LAGON + (40,))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    im.alpha_composite(glow)
    return im


def chip(canvas, x, y, label, t, delay=0.0, color=MANGUE, fg=WHITE, size=24):
    p = ease((t - delay) / 0.5)
    if p <= 0:
        return
    f = font("bold", size)
    tw = f.getlength(label)
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    a = int(255 * p)
    h = int(size * 1.9)
    d.rounded_rectangle([x, y, x + tw + size * 1.4, y + h], radius=h // 2, fill=color + (a,))
    d.text((x + size * 0.7, y + h / 2), label, font=f, fill=fg + (a,), anchor="lm")
    canvas.alpha_composite(layer)


# ---------------------------------------------------------------- scènes
V = FMT == "16x9"
TITLE = 68 if V else 84
SUB = 32 if V else 40


def scene_hook(t, dur):
    im = bg_dark(t)
    lines = [(T("Rapports en retard.", "Late reports."), 0.3), (T("Données éparpillées.", "Scattered data."), 1.6), (T("Plaintes sans réponse.", "Unanswered complaints."), 3.4)]
    f = font("title", 92 if V else (78 if EN else 88))
    y0 = H / 2 - 170
    for i, (txt, dl) in enumerate(lines):
        p = ease((t - dl) / 0.6)
        if p <= 0:
            continue
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        col = WHITE if i < 2 else MANGUE
        d.text((W / 2, y0 + i * 125 + 30 * (1 - p)), txt, font=f, fill=col + (int(255 * p),), anchor="mm")
        # barre qui raye les deux premiers problèmes
        im.alpha_composite(layer)
    # fondu au noir vers la fin pour l'entrée du logo
    return im


def scene_logo(t, dur):
    im = bg_dark(t + 6)
    size = 220 if V else 240
    m = logo_mark(size, progress=min(1, t / 1.6))
    p = ease((t - 0.2) / 0.8)
    s = int(size * (0.7 + 0.3 * p))
    m = m.resize((s, s), Image.LANCZOS)
    cy = H / 2 - (90 if V else 160)
    im.alpha_composite(m, (int(W / 2 - s / 2), int(cy - s / 2)))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    p2 = ease((t - 1.0) / 0.7)
    if p2 > 0:
        d.text((W / 2, cy + size / 2 + 80 + 20 * (1 - p2)), "Tracéo", font=font("title", 130), fill=WHITE + (int(255 * p2),), anchor="mm")
    p3 = ease((t - 1.6) / 0.7)
    if p3 > 0:
        d.text((W / 2, cy + size / 2 + 170 + 15 * (1 - p3)), "MEAL TRACKING SYSTEM", font=font("semi", 26), fill=(127, 211, 200, int(255 * p3)), anchor="mm")
    im.alpha_composite(layer)
    lines = T(["Le suivi-évaluation de vos projets,", "du document de projet au rapport final."], ["Monitoring and evaluation for your projects,", "from project document to final report."])
    text_block(None, W / 2, cy + size / 2 + 240, lines, font("med", 38 if V else 40), (220, 232, 230), t, delay=2.4, anchor="ma", canvas=im)
    return im


def make_feature(step, title_lines, sub_lines, device, side_note=None):
    def sc(t, dur):
        im = bg_light(t)
        prog = t / dur
        if V:
            x0 = 100
            y0 = 330
            chip(im, x0, y0, step, t, 0.1)
            y = text_block(None, x0, y0 + 80, title_lines, font("title", TITLE), ENCRE, t, delay=0.25, canvas=im)
            text_block(None, x0, y + 24, sub_lines, font("reg", SUB), MUTED, t, delay=0.6, spacing=1.4, canvas=im)
        else:
            x0 = 90
            y0 = 150
            chip(im, x0, y0, step, t, 0.1)
            y = text_block(None, x0, y0 + 80, title_lines, font("title", TITLE), ENCRE, t, delay=0.25, canvas=im)
            text_block(None, x0, y + 20, sub_lines, font("reg", SUB), MUTED, t, delay=0.6, spacing=1.4, canvas=im)
        for dev in device:
            obj, dx, dy, delay = dev
            p = ease((t - delay) / 0.8)
            if p <= 0:
                continue
            img = obj.render(min(1, max(0, (t - delay) / max(0.1, dur - delay))))
            ox = dx + (1 - p) * (140 if V else 0)
            oy = dy + (1 - p) * (0 if V else 120)
            paste_obj(im, img, obj.sh, obj.pad, ox, oy, alpha=p)
        if side_note:
            side_note(im, t, dur)
        return im
    return sc


def scene_features(t, dur):
    im = bg_dark(t + 40)
    items = [
        ("FR · EN", T("Bilingue", "Bilingual")),
        (T("Hors ligne", "Offline"), T("Saisie sur le terrain", "Field data entry")),
        (T("RGPD", "GDPR"), T("Données protégées", "Protected data")),
        ("Word · PDF · Excel", T("Exports prêts à envoyer", "Ready-to-send exports")),
        ("WhatsApp · SMS", T("Redevabilité", "Accountability")),
        (T("Tracéo IA", "Tracéo AI"), T("Sources citées", "Sources cited")),
    ]
    cols = 3 if V else 2
    cw, ch = (500, 200) if V else (440, 220)
    gap = 40
    gw = cols * cw + (cols - 1) * gap
    rows = math.ceil(len(items) / cols)
    gh = rows * ch + (rows - 1) * gap
    x0 = (W - gw) / 2
    y0 = (H - gh) / 2 + (40 if V else 60)
    tf = font("title", 60 if V else 66)
    p = ease((t - 0.1) / 0.6)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((W / 2, y0 - 110 + 20 * (1 - p)), T("Pensé pour le terrain", "Built for the field"), font=tf, fill=WHITE + (int(255 * p),), anchor="mm")
    im.alpha_composite(layer)
    for i, (big, small) in enumerate(items):
        r, c = divmod(i, cols)
        x = x0 + c * (cw + gap)
        y = y0 + r * (ch + gap)
        q = ease((t - 0.5 - i * 0.55) / 0.5)
        if q <= 0:
            continue
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        a = int(255 * q)
        yy = y + 25 * (1 - q)
        d.rounded_rectangle([x, yy, x + cw, yy + ch], radius=28, fill=(255, 255, 255, int(20 * q)), outline=(127, 211, 200, int(90 * q)), width=2)
        d.ellipse([x + 36, yy + 40, x + 54, yy + 58], fill=MANGUE + (a,))
        d.text((x + 36, yy + ch / 2 + 5), big, font=font("title", 46 if V else 44), fill=WHITE + (a,), anchor="lm")
        d.text((x + 36, yy + ch - 40), small, font=font("med", 26), fill=(185, 230, 224, a), anchor="lm")
        im.alpha_composite(layer)
    return im


def scene_cta(t, dur):
    im = bg_dark(t + 80)
    size = 150
    m = logo_mark(size)
    cy = H / 2 - (210 if V else 330)
    p = ease(t / 0.6)
    im.alpha_composite(m, (int(W / 2 - size / 2), int(cy - size / 2 + 20 * (1 - p))))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((W / 2, cy + 140), "Tracéo", font=font("title", 104), fill=WHITE + (int(255 * p),), anchor="mm")
    im.alpha_composite(layer)
    if V:
        y = text_block(None, W / 2, cy + 230, [T("Moins d'administratif,", "Less paperwork,")], font("title", 72), WHITE, t, delay=0.6, anchor="ma", canvas=im)
        text_block(None, W / 2, y, [T("plus d'impact.", "more impact.")], font("title", 72), MANGUE, t, delay=0.9, anchor="ma", canvas=im)
    else:
        y = text_block(None, W / 2, cy + 240, [T("Moins d'administratif,", "Less paperwork,")], font("title", 78), WHITE, t, delay=0.6, anchor="ma", canvas=im)
        text_block(None, W / 2, y, [T("plus d'impact.", "more impact.")], font("title", 78), MANGUE, t, delay=0.9, anchor="ma", canvas=im)
    q = ease((t - 2.6) / 0.6)
    if q > 0:
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        by = (H / 2 + 300) if V else (H / 2 + 260)
        label = T("Essai gratuit de 14 jours", "14-day free trial")
        f = font("bold", 40)
        tw = f.getlength(label)
        bw = tw + 110
        d.rounded_rectangle([W / 2 - bw / 2, by - 40 + 15 * (1 - q), W / 2 + bw / 2, by + 40 + 15 * (1 - q)], radius=40, fill=MANGUE + (int(255 * q),))
        d.text((W / 2, by + 15 * (1 - q)), label, font=f, fill=ENCRE + (int(255 * q),), anchor="mm")
        d.text((W / 2, by + 95), "www.traceo.ledinitiatives.com", font=font("bold", 44 if V else 46), fill=WHITE + (int(255 * q),), anchor="mm")
        im.alpha_composite(layer)
    r = ease((t - 3.6) / 0.6)
    if r > 0:
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.text((W / 2, H - (55 if V else 140)), T("Sans carte bancaire  ·  Une solution LED Initiatives", "No credit card  ·  A solution by LED Initiatives"), font=font("med", 26), fill=(220, 232, 230, int(220 * r)), anchor="mm")
        im.alpha_composite(layer)
    return im


# ---------------------------------------------------------------- composition
def build():
    pad_in, pad_out = 0.5, 0.9
    def dur(k, extra=0.0):
        return round(pad_in + VO[k] + pad_out + extra, 2)

    if V:
        BW, BH = 1040, 680
        bx, by = 820, 200
        PW = 330
    else:
        BW, BH = 1000, 1060
        bx, by = 40, 690
        PW = 400

    scenes = []
    scenes.append(("s1", dur("s1", 0.4), scene_hook))
    scenes.append(("s2", dur("s2", 0.6), scene_logo))

    b3 = Browser(SH + "cadre-logique.png", BW, BH, start=(0, 0, 1), end=(0.18, 0.12, 0.7))
    scenes.append(("s3", dur("s3"), make_feature(T("01  Planifier", "01  Plan"), T(["Du document", "au cadre logique"], ["From document", "to logframe"]), T(["Cadre logique, indicateurs et budget", "tirés de votre document de projet."], ["Logframe, indicators and budget", "drawn from your project document."]), [(b3, bx, by, 0.3)])))

    b4 = Browser(SH + "tdr.png", BW, BH, start=(0, 0, 1), end=(0.22, 0.1, 0.72))
    scenes.append(("s4", dur("s4"), make_feature(T("02  Préparer", "02  Prepare"), T(["Des TdR pour", "chaque activité"], ["Terms of reference", "for every activity"]), T(["Tracéo IA vous les propose ;", "votre équipe relit et approuve."], ["Tracéo AI proposes them;", "your team reviews and approves."]), [(b4, bx, by, 0.3)])))

    if V:
        p5 = Phone(SH + "saisie-mobile.png", 400, start=0.0, end=0.42)
        dev5 = [(p5, 1180, 130, 0.3)]
        pill_xy = (900, 640)
    else:
        p5 = Phone(SH + "saisie-mobile.png", 440, start=0.0, end=0.42)
        dev5 = [(p5, 320, 760, 0.3)]
        pill_xy = (120, 1560)

    def offline_note(im, t, dur):
        x, y = pill_xy
        for i, (label, sub, col, dl) in enumerate([(T("Hors ligne", "Offline"), T("3 saisies en attente d'envoi", "3 entries waiting to sync"), MANGUE, 1.2), (T("Réseau retrouvé", "Back online"), T("Saisies envoyées ✓", "Entries synced ✓"), LAGON, dur * 0.62)]):
            p = ease((t - dl) / 0.5)
            if p <= 0:
                continue
            if i == 0:
                p = p * (1 - ease((t - dur * 0.62) / 0.3))
                if p <= 0:
                    continue
            layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            a = int(255 * p)
            yy = y + 20 * (1 - p)
            d.rounded_rectangle([x, yy, x + 430, yy + 110], radius=24, fill=WHITE + (a,), outline=(222, 230, 229, a), width=2)
            d.ellipse([x + 28, yy + 38, x + 62, yy + 72], fill=col + (a,))
            d.text((x + 84, yy + 36), label, font=font("bold", 30), fill=ENCRE + (a,), anchor="lm")
            d.text((x + 84, yy + 76), sub, font=font("reg", 24), fill=MUTED + (a,), anchor="lm")
            sh, pad = shadow((430, 110), 24, 18, alpha=int(60 * p), offset=(0, 10))
            im.alpha_composite(sh, (int(x - pad), int(yy - pad)))
            im.alpha_composite(layer)

    scenes.append(("s5", dur("s5"), make_feature(T("03  Collecter", "03  Collect"), T(["Sur le terrain,", "même sans réseau"], ["In the field,", "even offline"]), T(["Les agents saisissent sur téléphone ;", "tout part au retour du réseau."], ["Agents enter data on their phones;", "everything syncs once back online."]), dev5, offline_note)))

    if V:
        b6 = Browser(SH + "plaintes.png", 960, 630, start=(0, 0, 1), end=(0.2, 0.15, 0.75))
        p6 = Phone(SH + "whatsapp-mobile.png", 300, start=0, end=0.2)
        dev6 = [(b6, 800, 250, 0.3), (p6, 1540, 150, 0.8)]
    else:
        b6 = Browser(SH + "plaintes.png", 1000, 960, start=(0.1, 0, 1), end=(0.25, 0.1, 0.5))
        p6 = Phone(SH + "whatsapp-mobile.png", 330, start=0, end=0.2)
        dev6 = [(b6, 40, 860, 0.3), (p6, 700, 560, 0.8)]
    scenes.append(("s6", dur("s6"), make_feature(T("Redevabilité", "Accountability"), T(["Chaque voix", "est entendue"], ["Every voice", "is heard"]), T(["Plaintes par WhatsApp ou SMS, triées ;", "cas sensibles signalés aussitôt."], ["WhatsApp and SMS complaints, sorted;", "sensitive cases flagged at once."]), dev6)))

    b7 = Browser(SH + "tableau-de-bord.png", BW, BH, start=(0, 0, 1), end=(0.2, 0.05, 0.72))
    scenes.append(("s7", dur("s7"), make_feature(T("04  Rapporter", "04  Report"), T(["Vos indicateurs", "en temps réel"], ["Your indicators", "in real time"]), T(["Tableau de bord, budget et synthèse", "claire pour vos bailleurs."], ["Dashboard, budget and a clear", "summary for your donors."]), [(b7, bx, by, 0.3)])))

    b8 = Browser(SH + "demander.png", BW, BH, start=(0, 0, 1), end=(0.2, 0.08, 0.7))
    scenes.append(("s8", dur("s8", 0.6), make_feature(T("Interroger", "Ask"), T(["Demandez", "à votre projet"], ["Ask", "your project"]), T(["Des réponses qui citent", "leurs sources."], ["Answers that cite", "their sources."]), [(b8, bx, by, 0.3)])))

    # Apprentissage : leçons localisées, puis note conceptuelle proposée à partir d'elles
    if V:
        bl = Browser(SH + "lecons.png", 940, 620, start=(0.1, 0, 0.9), end=(0.2, 0.08, 0.62))
        bn = Browser(SH + "note-conceptuelle.png", 940, 620, start=(0.12, 0.25, 0.75), end=(0.2, 0.36, 0.62))
        dev11 = [(bl, 860, 140, 0.3), (bn, 920, 400, 0.42 * (pad_in + VO["s11"] + pad_out + 0.6))]
        tag_xy = (1440, 330)
    else:
        bl = Browser(SH + "lecons.png", 1000, 760, start=(0.12, 0, 0.75), end=(0.2, 0.08, 0.55))
        bn = Browser(SH + "note-conceptuelle.png", 1000, 760, start=(0.15, 0.25, 0.7), end=(0.2, 0.36, 0.55))
        dev11 = [(bl, 40, 640, 0.3), (bn, 40, 1060, 0.42 * (pad_in + VO["s11"] + pad_out + 0.6))]
        tag_xy = (560, 1000)

    def soon_tag(im, t, dur):
        p = ease((t - dev11[1][3] - 0.5) / 0.5)
        if p <= 0:
            return
        x, y = tag_xy
        label = T("Tracéo IA · idées de projets", "Tracéo AI · project ideas")
        f = font("bold", 26)
        w = f.getlength(label) + 60
        layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        yy = y + 15 * (1 - p)
        d.rounded_rectangle([x, yy, x + w, yy + 54], radius=27, fill=MANGUE + (int(255 * p),))
        d.text((x + 30, yy + 27), label, font=f, fill=ENCRE + (int(255 * p),), anchor="lm")
        im.alpha_composite(layer)

    scenes.append(("s11", dur("s11", 0.6), make_feature(T("Apprendre", "Learn"), T(["Des leçons", "aux notes", "conceptuelles"], ["From lessons", "to concept", "notes"]), T(["Leçons apprises par zone ; Tracéo IA", "en tire des idées de projets."], ["Lessons learned by area; Tracéo AI", "turns them into project ideas."]), dev11, soon_tag)))
    scenes.append(("s9", dur("s9", 0.8), scene_features))
    scenes.append(("s10", dur("s10", 2.8), scene_cta))
    return scenes


def main():
    scenes = build()
    XF = 0.4  # fondu enchaîné
    starts = []
    t = 0
    for k, d, f in scenes:
        starts.append(t)
        t += d - XF
    total = t + XF
    timeline = {"total": total, "scenes": [{"key": k, "start": s, "dur": d} for (k, d, f), s in zip(scenes, starts)]}
    json.dump(timeline, open(D + f"timeline-{FMT}{SUFFIX}.json", "w"), indent=1)
    print("durée totale", round(total, 2))
    if PREVIEW:
        for (k, d, f), s in zip(scenes, starts):
            for frac in (0.5, 0.95):
                f(d * frac, d).convert("RGB").save(D + f"preview/{FMT}-{k}-{int(frac*100)}.png")
        return
    nframes = int(total * FPS)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", OUT],
        stdin=subprocess.PIPE)
    for i in range(nframes):
        tt = i / FPS
        active = [(j, s) for j, s in enumerate(starts) if s <= tt < s + scenes[j][1]]
        frames = []
        for j, s in active[-2:]:
            k, d, f = scenes[j]
            frames.append((f(tt - s, d).convert("RGB"), s, d))
        img = frames[0][0]
        if len(frames) == 2:
            a = ease_io((tt - frames[1][1]) / XF)
            img = Image.blend(frames[0][0], frames[1][0], a)
        # fondu final au noir
        if tt > total - 0.8:
            img = Image.blend(img, Image.new("RGB", (W, H), (0, 0, 0)), ease_io((tt - (total - 0.8)) / 0.8))
        proc.stdin.write(img.tobytes())
        if i % 300 == 0:
            print(f"{i}/{nframes}", flush=True)
    proc.stdin.close()
    proc.wait()


if __name__ == "__main__":
    main()
