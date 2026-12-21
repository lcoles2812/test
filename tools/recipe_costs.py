"""Line-by-line cost of every Common Table recipe, priced twice: in Australia (AUD, regular Coles/Woolworths
shelf prices, Dec 2026) and in the UK (GBP, regular Tesco/Sainsbury's shelf prices, Dec 2026). Not specials.

Each recipe lists (ingredient, cost of the amount the recipe uses). Pantry items are charged for the amount
used, not the whole jar. Optional ingredients are left out. Where a dish is served on rice that the recipe
doesn't list, a 75g-uncooked serve of rice is added per person.
Run from the site root: python3 tools/recipe_costs.py
Writes tools/recipe_costs.csv (every line) and tools/recipe_cost_summary.csv (per recipe, the
cost in recipes.json vs this calculation). To change a price, edit the tables below, run this, then
run with --apply to write the new per-serve figures (costPerServe, costPerServeGBP) into
recipes/recipes.json, then run tools/sync_category_pages.py.
"""
import csv, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tools")

# ---- Australian price list, AUD (what you pay at the shelf, and the per-unit price used) ----
KG = {  # $ per kg
    "chicken thigh fillet": 16.0, "chicken breast fillet": 14.0, "chicken mince": 15.0,
    "beef mince (regular)": 15.4, "beef mince (lean/premium)": 20.0, "beef chuck": 20.0, "beef shank/short rib": 21.0,
    "rump steak": 30.0, "sirloin/porterhouse steak": 38.0, "lamb leg (boneless/sliced)": 22.0, "lamb leg (bone-in)": 14.0,
    "salmon fillet, skin on": 42.0, "whole fish (barramundi/snapper)": 20.0, "king prawns, raw shell-on": 30.0,
    "prawns, raw peeled": 40.0, "chorizo sausage": 19.0, "pancetta/guanciale": 45.0,
    "Greek yoghurt": 6.0, "butter": 20.0, "parmesan": 32.0, "pecorino": 45.0, "feta": 25.0, "grated cheese": 16.0,
    "sour cream": 10.0,
    "rice (basmati/jasmine)": 3.5, "arborio rice": 4.5, "dried pasta": 4.0, "egg pasta (pappardelle)": 10.7,
    "lasagne sheets": 8.0, "fresh udon/hokkien noodles": 5.5, "fresh rice noodles": 7.5, "fresh wheat noodles": 7.5,
    "pearl couscous": 7.0, "orzo": 5.0, "quinoa": 9.0, "panko": 15.0, "plain/SR flour": 1.5, "cornflour": 6.7,
    "sundried tomatoes": 35.0, "pine nuts": 75.0, "pumpkin seeds": 25.0, "frozen peas": 3.3, "fresh ravioli": 16.0,
    "sweet potato": 4.0, "potatoes": 3.0, "butternut pumpkin": 3.0, "carrots": 2.5, "green beans": 7.0,
    "baby spinach": 25.0, "broccolini": 17.5, "cherry tomatoes": 14.0, "basil": 70.0, "rocket": 25.0,
}
ML = {  # $ per litre
    "stock (carton)": 2.0, "milk": 1.6, "thickened cream": 11.0, "coconut milk/cream": 5.0, "cheap wine": 13.0,
    "Shaoxing wine": 5.3, "neutral oil (frying)": 4.5,
}
EACH = {
    "onion": 0.40, "red onion": 0.60, "garlic clove": 0.12, "garlic bulb": 1.20, "capsicum": 1.60, "tomato": 0.80,
    "Lebanese cucumber": 0.80, "continental cucumber": 1.50, "lemon": 1.00, "lime": 0.80, "spring onion stalk": 0.30,
    "herb bunch": 3.00, "herb handful (1/2 bunch)": 1.50, "broccoli head": 2.50, "avocado": 1.50, "mango": 2.00,
    "fresh chilli": 0.30, "jalapeno": 0.50, "egg": 0.58, "Dutch carrot": 0.40, "baby bok choy": 0.65,
    "can tomatoes 400g": 1.10, "can black beans 400g": 1.60, "can chickpeas 400g": 1.10, "can corn (1 cup)": 0.65,
    "small tortilla": 0.44, "corn tortilla": 0.50, "taco shell": 0.25, "brioche bun": 1.25, "cheddar slice": 0.40,
    "gravy (packet)": 1.50, "lemongrass stalk": 1.00, "pomegranate (3/4 cup arils)": 2.60, "edamame (1 cup frozen)": 1.00,
    "kimchi (1/2 cup)": 1.50, "guacamole (1 cup, homemade)": 3.50, "pico de gallo (1 cup, homemade)": 1.50,
    "lettuce (2 cups)": 1.00, "whole spices (star anise, cinnamon, Sichuan pepper, bay)": 0.80,
    "curry leaves (12 leaves)": 0.75,
    "cooked chicken (450g, from a BBQ chicken)": 9.00,
}
SPOON = {  # $ per tablespoon (a teaspoon is a third)
    "ground spice / dried herb": 0.45, "olive oil": 0.15, "neutral oil": 0.07, "soy sauce": 0.15, "dark soy sauce": 0.15,
    "oyster sauce": 0.20, "fish sauce": 0.15, "rice vinegar": 0.10, "red wine vinegar": 0.10, "balsamic vinegar": 0.15,
    "sesame oil": 0.35, "mirin": 0.20, "honey": 0.25, "sugar": 0.05, "palm sugar": 0.20, "miso": 0.45,
    "tomato paste": 0.14, "peanut butter": 0.13, "chipotle in adobo": 0.35, "gochujang": 0.30, "curry paste": 0.35,
    "doubanjiang": 0.30, "chilli crisp": 0.50, "sriracha": 0.15, "mayonnaise/aioli": 0.15, "relish": 0.30,
    "capers": 0.40, "cocoa": 0.20, "sesame seeds": 0.15, "lemon/lime juice (bottled)": 0.10, "ginger, fresh grated": 0.30,
    "ghee": 0.40, "chilli flakes": 0.30, "garlic salt": 0.30,
}

