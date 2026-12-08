"""Give Google what it asks for to show a recipe photo next to search results.

For every recipe page this:
  * makes 1x1, 4x3 and 16x9 crops of the recipe photo (1200px wide) in images/schema/,
  * lists all three in the page's Recipe structured data (Google's recommended set),
  * adds <meta name="robots" content="index,follow,max-image-preview:large">,
  * adds each recipe's photo to sitemap.xml as an image sitemap entry.

Safe to re-run; run it after adding a new recipe page.
"""
import glob, os, re
from urllib.parse import unquote, quote
from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://commontablekitchen.com.au/"
RATIOS = {"1x1": (1200, 1200), "4x3": (1200, 900), "16x9": (1200, 675)}
ROBOTS = '<meta name="robots" content="index,follow,max-image-preview:large">'

def crops(slug, src):
    out = os.path.join(ROOT, "images", "schema"); os.makedirs(out, exist_ok=True)
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    urls = []
    for name, size in RATIOS.items():
        path = os.path.join(out, f"{slug}-{name}.jpg")
        ImageOps.fit(im, size, Image.LANCZOS, centering=(0.5, 0.5)).save(path, "JPEG", quality=80, optimize=True, progressive=True)
        urls.append(f"{SITE}images/schema/{slug}-{name}.jpg")
    return urls

def schema_image_urls(slug):
    return [f"{SITE}images/schema/{slug}-{n}.jpg" for n in RATIOS]

def main():
    photos = {}
    for page in sorted(glob.glob(os.path.join(ROOT, "recipes", "*.html"))):
        text = open(page, encoding="utf-8").read()
        if '"@type": "Recipe"' not in text:
            continue
        slug = os.path.basename(page)[:-5]
        m = re.search(r'  "image": (?:"([^"]+)"|\[[^\]]*\]),\n', text)
        assert m, slug
        if m.group(1):
            original = m.group(1)
        else:  # already converted: find the original from og:image
            original = re.search(r'<meta property="og:image" content="([^"]+)"', text).group(1)
        src = os.path.join(ROOT, unquote(original[len(SITE):]))
        urls = crops(slug, src)
        arr = '  "image": [\n' + ",\n".join(f'    "{u}"' for u in urls) + '\n  ],\n'
        text = text[:m.start()] + arr + text[m.end():]
        if "max-image-preview" not in text:
            text = re.sub(r'(<meta name="description" content="[^"]*">\n)', r'\1' + ROBOTS + "\n", text, count=1)
            assert ROBOTS in text, slug
        open(page, "w", encoding="utf-8").write(text)
        photos[f"{SITE}recipes/{slug}.html"] = (original, urls[0])

    sm_path = os.path.join(ROOT, "sitemap.xml")
    sm = open(sm_path, encoding="utf-8").read()
    sm = re.sub(r"[ \t]*<image:image>.*?</image:image>\n?", "", sm, flags=re.S)
    sm = re.sub(r"\n[ \t]*\n([ \t]*</url>)", r"\n\1", sm)
    if "xmlns:image" not in sm:
        sm = sm.replace('xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
                        'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"', 1)
    missing = []
    for loc, (original, square) in photos.items():
        tag = f"<loc>{loc}</loc>"
        if tag not in sm:
            missing.append(loc); continue
        i = sm.index(tag); j = sm.index("</url>", i)
        sm = (sm[:j] + f"  <image:image><image:loc>{original}</image:loc></image:image>\n"
              f"    <image:image><image:loc>{square}</image:loc></image:image>\n  " + sm[j:])
    open(sm_path, "w", encoding="utf-8").write(sm)
    print(f"{len(photos)} recipe pages updated; {len(photos) - len(missing)} added to the image sitemap")
    if missing:
        print("not in sitemap.xml:", *missing, sep="\n  ")

if __name__ == "__main__":
    main()
