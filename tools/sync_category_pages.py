#!/usr/bin/env python3
"""Keep the Weeknight / Sunday / Single Night pages in step with recipes/recipes.json.

For each page, every recipe whose "category" (or "alsoIn") matches gets a card.
Existing cards are left exactly as written; missing ones are appended using the
recipe's title, image and excerpt. The page's ItemList structured data is then
rebuilt from the cards so it always matches what visitors see.

Cards for recipes that no longer belong on a page are reported, never removed.

It also:
- makes small card-sized copies of recipe photos in images/thumbs/ (cards are
  only ~220px tall, so they don't need the full-size photo), and points the
  cards on these pages at them;
- shows protein and estimated cost per serve (the "protein" and
  "costPerServe" fields in recipes.json) on recipe pages and cards;
- adds "Kitchen Gear I Use" Amazon affiliate links (recipes/gear.json) to
  the recipes that use each item, and refreshes kitchen-gear.html;
- writes the recipe cards straight into the HTML of the collection pages
  (High Protein, Fast, ...), so search engines see the recipes and links
  without having to run JavaScript.

Run from the site root:  python3 tools/sync_category_pages.py
"""
import html
import json
import os
import re
import sys
from urllib.parse import quote, unquote

SITE = "https://commontablekitchen.com.au/"
PAGES = [
    ("weeknight.html", "weeknight", "Weeknight Recipes"),
    ("sunday.html", "sunday", "Sunday Recipes"),
    ("singlenight.html", "single night", "Single Night Recipes"),
]

CARD_RE = re.compile(
    r'        <a class="card section-card" href="(recipes/[^"]+)">.*?<h2>(.*?)</h2>.*?</a>\n\n',
    re.S,
)


COLLECTIONS = [
    ("high-protein.html", {"tag": "high protein"}),
    ("fresh.html", {"tag": "fresh"}),
    ("fast.html", {"tag": "quick"}),
    ("slow-cook.html", {"tag": "slow cook"}),
    ("meal-prep.html", {"tag": "meal prep"}),
    ("dinner-for-two.html", {"maxServings": 2}),
    ("party-food.html", {"tag": "sharing"}),
    ("cheap-dinners.html", {"maxCost": 5, "sort": "cost"}),
    ("beef-mince-recipes.html", {"ingredient": r"beef mince|bolognese sauce"}),
    ("chicken-thigh-recipes.html", {"ingredient": r"chicken thigh"}),
]
THUMB_WIDTH = 800


def thumb_path(image):
    """images/foo.jpg -> images/thumbs/foo.jpg, creating the thumbnail if needed."""
    src = unquote(image)
    if not src.startswith("images/") or src.startswith("images/thumbs/"):
        return src
    dest = "images/thumbs/" + src[len("images/"):]
    if not os.path.exists(src):
        return src
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return dest if os.path.exists(dest) else src
    if not os.path.exists(dest) or os.path.getmtime(dest) < os.path.getmtime(src):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im)
            if im.width > THUMB_WIDTH:
                im = im.resize((THUMB_WIDTH, round(im.height * THUMB_WIDTH / im.width)), Image.LANCZOS)
            im.convert("RGB").save(dest, "JPEG", quality=78, optimize=True, progressive=True)
    return dest


def thumbify_cards(page):
    """Point existing section cards at their thumbnails, with matching width/height."""
    def swap(m):
        thumb = thumb_path(m.group(1))
        return f'<img class="section-card-image" src="{html.escape(quote(thumb), quote=True)}"{image_size_attrs(thumb)}'
    return re.sub(r'<img class="section-card-image" src="([^"]+)"(?: width="\d+" height="\d+")?', swap, page)


def collection_matches(recipe, config):
    if "tag" in config:
        return config["tag"] in recipe.get("tags", [])
    if "maxServings" in config:
        return isinstance(recipe.get("servings"), (int, float)) and recipe["servings"] <= config["maxServings"]
    if "maxCost" in config:
        return isinstance(recipe.get("costPerServe"), (int, float)) and recipe["costPerServe"] < config["maxCost"]
    if "ingredient" in config:
        return any(re.search(config["ingredient"], i, re.I) for i in recipe.get("ingredients", []))
    return False


