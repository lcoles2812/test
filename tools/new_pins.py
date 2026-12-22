#!/usr/bin/env python3
"""Build the photo-led Pinterest pins (two new styles) from recipes/recipes.json.

Styles
  hero : full-bleed close-up of the dish, headline at the top, stats at the bottom
  card : dark green recipe card with the real ingredient list from recipes.json

Every number on a pin comes from recipes.json (cost, protein, serves, time).
Usage:
  python3 tools/new_pins.py test            # 3 sample pins into /tmp/pintest
  python3 tools/new_pins.py build           # full batch into pins/v2 + CSV
"""
import csv, json, os, re, sys, datetime
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1000, 1500
SITE = "https://commontablekitchen.com.au"
ORANGE = (255, 78, 46)
GREEN = (24, 54, 40)
CREAM = (250, 243, 228)
YELLOW = (244, 190, 80)


def font(size, weight="Black"):
    for p in (f"/usr/share/fonts/opentype/inter/Inter-{weight}.otf",
              "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def load_photo(path):
    im = Image.open(os.path.join(ROOT, path))
    im = im.convert("RGB")
    return im


def fit_crop(im, w, h, focus=(0.5, 0.5)):
    """Crop to the w:h ratio around focus, then resize."""
    sw, sh = im.size
    target = w / h
    if sw / sh > target:
        cw, ch = int(sh * target), sh
    else:
        cw, ch = sw, int(sw / target)
    cx = int(focus[0] * sw)
    cy = int(focus[1] * sh)
    x0 = min(max(cx - cw // 2, 0), sw - cw)
    y0 = min(max(cy - ch // 2, 0), sh - ch)
    out = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.LANCZOS)
    return out


def grade(im):
    im = ImageEnhance.Brightness(im).enhance(1.10)
    im = ImageEnhance.Contrast(im).enhance(1.06)
    im = ImageEnhance.Color(im).enhance(1.15)
    return im.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=3))


def vgradient(w, h, top_alpha, bottom_alpha, color=(0, 0, 0)):
    a = np.linspace(top_alpha, bottom_alpha, h, dtype=np.float32)[:, None]
    a = np.repeat(a, w, axis=1)
    layer = np.zeros((h, w, 4), dtype=np.uint8)
    layer[..., 0], layer[..., 1], layer[..., 2] = color
    layer[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(layer, "RGBA")


def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if draw.textlength(t, font=fnt) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines


def fit_title(draw, text, max_w, max_lines, start, low):
    for size in range(start, low - 1, -4):
        f = font(size)
        lines = wrap(draw, text, f, max_w)
        if len(lines) <= max_lines:
            return f, lines
    f = font(low)
    return f, wrap(draw, text, f, max_w)


def money(v):
    return f"${v:.2f}"


def pill(draw, xy, text, fnt, fill, fg=(255, 255, 255), pad=(26, 14)):
    x, y = xy
    tw = draw.textlength(text, font=fnt)
    asc, desc = fnt.getmetrics()
    box = (x, y, x + tw + pad[0] * 2, y + asc + desc + pad[1] * 2)
    draw.rounded_rectangle(box, radius=(box[3] - box[1]) // 2, fill=fill)
    draw.text((x + pad[0], y + pad[1]), text, font=fnt, fill=fg)
    return box


def label_for(r):
    """A truthful label picked from the recipe's own data."""
    if r["costPerServe"] <= 5:
        return "UNDER $5 AUD A SERVE"
    if r["protein"] >= 45:
        return f"{r['protein']}G PROTEIN"
    if r["protein"] >= 40:
        return "HIGH PROTEIN DINNER"
    return "FREE RECIPE"


def hero(r, focus=(0.5, 0.5)):
    base = grade(fit_crop(load_photo(r["image"]), W, H, focus)).convert("RGBA")
    base.alpha_composite(vgradient(W, 640, 0.86, 0.0), (0, 0))
    base.alpha_composite(vgradient(W, 620, 0.0, 0.93), (0, H - 620))
    d = ImageDraw.Draw(base)
    pill(d, (60, 60), label_for(r), font(34, "ExtraBold"), ORANGE)
    f, lines = fit_title(d, r["title"], W - 120, 3, 116, 70)
    y = 150
    for ln in lines:
        d.text((60, y), ln, font=f, fill=(255, 255, 255))
        y += int(f.size * 1.08)
    # bottom stats
    by = H - 330
    d.text((60, by), f"{money(r['costPerServe'])} AUD a serve", font=font(70), fill=(255, 255, 255))
    sub = f"{r['protein']}g protein  \u00b7  {r['time']}  \u00b7  \u00a3{r['costPerServeGBP']:.2f} UK"
    d.text((60, by + 92), sub, font=font(40, "SemiBold"), fill=YELLOW)
    d.text((60, H - 110), "Common Table", font=font(40), fill=(255, 255, 255))
    d.text((W - 60, H - 110), "commontablekitchen.com.au", font=font(36, "Medium"),
           fill=(235, 235, 235), anchor="ra")
    return base.convert("RGB")


STAPLE = re.compile(r"\bsalt\b|\bblack pepper\b|^pepper\b|^water\b", re.I)


def clean_ing(s):
    s = re.sub(r"\(.*?\)", "", s)
    s = s.split(",")[0].strip()
    s = re.sub(r"\s+", " ", s)
    return s


def main_first(items):
    """Put the big ingredients (200g/ml or more) first, keep recipe order otherwise."""
    def grams(t):
        m = re.match(r"^(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b", t)
        if not m:
            return 0
        v = float(m.group(1))
        return v * (1000 if m.group(2) in ("kg", "l") else 1)
    big = [i for i in items if grams(i) >= 200]
    rest = [i for i in items if grams(i) < 200]
    return big + rest


def card(r, focus=(0.5, 0.5)):
    base = Image.new("RGB", (W, H), GREEN)
    ph = grade(fit_crop(load_photo(r["image"]), 880, 520, focus))
    mask = Image.new("L", (880, 520), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 880, 520), radius=36, fill=255)
    base.paste(ph, (60, 60), mask)
    d = ImageDraw.Draw(base)
    f, lines = fit_title(d, r["title"], W - 120, 2, 84, 56)
    y = 620
    for ln in lines:
        d.text((60, y), ln, font=f, fill=CREAM)
        y += int(f.size * 1.1)
    y += 14
    d.text((60, y), "WHAT YOU NEED", font=font(34, "ExtraBold"), fill=YELLOW)
    y += 62
    items = [clean_ing(i) for i in r["ingredients"]]
    items = main_first([i for i in items if i and not STAPLE.search(i)])
    sy = H - 250
    room = (sy - 30 - y) // 56
    show = items[:max(room - (1 if len(items) > room else 0), 3)]
    fi = font(40, "SemiBold")
    for it in show:
        while d.textlength(it, font=fi) > W - 160 and len(it) > 8:
            it = it[:-1]
        d.ellipse((60, y + 15, 76, y + 31), fill=ORANGE)
        d.text((100, y), it, font=fi, fill=CREAM)
        y += 56
    more = len(items) - len(show)
    if more > 0:
        d.text((100, y), f"+ {more} more in the full recipe", font=font(34, "Medium"), fill=YELLOW)
    # stats strip
    d.rounded_rectangle((60, sy, W - 60, sy + 120), radius=30, fill=CREAM)
    cols = [f"{money(r['costPerServe'])} AUD a serve", f"{r['protein']}g protein", r["time"]]
    cw = (W - 120) / 3
    size = 34
    while size > 20 and any(d.textlength(c, font=font(size, "ExtraBold")) > cw - 24 for c in cols):
        size -= 2
    fs = font(size, "ExtraBold")
    for i, c in enumerate(cols):
        d.text((60 + cw * i + cw / 2, sy + 60), c, font=fs, fill=GREEN, anchor="mm")
    d.text((W / 2, H - 80), "Free recipe: commontablekitchen.com.au", font=font(34, "SemiBold"),
           fill=CREAM, anchor="mm")
    return base


ORDER = [
    "halal-chicken-over-rice", "chicken-tikka", "sticky-beef-mince", "one-pot-creamy-paprika-beef-pasta",
    "poke-bowl", "beef-keema-matar", "taiwanese-beef-noodle-soup", "thai-basil-beef", "bolognese",
    "lasagne", "grilled-chicken-burger", "burrito-bowl", "beef-mince-burrito-bowl", "chilli-con-carne",
    "drunken-noodles", "peanut-noodles", "korean-beef-mince-rice-bowl", "butternut-squash-chicken-curry",
    "carbonara", "chicken-sundried-tomato-spinach-risotto", "kerala-chicken-curry", "thai-red-chicken-curry",
    "korean-fried-chicken", "chorizo-tacos", "coconut-braised-beef-red-curry", "creamy-tomato-ravioli",
    "panang-curry", "beef-burger", "spiced-beef-meatball-bowl", "chicken-pesto-pasta",
]
BOARD = os.environ.get("PIN_BOARD", "Common Table")
START = datetime.date(2026, 12, 23)
SLOTS_UTC = {"hero": "09:00:00", "card": "22:00:00"}


def title_for(kind, r):
    t = r["title"]
    if kind == "hero":
        out = f"{t} Recipe: {r['protein']}g Protein, {money(r['costPerServe'])} AUD a Serve"
    else:
        out = f"How to Make {t} ({r['time']}, {money(r['costPerServe'])} AUD a Serve)"
    return out if len(out) <= 100 else out[:97].rstrip() + "..."


def desc_for(kind, r):
    base = r["excerpt"].strip().replace(" \u2014 ", ", ")
    if not base.endswith("."):
        base += "."
    stats = (f" {money(r['costPerServe'])} AUD a serve (\u00a3{r['costPerServeGBP']:.2f} in the UK), "
             f"{r['protein']}g protein, serves {r['servings']}, {r['time']}.")
    tail = " Full recipe free at commontablekitchen.com.au."
    out = base + stats + tail
    if len(out) > 500:
        out = (stats.strip() + tail)
    return out


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "test"
    recipes = {os.path.basename(r["url"])[:-5]: r for r in json.load(open(os.path.join(ROOT, "recipes/recipes.json")))}
    if mode == "test":
        out = "/tmp/pintest"
        os.makedirs(out, exist_ok=True)
        for slug in ("chicken-tikka", "lasagne", "grilled-chicken-burger"):
            hero(recipes[slug]).save(f"{out}/hero-{slug}.jpg", quality=90)
            card(recipes[slug]).save(f"{out}/card-{slug}.jpg", quality=90)
        print("ok")
        return
    outdir = os.path.join(ROOT, "pins", "v2")
    os.makedirs(outdir, exist_ok=True)
    rows = []
    n = len(ORDER)
    for i in range(n):
        day = START + datetime.timedelta(days=i)
        pair = (("hero", ORDER[i]), ("card", ORDER[(i + n // 2) % n]))
        for kind, slug in pair:
            r = recipes[slug]
            img = hero(r) if kind == "hero" else card(r)
            name = f"v2-{kind}-{slug}.jpg"
            img.save(os.path.join(outdir, name), quality=88, optimize=True)
            rows.append({
                "Title": title_for(kind, r),
                "Media URL": f"{SITE}/pins/v2/{name}",
                "Pinterest board": BOARD,
                "Thumbnail": "",
                "Description": desc_for(kind, r),
                "Link": f"{SITE}/{r['url']}",
                "Publish date": f"{day.isoformat()}T{SLOTS_UTC[kind]}",
                "Keywords": ", ".join(r.get("tags", [])),
            })
    rows.sort(key=lambda x: x["Publish date"])
    path = os.path.join(outdir, "pinterest-upload-v2.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "pins ->", path)


if __name__ == "__main__":
    main()