# ---- UK price list, GBP: regular Tesco/Sainsbury's shelf prices (same items, same units) ----
KG_GBP = {  # £ per kg
    "chicken thigh fillet": 7.25, "chicken breast fillet": 8.00, "chicken mince": 8.00,
    "beef mince (regular)": 7.00, "beef mince (lean/premium)": 9.50, "beef chuck": 11.0, "beef shank/short rib": 12.0,
    "rump steak": 20.0, "sirloin/porterhouse steak": 26.0, "lamb leg (boneless/sliced)": 20.0, "lamb leg (bone-in)": 11.0,
    "salmon fillet, skin on": 18.0, "whole fish (barramundi/snapper)": 14.0, "king prawns, raw shell-on": 15.0,
    "prawns, raw peeled": 20.0, "chorizo sausage": 12.0, "pancetta/guanciale": 20.0,
    "Greek yoghurt": 2.50, "butter": 8.00, "parmesan": 20.0, "pecorino": 22.0, "feta": 10.0, "grated cheese": 8.00,
    "sour cream": 5.00,
    "rice (basmati/jasmine)": 1.90, "arborio rice": 2.50, "dried pasta": 1.50, "egg pasta (pappardelle)": 5.00,
    "lasagne sheets": 3.50, "fresh udon/hokkien noodles": 5.00, "fresh rice noodles": 6.00, "fresh wheat noodles": 5.00,
    "pearl couscous": 5.00, "orzo": 3.00, "quinoa": 6.00, "panko": 8.00, "plain/SR flour": 0.80, "cornflour": 4.00,
    "sundried tomatoes": 15.0, "pine nuts": 40.0, "pumpkin seeds": 9.00, "frozen peas": 1.20, "fresh ravioli": 8.00,
    "sweet potato": 1.50, "potatoes": 1.00, "butternut pumpkin": 1.30, "carrots": 0.70, "green beans": 5.00,
    "baby spinach": 8.00, "broccolini": 10.0, "cherry tomatoes": 5.00, "basil": 28.0, "rocket": 8.00,
}
ML_GBP = {  # £ per litre
    "stock (carton)": 1.00, "milk": 0.75, "thickened cream": 5.00, "coconut milk/cream": 2.25, "cheap wine": 8.00,
    "Shaoxing wine": 5.00, "neutral oil (frying)": 1.80,
}
EACH_GBP = {
    "onion": 0.12, "red onion": 0.20, "garlic clove": 0.05, "garlic bulb": 0.30, "capsicum": 0.70, "tomato": 0.25,
    "Lebanese cucumber": 0.40, "continental cucumber": 0.75, "lemon": 0.35, "lime": 0.30, "spring onion stalk": 0.10,
    "herb bunch": 0.80, "herb handful (1/2 bunch)": 0.40, "broccoli head": 0.75, "avocado": 0.80, "mango": 1.00,
    "fresh chilli": 0.15, "jalapeno": 0.30, "egg": 0.25, "Dutch carrot": 0.25, "baby bok choy": 0.35,
    "can tomatoes 400g": 0.50, "can black beans 400g": 0.80, "can chickpeas 400g": 0.55, "can corn (1 cup)": 0.40,
    "small tortilla": 0.20, "corn tortilla": 0.30, "taco shell": 0.12, "brioche bun": 0.45, "cheddar slice": 0.18,
    "gravy (packet)": 0.50, "lemongrass stalk": 0.50, "pomegranate (3/4 cup arils)": 1.30, "edamame (1 cup frozen)": 0.70,
    "kimchi (1/2 cup)": 1.00, "guacamole (1 cup, homemade)": 1.60, "pico de gallo (1 cup, homemade)": 0.70,
    "lettuce (2 cups)": 0.50, "whole spices (star anise, cinnamon, Sichuan pepper, bay)": 0.40,
    "curry leaves (12 leaves)": 0.40,
    "cooked chicken (450g, from a BBQ chicken)": 5.00,
}
SPOON_GBP = {  # £ per tablespoon
    "ground spice / dried herb": 0.25, "olive oil": 0.10, "neutral oil": 0.03, "soy sauce": 0.06, "dark soy sauce": 0.06,
    "oyster sauce": 0.10, "fish sauce": 0.08, "rice vinegar": 0.06, "red wine vinegar": 0.05, "balsamic vinegar": 0.08,
    "sesame oil": 0.15, "mirin": 0.10, "honey": 0.10, "sugar": 0.02, "palm sugar": 0.10, "miso": 0.25,
    "tomato paste": 0.05, "peanut butter": 0.07, "chipotle in adobo": 0.25, "gochujang": 0.18, "curry paste": 0.20,
    "doubanjiang": 0.18, "chilli crisp": 0.30, "sriracha": 0.07, "mayonnaise/aioli": 0.06, "relish": 0.15,
    "capers": 0.20, "cocoa": 0.10, "sesame seeds": 0.08, "lemon/lime juice (bottled)": 0.05, "ginger, fresh grated": 0.12,
    "ghee": 0.25, "chilli flakes": 0.15, "garlic salt": 0.12,
}
TABLES = {"AUD": {"KG": KG, "ML": ML, "EACH": EACH, "SPOON": SPOON},
          "GBP": {"KG": KG_GBP, "ML": ML_GBP, "EACH": EACH_GBP, "SPOON": SPOON_GBP}}