def card_meta(recipe):
    parts = [recipe.get("time", "")]
    if recipe.get("protein"):
        parts.append(f'{recipe["protein"]}g protein')
    if recipe.get("costPerServe"):
        parts.append(f'~{fmt_cost(recipe["costPerServe"])} AUD'
                     + (f' / £{recipe["costPerServeGBP"]:.2f}' if recipe.get("costPerServeGBP") else "")
                     + ' a serve')
    return " • ".join(p for p in parts if p)


def build_collection_card(recipe, index):
    e = lambda text: html.escape(str(text), quote=True)
    tag = (recipe.get("tags") or ["Recipe"])[0]
    thumb = thumb_path(recipe["image"])
    lazy = ' loading="lazy"' if index >= 3 else ""
    return (
        f'    <a class="recipe-card" href="{e(recipe["url"])}">\n'
        f'      <img src="{e(quote(thumb))}"{image_size_attrs(thumb)} alt="{e(recipe["title"])}" class="recipe-image"{lazy}>\n'
        f'      <div class="recipe-content">\n'
        f'        <h3>{e(recipe["title"])}</h3>\n'
        f'        <p>{e(recipe.get("excerpt", ""))}</p>\n'
        f'        <div class="collection-recipe-meta">{e(card_meta(recipe))}</div>\n'
        f'        <span class="tag">{e(tag[:1].upper() + tag[1:])}</span>\n'
        f'      </div>\n'
        f'    </a>\n'
    )


def sync_collection(filename, config, recipes):
    page = open(filename, encoding="utf-8").read()
    matches = sorted((r for r in recipes if collection_matches(r, config)), key=lambda r: r["title"].casefold())
    if config.get("sort") == "cost":
        matches.sort(key=lambda r: r.get("costPerServe", 999))
    cards = "".join(build_collection_card(r, i) for i, r in enumerate(matches))
    grid = f'<div class="recipe-grid" id="collectionGrid">\n{cards}  </div>\n</main>'
    page, n = re.subn(r'<div class="recipe-grid" id="collectionGrid">.*?</div>\s*</main>',
                      lambda m: grid, page, count=1, flags=re.S)
    if not n:
        sys.exit(f"No collection grid found in {filename}")
    count = f'{len(matches)} recipe{"" if len(matches) == 1 else "s"}'
    page = re.sub(r'(<p class="collection-count" id="collectionCount">).*?(</p>)',
                  lambda m: m.group(1) + count + m.group(2), page, count=1)

    heading = re.search(r"<h1>(.*?)</h1>", page, re.S)
    schema = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": html.unescape(heading.group(1).strip()) if heading else filename,
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": r["title"], "url": SITE + r["url"]}
            for i, r in enumerate(matches)
        ],
    }
    block = ('<script type="application/ld+json" id="collection-item-list">\n'
             + json.dumps(schema, indent=2, ensure_ascii=False) + "\n</script>\n")
    if 'id="collection-item-list"' in page:
        page = re.sub(r'<script type="application/ld\+json" id="collection-item-list">.*?</script>\n',
                      lambda m: block, page, count=1, flags=re.S)
    else:
        page = page.replace("</head>", block + "</head>", 1)
    open(filename, "w", encoding="utf-8").write(page)
    print(f"{filename}: {len(matches)} recipes")


def fmt_cost(value):
    return f"${value:.2f}"


def highlights_html(recipe):
    items = []
    if recipe.get("protein"):
        items.append(f'<li><strong>{recipe["protein"]}g</strong> protein a serve</li>')
    if recipe.get("costPerServe"):
        items.append(f'<li title="Estimated from regular Coles and Woolworths prices in Australian dollars, counting the amount of each ingredient used">'
                     f'<strong>~{fmt_cost(recipe["costPerServe"])} AUD</strong> a serve</li>')
        if recipe.get("costPerServeGBP"):
            items.append(f'<li title="Estimated from regular Tesco and Sainsbury&#39;s prices in pounds, counting the amount of each ingredient used">'
                         f'<strong>~£{recipe["costPerServeGBP"]:.2f}</strong> a serve in the UK</li>')
    if not items:
        return ""
    return '<ul class="recipe-highlights" aria-label="Per serve">' + "".join(items) + "</ul>\n"


def sync_recipe_highlights(recipes):
    """Show protein and estimated cost per serve on each recipe page, and add protein to its structured data."""
    updated = 0
    for recipe in recipes:
        path = recipe["url"]
        if not os.path.exists(path):
            continue
        page = original = open(path, encoding="utf-8").read()
        block = highlights_html(recipe)
        page = re.sub(r'[ \t]*<ul class="recipe-highlights".*?</ul>\n', "", page, flags=re.S)
        if block:
            page, n = re.subn(r'(\n)([ \t]*)(<div class="recipe-share">)',
                              lambda m: m.group(1) + m.group(2) + block + m.group(2) + m.group(3), page, count=1)
            if not n:
                print(f"  note: no share buttons in {path}, so protein/cost not shown there")
        if recipe.get("protein"):
            protein = f'"proteinContent": "{recipe["protein"]} g"'
            if '"proteinContent"' in page:
                page = re.sub(r'"proteinContent": "[^"]*"', protein, page, count=1)
            else:
                page = re.sub(r'("calories": "[^"]*")', lambda m: m.group(1) + ", " + protein, page, count=1)
        if page != original:
            open(path, "w", encoding="utf-8").write(page)
            updated += 1
    print(f"recipe pages: protein/cost updated on {updated}")


AFFILIATE_NOTE = "As an Amazon Associate I earn from qualifying purchases."
GEAR_PAGE = "kitchen-gear.html"


def gear_link(item, label):
    e = lambda text: html.escape(str(text), quote=True)
    return (f'<a href="{e(item["url"])}" target="_blank" rel="sponsored nofollow noopener" '
            f'data-affiliate="{e(item["id"])}">{e(label)}</a>')


def sync_gear(recipes):
    """Add a "Kitchen Gear I Use" box (Amazon affiliate links) to recipes, and refresh kitchen-gear.html."""
    if not os.path.exists("recipes/gear.json"):
        return
    gear = json.load(open("recipes/gear.json", encoding="utf-8"))
    titles = {r["url"][len("recipes/"):-len(".html")]: r["title"] for r in recipes}
    for item in gear:
        for slug in item["recipes"]:
            if slug not in titles:
                print(f"  note: gear '{item['id']}' lists unknown recipe '{slug}'")

    updated = 0
    for slug in titles:
        path = f"recipes/{slug}.html"
        if not os.path.exists(path):
            continue
        page = original = open(path, encoding="utf-8").read()
        page = re.sub(r'[ \t]*<section class="recipe-gear">.*?</section>\n\n', "", page, flags=re.S)
        items = [g for g in gear if slug in g["recipes"]]
        if items:
            anchor = (re.search(r'\n([ \t]*)<h2 class="section-title">Frequently Asked Questions</h2>', page)
                      or re.search(r'\n([ \t]*)<h2 class="section-title">Related Recipes</h2>', page))
            if anchor:
                ind = anchor.group(1)
                lines = [f'{ind}<section class="recipe-gear">',
                         f'{ind}  <h2 class="section-title">Kitchen Gear I Use</h2>',
                         f'{ind}  <ul class="gear-list">']
                lines += [f'{ind}    <li>{gear_link(g, g["name"])}: {html.escape(g["blurb"])}</li>' for g in items]
                lines += [f'{ind}  </ul>',
                          f'{ind}  <p class="affiliate-note">{AFFILIATE_NOTE} <a href="../{GEAR_PAGE}">See all the gear I use</a>.</p>',
                          f'{ind}</section>', "", ""]
                page = page[:anchor.start() + 1] + "\n".join(lines) + page[anchor.start() + 1:]
            else:
                print(f"  note: nowhere to put gear in {path}")
        if page != original:
            open(path, "w", encoding="utf-8").write(page)
            updated += 1

    if os.path.exists(GEAR_PAGE):
        page = open(GEAR_PAGE, encoding="utf-8").read()
        cards = []
        for g in gear:
            used = [f'<a href="recipes/{s}.html">{html.escape(titles[s])}</a>' for s in g["recipes"] if s in titles]
            cards.append(
                '  <article class="gear-card">\n'
                f'    <h2>{html.escape(g["name"])}</h2>\n'
                f'    <p>{html.escape(g["blurb"])}</p>\n'
                f'    <p class="gear-buy">{gear_link(g, "View on Amazon")}</p>\n'
                + (f'    <p class="gear-used">Used in: {", ".join(used)}</p>\n' if used else "")
                + '  </article>\n')
        block = "<!-- gear-list:start -->\n" + "".join(cards) + "  <!-- gear-list:end -->"
        page = re.sub(r"<!-- gear-list:start -->.*?<!-- gear-list:end -->", lambda m: block, page, flags=re.S)
        open(GEAR_PAGE, "w", encoding="utf-8").write(page)
    print(f"gear: {len(gear)} items, recipe pages updated: {updated}")