for t in ("KG", "ML", "EACH", "SPOON"):
    assert set(TABLES["AUD"][t]) == set(TABLES["GBP"][t]), (t, set(TABLES["AUD"][t]) ^ set(TABLES["GBP"][t]))

lines = []

def kg(item, grams): return (item, f"{grams:g}g", "KG", grams / 1000)
def ml(item, mls): return (item, f"{mls:g}ml", "ML", mls / 1000)
def each(item, n=1): return (item, f"x{n:g}", "EACH", n)
def tbsp(item, n=1): return (item, f"{n:g} tbsp", "SPOON", n)
def tsp(item, n=1): return (item, f"{n:g} tsp", "SPOON", n / 3)
def rice_side(serves): return ("rice (basmati/jasmine)", f"{75*serves}g, served with", "KG", 0.075 * serves)
def cost(line, cur): item, _, table, qty = line; return TABLES[cur][table][item] * qty

C = 185  # grams of uncooked rice in a cup
R = {
 "beef-ragu": [kg("beef chuck", 800), each("onion"), kg("carrots", 120), each("garlic clove", 3), tbsp("tomato paste", 2),
     each("can tomatoes 400g"), ml("cheap wine", 150), ml("stock (carton)", 250), tbsp("olive oil", 2), kg("egg pasta (pappardelle)", 300)],
 "burrito-bowl": [kg("chicken thigh fillet", 400), tbsp("chipotle in adobo", 2), tbsp("lemon/lime juice (bottled)"), each("garlic clove", 3),
     tsp("ground spice / dried herb", 2), kg("rice (basmati/jasmine)", 300), each("can black beans 400g"), each("can corn (1 cup)"),
     each("capsicum"), each("onion"), kg("Greek yoghurt", 150), tbsp("mayonnaise/aioli")],
 "chicken-quinoa-crunch-salad": [each("cooked chicken (450g, from a BBQ chicken)"), kg("quinoa", 120), each("can chickpeas 400g"),
     each("Lebanese cucumber"), each("tomato", 2), each("red onion", 0.5), kg("feta", 120), tbsp("capers", 2), kg("pumpkin seeds", 70),
     each("pomegranate (3/4 cup arils)"), each("herb handful (1/2 bunch)"), each("herb handful (1/2 bunch)", 0.5)],
 "chicken-taco": [kg("chicken thigh fillet", 600), tbsp("chipotle in adobo", 2), each("garlic clove", 3), tsp("ground spice / dried herb"),
     tbsp("olive oil"), each("lime"), each("small tortilla", 12), each("guacamole (1 cup, homemade)"), kg("feta", 120), each("red onion"),
     each("tomato", 2)],
 "chicken-shawarma-sweet-potato": [kg("chicken thigh fillet", 800), tbsp("olive oil", 6), each("garlic clove", 7), each("lemon", 2),
     tsp("ground spice / dried herb", 11), kg("sweet potato", 1200), kg("butter", 40), ml("milk", 60), each("can chickpeas 400g", 2),
     kg("broccolini", 400), kg("Greek yoghurt", 250), tbsp("lemon/lime juice (bottled)"), each("herb bunch"), each("red onion"),
     tbsp("sesame seeds", 2)],
 "chicken-sundried-tomato-spinach-risotto": [kg("chicken breast fillet", 750), tbsp("olive oil", 2), each("onion", 1.5), each("garlic clove", 4),
     kg("arborio rice", 2 * 200), kg("sundried tomatoes", 100), kg("baby spinach", 60), ml("stock (carton)", 1900), kg("parmesan", 70),
     kg("butter", 40), each("lemon", 0.75)],
 "korean-beef-mince-rice-bowl": [kg("beef mince (regular)", 700), tbsp("neutral oil"), each("garlic clove", 7), tbsp("soy sauce", 2),
     tbsp("sesame oil"), tbsp("honey"), tbsp("gochujang"), kg("rice (basmati/jasmine)", 3 * 62), each("spring onion stalk", 4),
     each("fresh chilli"), tbsp("sesame seeds", 2), tbsp("mayonnaise/aioli", 8), tbsp("sriracha", 1.5), tbsp("lemon/lime juice (bottled)", 1.3),
     kg("Greek yoghurt", 250), tbsp("olive oil"), each("continental cucumber"), kg("carrots", 120), each("kimchi (1/2 cup)"),
     tsp("chilli crisp")],
 "chicken-tikka": [kg("chicken thigh fillet", 600), kg("Greek yoghurt", 150), tbsp("ground spice / dried herb", 4), each("garlic clove", 4),
     tbsp("ginger, fresh grated"), each("onion"), each("can tomatoes 400g"), ml("thickened cream", 100), kg("butter", 20),
     tbsp("lemon/lime juice (bottled)"), rice_side(4)],
 "drunken-noodles": [kg("chicken thigh fillet", 500), kg("fresh rice noodles", 400), each("garlic clove", 4), each("onion"),
     tbsp("ginger, fresh grated"), tsp("chilli flakes"), tbsp("soy sauce", 3), tbsp("oyster sauce", 2), tbsp("fish sauce"), tsp("honey", 2),
     kg("basil", 20), each("spring onion stalk", 2)],
 "lemon-broccolini-pasta": [kg("chicken breast fillet", 250), kg("dried pasta", 200), kg("broccolini", 200), each("garlic clove", 3),
     tsp("chilli flakes"), each("lemon"), tbsp("olive oil", 2), kg("parmesan", 30)],
 "lamb-pitta": [kg("lamb leg (boneless/sliced)", 700), tbsp("olive oil", 5), each("garlic clove", 5), tsp("ground spice / dried herb", 3),
     each("lemon"), each("tomato", 2), each("continental cucumber", 1.5), each("red onion", 0.5), each("herb handful (1/2 bunch)"),
     tbsp("lemon/lime juice (bottled)", 2), kg("Greek yoghurt", 600), kg("plain/SR flour", 300)],
 "korean-fried-chicken": [kg("chicken thigh fillet", 800), kg("plain/SR flour", 150), kg("cornflour", 90), tsp("ground spice / dried herb"),
     each("egg", 2), ml("neutral oil (frying)", 500), tbsp("gochujang", 2), tbsp("soy sauce", 2), tbsp("honey", 2), tbsp("rice vinegar"),
     each("garlic clove", 3), tbsp("sesame oil"), tbsp("sesame seeds"), each("spring onion stalk", 2), rice_side(4)],
 "panang-curry": [kg("chicken thigh fillet", 600), tbsp("curry paste", 2), ml("coconut milk/cream", 400), each("garlic clove", 4),
     each("capsicum"), kg("green beans", 100), tbsp("fish sauce"), rice_side(3)],
 "peanut-noodles": [kg("fresh udon/hokkien noodles", 500), kg("chicken mince", 500), tbsp("peanut butter", 3), tbsp("soy sauce", 2),
     tbsp("dark soy sauce"), tbsp("rice vinegar"), tbsp("chilli crisp"), tsp("honey", 2), each("garlic clove", 3), tbsp("ginger, fresh grated"),
     each("Lebanese cucumber", 0.5), each("spring onion stalk", 2), each("herb handful (1/2 bunch)"), each("lime")],
 "poke-bowl": [kg("chicken thigh fillet", 300), tbsp("soy sauce", 2), tbsp("honey"), tbsp("mirin"), tsp("sesame oil"),
     kg("rice (basmati/jasmine)", 62 * 2), kg("carrots", 120), each("edamame (1 cup frozen)"), each("Lebanese cucumber"),
     each("can corn (1 cup)"), each("spring onion stalk", 2), tbsp("mayonnaise/aioli"), tbsp("sriracha")],
 "prawn-pasta": [kg("prawns, raw peeled", 200), each("garlic clove", 3), tsp("chilli flakes"), ml("cheap wine", 100), each("lemon"),
     kg("dried pasta", 200), each("herb handful (1/2 bunch)", 0.33)],
 "paprika-chicken-romesco": [kg("chicken thigh fillet", 800), tbsp("olive oil", 5), each("garlic clove", 8), tsp("ground spice / dried herb", 5),
     each("lemon", 1.5), each("capsicum", 2), each("tomato"), kg("pumpkin seeds", 70), tbsp("red wine vinegar"), kg("broccolini", 340)],
 "pulled-beef-tacos": [kg("beef chuck", 1000), tbsp("chipotle in adobo", 2), each("onion"), each("garlic clove", 4),
     tsp("ground spice / dried herb", 2), ml("stock (carton)", 500), each("taco shell", 8), each("pico de gallo (1 cup, homemade)")],
 "spiced-beef-meatball-bowl": [kg("beef mince (regular)", 1000), kg("panko", 120), ml("stock (carton)", 150 + 400 + 900), each("egg", 2),
     each("onion", 2), each("garlic clove", 10), each("herb bunch"), tsp("ground spice / dried herb", 11), tbsp("olive oil", 3),
     kg("carrots", 800), kg("butter", 90), tbsp("lemon/lime juice (bottled)"), kg("rice (basmati/jasmine)", 2.5 * C)],
 "steak-bowl": [kg("sirloin/porterhouse steak", 250), kg("sweet potato", 200), kg("broccolini", 100), each("garlic clove", 2),
     each("herb handful (1/2 bunch)"), tbsp("olive oil"), tbsp("red wine vinegar")],
 "sticky-beef-mince": [kg("beef mince (regular)", 300), each("garlic clove", 3), each("onion"), tbsp("soy sauce", 2), tbsp("honey"),
     tsp("miso"), ml("stock (carton)", 250), kg("rice (basmati/jasmine)", 200)],
 "chorizo-tacos": [kg("chorizo sausage", 500), each("corn tortilla", 8), kg("grated cheese", 150), each("red onion"),
     each("herb handful (1/2 bunch)"), each("lime", 2), tbsp("olive oil")],
 "crispy-skin-salmon-mash-carrots-spinach": [kg("salmon fillet, skin on", 400), tbsp("olive oil"), each("lemon", 0.25),
     kg("sweet potato", 600), kg("butter", 75), each("Dutch carrot", 4), kg("baby spinach", 150), each("garlic clove")],
 "butternut-squash-chicken-curry": [tsp("ground spice / dried herb", 4.75), kg("chicken thigh fillet", 1000), each("onion"),
     each("garlic clove", 3), tbsp("ginger, fresh grated"), kg("butternut pumpkin", 500), kg("carrots", 360), each("can tomatoes 400g"),
     ml("coconut milk/cream", 400), ml("stock (carton)", 250), tbsp("neutral oil", 2), kg("rice (basmati/jasmine)", 2 * C)],
 "carbonara": [kg("dried pasta", 200), kg("pancetta/guanciale", 100), each("egg", 4), kg("pecorino", 50)],
 "bbq-fish-prawns": [kg("whole fish (barramundi/snapper)", 900), each("garlic clove", 7), tbsp("ginger, fresh grated", 2),
     each("spring onion stalk", 2), each("lime", 2), tbsp("soy sauce", 2), tbsp("sesame oil"), each("herb bunch", 1.5),
     kg("king prawns, raw shell-on", 500), kg("butter", 50), each("fresh chilli"), kg("orzo", 200), each("mango"), each("avocado"),
     each("Lebanese cucumber"), each("tomato"), each("red onion", 0.5), kg("feta", 100), tbsp("olive oil", 2)],
 "steak-tacos": [kg("rump steak", 600), tsp("ground spice / dried herb", 2.5), tbsp("olive oil"), each("lime"), each("small tortilla", 8),
     each("avocado", 2), each("red onion", 0.5), each("onion", 0.5), each("herb handful (1/2 bunch)")],
 "beef-mince-burrito-bowl": [kg("beef mince (regular)", 500), each("onion"), each("capsicum"), each("garlic clove", 3),
     tsp("ground spice / dried herb", 2), each("can black beans 400g"), each("can corn (1 cup)"), kg("rice (basmati/jasmine)", 2 * 62),
     each("lettuce (2 cups)"), each("Lebanese cucumber"), each("tomato"), tbsp("chipotle in adobo", 2.3), tbsp("mayonnaise/aioli"),
     kg("Greek yoghurt", 40)],
 "bolognese": [kg("beef mince (regular)", 500), each("onion"), kg("carrots", 120), each("garlic clove", 3), tbsp("tomato paste", 2),
     each("can tomatoes 400g"), ml("cheap wine", 150), tbsp("olive oil", 2), each("egg"), kg("dried pasta", 400), kg("parmesan", 30)],
 "coconut-braised-beef-red-curry": [kg("beef chuck", 1000), tbsp("neutral oil", 2.5), tbsp("curry paste", 3.5), ml("coconut milk/cream", 800),
     ml("stock (carton)", 125), each("garlic clove", 2.5), each("lemongrass stalk"), tbsp("fish sauce", 2), tbsp("palm sugar", 1.5),
     each("lime"), kg("green beans", 100), rice_side(6), each("herb handful (1/2 bunch)")],
 "lasagne": [kg("beef mince (regular)", 1000), each("onion"), kg("carrots", 120), each("garlic clove", 3),
     each("can tomatoes 400g", 2), ml("cheap wine", 150), tbsp("olive oil", 2),
     kg("lasagne sheets", 250), kg("butter", 75), kg("plain/SR flour", 75), ml("milk", 600), kg("grated cheese", 150),
     kg("basil", 10)],
 "steak-mash": [kg("sirloin/porterhouse steak", 500), kg("potatoes", 500), ml("milk", 100), kg("butter", 40), kg("green beans", 250),
     each("gravy (packet)"), tbsp("neutral oil")],
 "one-pot-creamy-paprika-beef-pasta": [kg("dried pasta", 500), tbsp("olive oil"), each("onion"), each("garlic clove", 4),
     kg("beef mince (lean/premium)", 500), tbsp("ground spice / dried herb", 2.8), tbsp("tomato paste", 2), each("can tomatoes 400g", 2),
     ml("stock (carton)", 650), ml("thickened cream", 125), kg("baby spinach", 60), kg("parmesan", 20)],
 "braised-lamb-leg": [kg("lamb leg (bone-in)", 2200), tbsp("olive oil", 2), each("onion"), kg("carrots", 180), each("garlic bulb"),
     each("herb bunch", 0.33), tbsp("balsamic vinegar", 3), ml("stock (carton)", 1000), kg("cornflour", 10), kg("potatoes", 1500),
     kg("butter", 80), ml("milk", 150), each("herb handful (1/2 bunch)")],
 "taiwanese-beef-noodle-soup": [kg("beef shank/short rib", 1000), tbsp("neutral oil", 2), each("garlic clove", 3), tbsp("ginger, fresh grated", 1.5),
     each("spring onion stalk", 5), each("tomato", 2), tbsp("doubanjiang", 2), tbsp("tomato paste", 2), ml("Shaoxing wine", 125),
     tbsp("soy sauce", 5.3), tbsp("dark soy sauce", 2), tbsp("sugar", 2), each("whole spices (star anise, cinnamon, Sichuan pepper, bay)"),
     ml("stock (carton)", 1500), kg("fresh wheat noodles", 400), each("baby bok choy", 4), each("herb handful (1/2 bunch)")],
 "halal-chicken-over-rice": [kg("chicken thigh fillet", 1000), tbsp("olive oil", 3), tsp("ground spice / dried herb", 9), each("onion", 0.5),
     each("garlic clove", 4), kg("rice (basmati/jasmine)", 500), ml("stock (carton)", 1000), kg("Greek yoghurt", 250), each("lemon"),
     tsp("garlic salt"), tbsp("mayonnaise/aioli"), tbsp("sriracha", 2)],
 "thai-basil-beef": [kg("beef mince (regular)", 600), tbsp("neutral oil", 2), each("fresh chilli", 2), each("garlic clove", 4),
     each("spring onion stalk", 3), tbsp("soy sauce"), tbsp("fish sauce"), tbsp("oyster sauce"), tsp("sugar"), tbsp("dark soy sauce"),
     kg("green beans", 80), kg("basil", 25), rice_side(4), each("egg", 2)],
 "chicken-pesto-pasta": [kg("chicken thigh fillet", 650), kg("dried pasta", 400), kg("cherry tomatoes", 250), kg("basil", 70),
     kg("pine nuts", 40), kg("parmesan", 40), each("garlic clove", 2), tbsp("olive oil", 9)],
 "salmon-couscous-bowl": [kg("salmon fillet, skin on", 600), tbsp("olive oil", 5), kg("pearl couscous", 300), kg("cherry tomatoes", 250),
     each("Lebanese cucumber"), kg("baby spinach", 60), each("herb handful (1/2 bunch)"), tbsp("lemon/lime juice (bottled)", 1), each("lemon"),
     kg("feta", 100)],
 "beef-burger": [kg("beef mince (lean/premium)", 600), tbsp("olive oil"), each("cheddar slice", 4), each("brioche bun", 4),
     tbsp("mayonnaise/aioli", 4), tbsp("relish", 4), each("tomato"), each("red onion", 0.5), kg("rocket", 30)],
 "grilled-chicken-burger": [kg("chicken thigh fillet", 600), tbsp("olive oil", 2), each("garlic clove", 3), tsp("ground spice / dried herb", 2),
     each("lemon", 0.5), each("brioche bun", 4), tbsp("mayonnaise/aioli", 4), kg("rocket", 40), each("tomato", 2), each("red onion", 0.5),
     tbsp("relish", 4), each("cheddar slice", 4)],
 "chilli-con-carne": [tbsp("olive oil", 3), kg("beef mince (regular)", 1000), each("onion", 2), each("capsicum"), each("jalapeno"),
     each("garlic clove", 5), tbsp("tomato paste", 3), tbsp("ground spice / dried herb", 4.5), tbsp("chipotle in adobo", 2),
     each("can tomatoes 400g", 2), ml("stock (carton)", 250), tbsp("cocoa"), each("can black beans 400g"), each("lime", 1.3),
     each("herb handful (1/2 bunch)"), kg("sour cream", 120), kg("rice (basmati/jasmine)", 3 * C)],
 "beef-keema-matar": [tbsp("ghee", 2), each("whole spices (star anise, cinnamon, Sichuan pepper, bay)"), each("onion", 2),
     each("garlic clove", 4), tbsp("ginger, fresh grated"), each("fresh chilli", 2), tsp("ground spice / dried herb", 9),
     kg("beef mince (lean/premium)", 1000), each("can tomatoes 400g"), kg("Greek yoghurt", 120), kg("frozen peas", 300),
     tbsp("lemon/lime juice (bottled)"), each("herb handful (1/2 bunch)"), kg("rice (basmati/jasmine)", 2 * C)],
 "kerala-chicken-curry": [kg("chicken thigh fillet", 800), tbsp("ghee", 2), tsp("ground spice / dried herb", 7.5),
     each("whole spices (star anise, cinnamon, Sichuan pepper, bay)", 0.5), each("curry leaves (12 leaves)"), each("onion", 2),
     each("garlic clove", 4), tbsp("ginger, fresh grated"), each("fresh chilli", 2), each("can tomatoes 400g"),
     ml("coconut milk/cream", 150), kg("baby spinach", 50), each("herb handful (1/2 bunch)", 0.5), rice_side(4)],
 "thai-red-chicken-curry": [kg("chicken thigh fillet", 600), tbsp("neutral oil"), tbsp("curry paste", 2), ml("coconut milk/cream", 400),
     each("garlic clove", 4), each("capsicum"), each("broccoli head"), tbsp("fish sauce"), kg("basil", 10), each("herb handful (1/2 bunch)", 0.5),
     each("fresh chilli"), rice_side(3)],
 "creamy-tomato-ravioli": [kg("fresh ravioli", 400), tbsp("olive oil"), each("onion"), each("garlic clove", 3), tbsp("tomato paste", 3),
     ml("cheap wine", 60), ml("thickened cream", 125), tbsp("lemon/lime juice (bottled)"), kg("parmesan", 20), each("herb handful (1/2 bunch)", 0.3)],
}