def image_size_attrs(path):
    """width/height attributes for a local image, so the browser can reserve space."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            return f' width="{im.width}" height="{im.height}"'
    except Exception:
        return ""


def build_card(recipe):
    tag = (recipe.get("tags") or ["Recipe"])[0].title()
    e = lambda text: html.escape(text, quote=True)
    return (
        f'        <a class="card section-card" href="{recipe["url"]}">\n'
        f'            <img class="section-card-image" src="{e(quote(thumb_path(recipe["image"])))}"{image_size_attrs(thumb_path(recipe["image"]))} alt="{e(recipe["title"])}" loading="lazy">\n'
        f'            <div class="section-card-content">\n'
        f'                <h2>{e(recipe["title"])}</h2>\n'
        f'                <p>{e(recipe.get("excerpt", ""))}</p>\n'
        f'                <span class="tag">{e(tag)}</span>\n'
        f'            </div>\n'
        f'        </a>\n\n'
    )


def rebuild_item_list(page, list_name, cards):
    match = re.search(
        r'("@type": "ItemList",\s*"name": "' + re.escape(list_name) + r'".*?"itemListElement": \[\n)(.*?)(\n\s*\])',
        page,
        re.S,
    )
    if not match:
        sys.exit(f"Couldn't find the {list_name} ItemList")
    indent = re.match(r"\s*", match.group(2)).group(0)
    items = ",\n".join(
        f'{indent}{{"@type": "ListItem", "position": {i}, "name": {json.dumps(html.unescape(title), ensure_ascii=False)}, "url": "{SITE}{url}"}}'
        for i, (url, title) in enumerate(cards, 1)
    )
    return page[: match.start(2)] + items + page[match.end(2):]


def main():
    recipes = json.load(open("recipes/recipes.json", encoding="utf-8"))
    for filename, category, list_name in PAGES:
        page = open(filename, encoding="utf-8").read()
        wanted = [r for r in recipes if r.get("category") == category or category in r.get("alsoIn", [])]
        cards = CARD_RE.findall(page)
        if not cards:
            sys.exit(f"No recipe cards found in {filename}")
        on_page = {url for url, _ in cards}

        missing = [r for r in wanted if r["url"] not in on_page]
        if missing:
            last_card_end = list(CARD_RE.finditer(page))[-1].end()
            page = page[:last_card_end] + "".join(build_card(r) for r in missing) + page[last_card_end:]
            cards = CARD_RE.findall(page)

        page = rebuild_item_list(page, list_name, cards)
        page = thumbify_cards(page)
        open(filename, "w", encoding="utf-8").write(page)

        stray = sorted(on_page - {r["url"] for r in wanted})
        print(f"{filename}: {len(cards)} cards, added {len(missing)}"
              + (f" ({', '.join(r['title'] for r in missing)})" if missing else ""))
        for url in stray:
            print(f"  note: {url} is on this page but its category says otherwise (add it to alsoIn to make that explicit)")

    for filename, config in COLLECTIONS:
        sync_collection(filename, config, recipes)
    sync_recipe_highlights(recipes)
    sync_gear(recipes)


if __name__ == "__main__":
    main()