recipes = {r["url"][8:-5]: r for r in json.load(open(os.path.join(ROOT, "recipes", "recipes.json"), encoding="utf-8"))}
assert set(R) == set(recipes), set(recipes) ^ set(R)

def nearest5(v): return round(round(v * 20) / 20, 2)

rows, summary = [], []
for slug, items in R.items():
    r = recipes[slug]
    tot = {cur: sum(cost(l, cur) for l in items) for cur in TABLES}
    for l in items:
        rows.append([r["title"], l[0], l[1], f"{cost(l, 'AUD'):.2f}", f"{cost(l, 'GBP'):.2f}"])
    rows.append([r["title"], "TOTAL (serves %d)" % r["servings"], "", f"{tot['AUD']:.2f}", f"{tot['GBP']:.2f}"])
    summary.append(dict(slug=slug, title=r["title"], serves=r["servings"],
                        aud=nearest5(tot["AUD"] / r["servings"]), gbp=nearest5(tot["GBP"] / r["servings"]),
                        batch_aud=tot["AUD"], batch_gbp=tot["GBP"], site_aud=r.get("costPerServe"), site_gbp=r.get("costPerServeGBP")))

with open(os.path.join(OUT, "recipe_costs.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["Recipe", "Ingredient (priced as)", "Amount", "Cost AUD", "Cost GBP"]); w.writerows(rows)
with open(os.path.join(OUT, "recipe_cost_summary.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["slug", "recipe", "serves", "batch AUD", "AUD a serve", "batch GBP", "GBP a serve"])
    for x in sorted(summary, key=lambda x: x["aud"]):
        w.writerow([x["slug"], x["title"], x["serves"], f"{x['batch_aud']:.2f}", f"{x['aud']:.2f}", f"{x['batch_gbp']:.2f}", f"{x['gbp']:.2f}"])
for x in sorted(summary, key=lambda x: x["aud"]):
    print(f"{x['title'][:42]:<42} serves {x['serves']}  ${x['aud']:>5.2f} AUD  £{x['gbp']:>5.2f}")
print("under $5 AUD:", sum(x["aud"] < 5 for x in summary), "| under £3:", sum(x["gbp"] < 3 for x in summary))

if "--apply" in sys.argv:
    path = os.path.join(ROOT, "recipes", "recipes.json")
    text = open(path, encoding="utf-8").read()
    by = {x["slug"]: x for x in summary}
    for slug, x in by.items():
        pat = re.compile(r'("url":\s*"recipes/%s\.html",.*?"costPerServe":\s*)[0-9.]+(,\s*"costPerServeGBP":\s*[0-9.]+)?' % re.escape(slug), re.S)
        text, k = pat.subn(lambda m: m.group(1) + f'{x["aud"]:g}, "costPerServeGBP": {x["gbp"]:g}', text, 1)
        assert k == 1, slug
    json.loads(text)
    open(path, "w", encoding="utf-8").write(text)
    print("recipes.json updated")
