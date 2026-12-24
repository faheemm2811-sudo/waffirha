import base64
import csv
from datetime import datetime, timedelta, timezone
import json
import os
import random
import statistics
import time
from re import DOTALL, IGNORECASE, findall as rx_findall, search as rx_search, sub as rx_sub
from urllib.error import HTTPError
from urllib.request import Request, urlopen

CSV_PATH = os.path.join(os.path.dirname(__file__), '..', 'prices.csv')
VERIFIED_PATH = os.path.join(os.path.dirname(__file__), '..', 'verified.json')

# Honesty guards (aligned with scripts/check_prices.py & scripts/clean_outliers.py)
OUTLIER_LOW_RATIO = 0.55
OUTLIER_HIGH_RATIO = 2.10
MIN_OUTLIER_PEERS = 3
FRESH_DAYS = 7

# Disable loose HTML regex (which grabbed stray weights/neighbor prices within 220 chars).
# Alosra is still fully crawled via ALOSRA_CATEGORY_URLS + strict currency-anchored auto_match_text.
ENABLE_LOOSE_HTML_REGEX = False

META_COLS = {"id", "name_ar", "name_en", "category"}

HTML_SOURCES = [
    ("p1", "أسواق الأسرة", "https://www.alosraonline.com/", r"Tilda.{0,220}?(\d+\.\d{2,3})"),
    ("p27", "أسواق الأسرة", "https://www.alosraonline.com/", r"Sandwich\s*Bread.{0,220}?(\d+\.\d{2,3})"),
    ("p101", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Local\s*Tomato.{0,220}?(\d+\.\d{2,3})"),
    ("p102", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Red\s*Indian\s*Onion.{0,220}?(\d+\.\d{2,3})"),
    ("p103", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Potato.{0,220}?(\d+\.\d{2,3})"),
    ("p104", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Small\s*Cucumber.{0,220}?(\d+\.\d{2,3})"),
    ("p105", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Carrots.{0,220}?(\d+\.\d{2,3})"),
    ("p106", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Green\s*Capsicum.{0,220}?(\d+\.\d{2,3})"),
    ("p108", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Eggplant.{0,220}?(\d+\.\d{2,3})"),
    ("p111", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Cabbage\s*White.{0,220}?(\d+\.\d{2,3})"),
    ("p112", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Cauliflower.{0,220}?(\d+\.\d{2,3})"),
    ("p114", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Garlic.{0,220}?(\d+\.\d{2,3})"),
    ("p115", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Ginger.{0,220}?(\d+\.\d{2,3})"),
    ("p116", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Coriander.{0,220}?(\d+\.\d{2,3})"),
    ("p107", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Lemon.{0,220}?(\d+\.\d{2,3})"),
    ("p117", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Banana.{0,220}?(\d+\.\d{2,3})"),
    ("p124", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Watermelon.{0,220}?(\d+\.\d{2,3})"),
    ("p125", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Melon.{0,220}?(\d+\.\d{2,3})"),
    ("p127", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Strawberry.{0,220}?(\d+\.\d{2,3})"),
    ("p4", "أسواق الأسرة", "https://www.alosraonline.com/food-cupboard.html", r"Afia.{0,220}?(\d+\.\d{2,3})"),
    ("p5", "أسواق الأسرة", "https://www.alosraonline.com/food-cupboard.html", r"Noor.{0,220}?(\d+\.\d{2,3})"),
    ("p13", "أسواق الأسرة", "https://www.alosraonline.com/food-cupboard.html", r"Barilla.{0,220}?(\d+\.\d{2,3})"),
    ("p21", "أسواق الأسرة", "https://www.alosraonline.com/food-cupboard.html", r"Quaker.{0,220}?(\d+\.\d{2,3})"),
    ("p22", "أسواق الأسرة", "https://www.alosraonline.com/food-cupboard.html", r"Kellogg.{0,220}?(\d+\.\d{2,3})"),
    ("p23", "أسواق الأسرة", "https://www.alosraonline.com/food-cupboard.html", r"Goody.{0,120}?Tuna.{0,180}?(\d+\.\d{2,3})"),
    ("p30", "أسواق الأسرة", "https://www.alosraonline.com/food-cupboard.html", r"Hellmann.{0,220}?(\d+\.\d{2,3})"),
    ("p31", "أسواق الأسرة", "https://www.alosraonline.com/food-cupboard.html", r"Heinz.{0,220}?(\d+\.\d{2,3})"),
    ("p35", "أسواق الأسرة", "https://www.alosraonline.com/food-cupboard.html", r"Maggi.{0,220}?(\d+\.\d{2,3})"),
    ("p40", "أسواق الأسرة", "https://www.alosraonline.com/fresh-chilled/dairy-eggs.html", r"Almarai.{0,120}?Yogurt.{0,180}?(\d+\.\d{2,3})"),
    ("p43", "أسواق الأسرة", "https://www.alosraonline.com/fresh-chilled/dairy-eggs.html", r"Puck.{0,120}?Cream.{0,180}?(\d+\.\d{2,3})"),
    ("p46", "أسواق الأسرة", "https://www.alosraonline.com/fresh-chilled/dairy-eggs.html", r"La\s*Vache.{0,220}?(\d+\.\d{2,3})"),
    ("p49", "أسواق الأسرة", "https://www.alosraonline.com/fresh-chilled/dairy-eggs.html", r"Lurpak.{0,220}?(\d+\.\d{2,3})"),
    ("p74", "أسواق الأسرة", "https://www.alosraonline.com/beverages.html", r"Lipton.{0,220}?(\d+\.\d{2,3})"),
    ("p76", "أسواق الأسرة", "https://www.alosraonline.com/beverages.html", r"Nescafe.{0,220}?(\d+\.\d{2,3})"),
    ("p82", "أسواق الأسرة", "https://www.alosraonline.com/beverages.html", r"Pepsi.{0,220}?(\d+\.\d{2,3})"),
    ("p85", "أسواق الأسرة", "https://www.alosraonline.com/beverages.html", r"Perrier.{0,220}?(\d+\.\d{2,3})"),
    ("p86", "أسواق الأسرة", "https://www.alosraonline.com/household.html", r"Tide.{0,220}?(\d+\.\d{2,3})"),
    ("p87", "أسواق الأسرة", "https://www.alosraonline.com/household.html", r"Ariel.{0,220}?(\d+\.\d{2,3})"),
    ("p88", "أسواق الأسرة", "https://www.alosraonline.com/household.html", r"Downy.{0,220}?(\d+\.\d{2,3})"),
    ("p89", "أسواق الأسرة", "https://www.alosraonline.com/household.html", r"Fairy.{0,220}?(\d+\.\d{2,3})"),
    ("p90", "أسواق الأسرة", "https://www.alosraonline.com/household.html", r"Clorox.{0,220}?(\d+\.\d{2,3})"),
    ("p91", "أسواق الأسرة", "https://www.alosraonline.com/household.html", r"Dettol.{0,220}?(\d+\.\d{2,3})"),
    ("p56", "أسواق الأسرة", "https://www.alosraonline.com/frozen-food.html", r"Sadia.{0,220}?(\d+\.\d{2,3})"),
    ("p62", "أسواق الأسرة", "https://www.alosraonline.com/frozen-food.html", r"Americana.{0,120}?Nuggets.{0,180}?(\d+\.\d{2,3})"),
    ("p63", "أسواق الأسرة", "https://www.alosraonline.com/frozen-food.html", r"Chicken\s*Burger.{0,220}?(\d+\.\d{2,3})"),
    ("p64", "أسواق الأسرة", "https://www.alosraonline.com/frozen-food.html", r"Beef\s*Burger.{0,220}?(\d+\.\d{2,3})"),
    ("p67", "أسواق الأسرة", "https://www.alosraonline.com/meat-seafood.html", r"Lamb.{0,220}?(\d+\.\d{2,3})"),
]

ALOSRA_CATEGORY_URLS = [
    "https://www.alosraonline.com/food-cupboard.html",
    "https://www.alosraonline.com/food-cupboard.html?p=2",
    "https://www.alosraonline.com/food-cupboard.html?p=3",
    "https://www.alosraonline.com/food-cupboard.html?p=4",
    "https://www.alosraonline.com/fresh-chilled/dairy-eggs.html",
    "https://www.alosraonline.com/fresh-chilled/dairy-eggs.html?p=2",
    "https://www.alosraonline.com/fresh-chilled/dairy-eggs.html?p=3",
    "https://www.alosraonline.com/beverages.html",
    "https://www.alosraonline.com/beverages.html?p=2",
    "https://www.alosraonline.com/beverages.html?p=3",
    "https://www.alosraonline.com/household.html",
    "https://www.alosraonline.com/household.html?p=2",
    "https://www.alosraonline.com/household.html?p=3",
    "https://www.alosraonline.com/frozen-food.html",
    "https://www.alosraonline.com/frozen-food.html?p=2",
    "https://www.alosraonline.com/frozen-food.html?p=3",
    "https://www.alosraonline.com/vegetables.html",
    "https://www.alosraonline.com/fruits.html",
    "https://www.alosraonline.com/meat-seafood.html",
    "https://www.alosraonline.com/meat-seafood.html?p=2",
    "https://www.alosraonline.com/fresh-chilled.html",
    "https://www.alosraonline.com/bakery.html",
    "https://www.alosraonline.com/baby-care.html",
]

LULU_CATEGORY_URLS = [
    "https://gcc.luluhypermarket.com/en-bh/grocery/",
    "https://gcc.luluhypermarket.com/en-bh/fresh-food/",
    "https://gcc.luluhypermarket.com/en-bh/fresh-food-fresh-meat-poultry-fresh-chicken/",
    "https://gcc.luluhypermarket.com/en-bh/fresh-food-fresh-meat-poultry/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-rice-pasta-noodles/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-cooking-ingredients/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-cooking-ingredients-condiments/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-beverage/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-breakfast-spreads/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-canned-foods/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-frozen-food-ready-meals-snacks/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-household-laundry-essentials/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-household-cleaning-essentials/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-baby-products-baby-care/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-health-beauty-hair-care/",
]

BAHRAIN_PRIDE_URLS = [
    "https://bahrainpride.com/c/8",
    "https://bahrainpride.com/d/6",
]
BAHRAIN_PRIDE_PAGES = 12

RAMEZ_SHOP_URLS = [
    "https://ramezshopping.com/bh",
]

HYPERMAX_MAX_PAGES = 15
HYPERMAX_URLS = [
    "https://www.hypermax.com.bh/mafbhr/en/c/hypermaxfoodcupboard",
    "https://www.hypermax.com.bh/mafbhr/en/c/hypermaxdairy",
    "https://www.hypermax.com.bh/mafbhr/en/c/hypermaxlowestpricedeals",
    "https://www.hypermax.com.bh/mafbhr/en/c/04012",
    "https://www.hypermax.com.bh/mafbhr/en/c/FBHR1520000",
    "https://www.hypermax.com.bh/mafbhr/en/c/FBHR1550000",
    "https://www.hypermax.com.bh/mafbhr/en/c/FBHR1560000",
    "https://www.hypermax.com.bh/mafbhr/en/c/FBHR1570000",
    "https://www.hypermax.com.bh/mafbhr/en/c/FBHR1610000",
    "https://www.hypermax.com.bh/mafbhr/en/c/NFBHR8090000",
]

EXTRA_WEB_STORES = [
    ("أنصار جاليري", "https://www.ansargallery.bh/en"),
    ("أسواق المنتزه", "https://shop.muntazah.com/"),
    ("سوبرماركت الساتر", "https://alsater.com/"),
    ("سوبرماركت العادل", "https://bh.adilstore.com/"),
]

PW_SOURCES = [
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/TILDA/", [("p1", r"Tilda.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/AFIA/", [("p4", r"Afia.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/NOOR/", [("p5", r"Noor.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/categories/dairy/butter/", [("p1811", r"Lurpak.{0,180}?(\d+\.\d{2,3})"), ("p49", r"Lurpak.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/categories/dairy/cheese/", [("p726", r"Almarai.{0,180}?(\d+\.\d{2,3})"), ("p43", r"Puck.{0,180}?(\d+\.\d{2,3})"), ("p235", r"Kiri.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/BARILLA/", [("p13", r"Barilla.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/QUAKER/", [("p21", r"Quaker.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/KELLOGGS/", [("p22", r"Corn\s*Flakes.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/GOODY/", [("p23", r"Tuna.{0,180}?(\d+\.\d{2,3})"), ("p26", r"Peanut\s*Butter.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/HELLMANNS/", [("p30", r"Hellmann.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/HEINZ/", [("p31", r"Heinz.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/MAGGI/", [("p35", r"Maggi.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/ALMARAI/", [("p40", r"Yogurt.{0,180}?(\d+\.\d{2,3})"), ("p45", r"Mozzarella.{0,180}?(\d+\.\d{2,3})"), ("p51", r"Cooking\s*Cream.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/PINAR/", [("p42", r"Labneh.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/PUCK/", [("p43", r"Cream\s*Cheese.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/KRAFT/", [("p44", r"Cheddar.{0,180}?(\d+\.\d{2,3})"), ("p47", r"Cream\s*Cheese.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/LURPAK/", [("p49", r"Lurpak.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/BAHRAIN/", [("p104", r"Cucumber.{0,180}?(\d+\.\d{2,3})"), ("p108", r"Egg\s*Plant.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/SADIA/", [("p56", r"Sadia.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/LIPTON/", [("p74", r"Lipton.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/NESCAFE/", [("p76", r"Nescafe.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/PEPSI/", [("p82", r"Pepsi.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/PERRIER/", [("p85", r"Perrier.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/TIDE/", [("p86", r"Tide.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/ARIEL/", [("p87", r"Ariel.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/DOWNY/", [("p88", r"Downy.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/FAIRY/", [("p89", r"Fairy.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/CLOROX/", [("p90", r"Clorox.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/DETTOL/", [("p91", r"Dettol.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/KLEENEX/", [("p93", r"Kleenex.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/SUNWHITE/", [("p3", r"Sunwhite.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/AMERICANA%20QUALITY/", [("p62", r"Nuggets.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/PAMPERS/", [("p191", r"Pampers.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/COLGATE/", [("p195", r"Colgate\s*Total.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/DOVE/", [("p196", r"Dove.{0,180}?(\d+\.\d{2,3})")]),
]

JAZIRA_EXTRA_URLS = [
    "https://www.aljazirasupermarkets.com/brand/ALMARAI/",
    "https://www.aljazirasupermarkets.com/brand/NADEC/",
    "https://www.aljazirasupermarkets.com/brand/AWAL/",
    "https://www.aljazirasupermarkets.com/brand/KDD/",
    "https://www.aljazirasupermarkets.com/brand/AL%20ALALI/",
    "https://www.aljazirasupermarkets.com/brand/HEINZ/",
    "https://www.aljazirasupermarkets.com/brand/MAGGI/",
    "https://www.aljazirasupermarkets.com/brand/SADIA/",
    "https://www.aljazirasupermarkets.com/brand/AMERICANA%20QUALITY/",
    "https://www.aljazirasupermarkets.com/brand/PUCK/",
    "https://www.aljazirasupermarkets.com/brand/LURPAK/",
    "https://www.aljazirasupermarkets.com/brand/AFIA/",
    "https://www.aljazirasupermarkets.com/brand/NOOR/",
    "https://www.aljazirasupermarkets.com/brand/LIPTON/",
    "https://www.aljazirasupermarkets.com/brand/NESCAFE/",
    "https://www.aljazirasupermarkets.com/brand/PEPSI/",
    "https://www.aljazirasupermarkets.com/brand/TIDE/",
    "https://www.aljazirasupermarkets.com/brand/ARIEL/",
    "https://www.aljazirasupermarkets.com/brand/DETTOL/",
    "https://www.aljazirasupermarkets.com/brand/PAMPERS/",
    "https://www.aljazirasupermarkets.com/brand/GALAXY/",
    "https://www.aljazirasupermarkets.com/brand/KIT%20KAT/",
    "https://www.aljazirasupermarkets.com/brand/LAYS/",
    "https://www.aljazirasupermarkets.com/brand/PRINGLES/",
    "https://www.aljazirasupermarkets.com/brand/SANITA/",
    "https://www.aljazirasupermarkets.com/brand/FINE/",
    "https://www.aljazirasupermarkets.com/brand/NADA/",
    "https://www.aljazirasupermarkets.com/brand/OREO/",
    "https://www.aljazirasupermarkets.com/brand/NESTLE/",
    "https://www.aljazirasupermarkets.com/brand/AL%20SUNBULAH/",
    "https://www.aljazirasupermarkets.com/brand/HUGGIES/",
    "https://www.aljazirasupermarkets.com/brand/JOHNSONS/",
    "https://www.aljazirasupermarkets.com/brand/VIMTO/",
    "https://www.aljazirasupermarkets.com/brand/TANG/",
    "https://www.aljazirasupermarkets.com/brand/INDOMIE/",
    "https://www.aljazirasupermarkets.com/brand/KNORR/",
    "https://www.aljazirasupermarkets.com/brand/COCA%20COLA/",
    "https://www.aljazirasupermarkets.com/brand/DANONE/",
    "https://www.aljazirasupermarkets.com/brand/TANMIAH/",
    "https://www.aljazirasupermarkets.com/brand/ALYOUM/",
    "https://www.aljazirasupermarkets.com/brand/AL%20MAZRAA/",
    "https://www.aljazirasupermarkets.com/brand/DELMON/",
]

FLYER_SOURCES = [
    ("أنصار جاليري", "https://d4donline.com/en/bahrain/bahrain/offers/ansar-gallery-27"),
    ("أنصار جاليري", "https://clicflyer.com/shoppers/en/bahrain/bahrain/retailers/ansar-gallery-1087"),
    ("طلال ماركت", "https://d4donline.com/en/bahrain/bahrain/offers/url-fragment-2791"),
    ("طلال ماركت", "https://clicflyer.com/shoppers/en/bahrain/bahrain/retailers/talal-markets-2443"),
    ("داي تو داي", "https://d4donline.com/en/bahrain/bahrain/offers/day-to-day-discount-center-3901"),
    ("داي تو داي", "https://clicflyer.com/shoppers/ar/bahrain/bahrain/retailers/day-to-day-3072"),
    ("أسواق العوافي", "https://d4donline.com/en/bahrain/bahrain/offers/al-awafi-markets-2915"),
    ("سوبرماركت جواد", "https://d4donline.com/en/bahrain/bahrain/offers/jawad-super-markets-12"),
    ("أسواق المنتزه", "https://d4donline.com/en/bahrain/bahrain/offers/al-muntazah-market-640/products"),
    ("أنصار جاليري", "https://d4donline.com/en/bahrain/bahrain/offers/ansar-gallery-27/products"),
    ("داي تو داي", "https://d4donline.com/en/bahrain/bahrain/offers/day-to-day-department-store-620"),
    ("أسواق المنتزه", "https://bahrain.offersinme.com/ar/hypermarkets/al-muntazah-markets-offers"),
    ("أسواق العوافي", "https://bahrain.offersinme.com/ar/hypermarkets/al-awafi-markets-offers"),
    ("ميغامارت", "https://bh.ilofo.com/en/megamartbahrain/catalogs/78420"),
    ("ميغامارت", "https://flyers.ae/bh/flyers/megamart-and-macro-mart-mega-deals-2026-09-25/"),
    ("سوبرماركت الحلي", "https://bahrain.offersinme.com/hypermarkets/alhelli-supermarket-offers"),
    ("نستو هايبرماركت", "https://nestooffers.com/get-offers/Nesto-Hypermarket-Al-Hoora"),
    ("أسواق المنتزه", "https://bh.ilofo.com/en/al-muntazah/catalogs"),
    ("سوبرماركت ميدوي", "https://clicflyer.com/shoppers/en/bahrain/bahrain/retailers/midway-supermarket-1097"),
    ("سوبرماركت ميدوي", "https://d4donline.com/en/bahrain/bahrain/offers/midway-supermarket-956"),
    ("رامز هايبرماركت", "https://d4donline.com/en/bahrain/bahrain/offers/ramez-82"),
    ("رامز هايبرماركت", "https://clicflyer.com/shoppers/en/bahrain/bahrain/retailers/ramez-1081"),
    ("نستو هايبرماركت", "https://d4donline.com/en/bahrain/bahrain/offers/nesto-441"),
    ("نستو هايبرماركت", "https://clicflyer.com/shoppers/en/bahrain/bahrain/retailers/nesto-1080"),
    ("سوبرماركت الحلي", "https://d4donline.com/en/bahrain/bahrain/offers/al-helli-8"),
    ("سوبرماركت الحلي", "https://clicflyer.com/shoppers/en/bahrain/bahrain/retailers/alhelli-supermarket-1082"),
    ("هايبر ماكس", "https://d4donline.com/en/bahrain/bahrain/offers/hypermax-3862"),
    ("هايبر ماكس", "https://clicflyer.com/shoppers/en/bahrain/bahrain/retailers/hypermax-3231"),
    ("لولو هايبرماركت", "https://d4donline.com/en/bahrain/bahrain/offers/lulu-hypermarket-4"),
    ("ميغامارت", "https://clicflyer.com/shoppers/en/bahrain/bahrain/retailers/megamart-macromart-1088"),
    ("بحرين برايد", "https://clicflyer.com/shoppers/en/bahrain/bahrain/retailers/bahrain-pride-trading-centre-1203"),
    ("بحرين برايد", "https://d4donline.com/en/bahrain/bahrain/offers/bahrain-pride-2384"),
]

CLIC_MAX_FLYERS = 2
FLYER_MAX_IMGS = 6
MAX_429_STREAK = 8
MAX_ERR_STREAK = 4
GEMINI_PACE_SEC = 4.5
GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]


def detect_image_mime(img_bytes):
    if not img_bytes or len(img_bytes) < 12:
        return None
    if img_bytes[:3] == b'\xff\xd8\xff':
        return "image/jpeg"
    if img_bytes[:8] == b'\x89PNG\r\n\x1a\n':
        return "image/png"
    if img_bytes[:4] == b'RIFF' and img_bytes[8:12] == b'WEBP':
        return "image/webp"
    if img_bytes[:4] == b'GIF8':
        return "image/gif"
    return None


def bump_store(store_stats, store, key, amount=1):
    st = store_stats.setdefault(store, {
        'raw_cands': 0, 'updated': 0, 'same': 0, 'skip_outlier': 0,
        'skip_sanity': 0, 'skip_variant': 0, 'skip_size': 0,
    })
    st[key] = st.get(key, 0) + amount


def clean_html_text(html):
    txt = rx_sub(r'<script[^>]*>.*?</script>', ' ', html, flags=IGNORECASE | DOTALL)
    txt = rx_sub(r'<style[^>]*>.*?</style>', ' ', txt, flags=IGNORECASE | DOTALL)
    txt = rx_sub(r'<[^>]+>', ' ', txt)
    return rx_sub(r'\s+', ' ', txt)


def extract_lulu_text(raw_html):
    if not raw_html:
        return ""
    unesc = raw_html.replace('\\"', '"')
    pairs = rx_findall(
        r'"price"\s*:\s*"(\d+\.\d{2,3})"[^\}]{0,250}?"currency_type"\s*:\s*"bhd"[^\}]{0,250}?"absolute_url"\s*:\s*"/([^/"]+)/p/',
        unesc,
    )
    lines = []
    for price, slug in pairs:
        title = slug.replace('-', ' ').strip()
        if len(title) >= 5:
            lines.append(f"{title} BHD {price}")
    return "\n".join(lines)


def extract_hypermax_text(raw_html):
    if not raw_html:
        return "", 0, 0
    unesc = raw_html.replace('\\"', '"').replace('\\/', '/')
    tp_match = rx_search(r'"totalPages"\s*:\s*(\d+)', unesc)
    total_pages = int(tp_match.group(1)) if tp_match else 0
    lines = []
    seen_local = set()
    pat1 = r'"productName"\s*:\s*"([^"]{4,160})"[^\}]{0,500}?"sellingPrice"\s*:\s*"?(\d+(?:\.\d{1,3})?)"?'
    pat2 = r'"sellingPrice"\s*:\s*"?(\d+(?:\.\d{1,3})?)"?[^\}]{0,500}?"productName"\s*:\s*"([^"]{4,160})"'
    pairs = rx_findall(pat1, unesc)
    if pairs:
        for name, price_str in pairs:
            clean_name = rx_sub(r'\s+', ' ', name).strip()
            try:
                price_val = float(price_str)
            except Exception:
                continue
            if 0 < price_val <= 100:
                key = (clean_name.lower(), f"{price_val:.3f}")
                if key not in seen_local:
                    seen_local.add(key)
                    lines.append(f"{clean_name} BHD {price_val:.3f}")
    else:
        for price_str, name in rx_findall(pat2, unesc):
            clean_name = rx_sub(r'\s+', ' ', name).strip()
            try:
                price_val = float(price_str)
            except Exception:
                continue
            if 0 < price_val <= 100:
                key = (clean_name.lower(), f"{price_val:.3f}")
                if key not in seen_local:
                    seen_local.add(key)
                    lines.append(f"{clean_name} BHD {price_val:.3f}")
    return "\n".join(lines), total_pages, len(lines)


def extract_bahrain_pride_text(body_text):
    if not body_text:
        return ""
    lines = []
    for m in rx_findall(r'([A-Za-z0-9\s\-\.\(\)\/&]{6,100}?)\s+(\d+\.\d{2,3})\s*(?:BHD|BD)\b', body_text, flags=IGNORECASE):
        name = rx_sub(r'\s+', ' ', m[0]).strip()
        try:
            val = float(m[1])
        except Exception:
            continue
        if len(name) >= 5 and 0.05 <= val <= 100:
            lines.append(f"{name} BHD {val:.3f}")
    return "\n".join(lines)


MEGAMART_PAGES = 10


def extract_megamart_text(raw_html):
    if not raw_html:
        return ""
    lines = []
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(raw_html, 'html.parser')
        for b in soup.select('.productBox'):
            parts = list(b.stripped_strings)
            if not parts:
                continue
            name = parts[0].strip()
            for i, p in enumerate(parts):
                if p == 'BD' and i + 2 < len(parts) and parts[i + 1].isdigit() and parts[i + 2].startswith('.'):
                    lines.append(f"{name} BHD {parts[i + 1]}{parts[i + 2]}")
                    break
    except Exception:
        pass
    return "\n".join(lines)


def fetch_bytes(url):
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
    with urlopen(req, timeout=25) as resp:
        return getattr(resp, 'read')()


def is_multipack_name(name_en):
    if not name_en:
        return False
    return bool(rx_search(r'\b([2-9]|\d{2,})\s*[x×]\s*\d+', name_en.lower()))


def is_sane_price(old_val, new_val, multipack=False):
    if new_val < 0.050 or new_val > 40.000:
        return False
    floor_ratio = 0.45 if multipack else 0.30
    if old_val > 0 and (new_val > old_val * 3.0 or new_val < old_val * floor_ratio):
        return False
    return True


def peer_median_price(row, exclude_store, store_cols):
    vals = []
    for st in store_cols:
        if st == exclude_store:
            continue
        raw = (row.get(st) or "").strip()
        if not raw:
            continue
        try:
            v = float(raw)
        except Exception:
            continue
        if v > 0:
            vals.append(v)
    if len(vals) < MIN_OUTLIER_PEERS:
        return None
    return statistics.median(vals)


def apply_price(by_id, pid, store, new_val, source_tag, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str):
    if pid not in by_id or store not in by_id[pid]:
        return
    if (store, pid) in seen:
        return
    seen.add((store, pid))
    try:
        old_val = float(by_id[pid][store] or 0)
    except Exception:
        old_val = 0.0
    mp = is_multipack_name(by_id[pid].get('name_en', ''))
    if not is_sane_price(old_val, new_val, multipack=mp):
        stats['skip_sanity'] += 1
        bump_store(store_stats, store, 'skip_sanity')
        print(f"SKIP_SANITY {pid} {store}: old={old_val:.3f} new={new_val:.3f} mp={mp}")
        return
    med = peer_median_price(by_id[pid], store, store_cols)
    if med is not None and (new_val < med * OUTLIER_LOW_RATIO or new_val > med * OUTLIER_HIGH_RATIO):
        stats['skip_outlier'] += 1
        bump_store(store_stats, store, 'skip_outlier')
        print(f"SKIP_OUTLIER [{source_tag}] {pid} {store}: new={new_val:.3f} peer_median={med:.3f} ratio={new_val / med:.2f}")
        return
    verified_map.setdefault(store, set()).add(pid)
    verified_dates.setdefault(store, {})[pid] = today_str
    if abs(old_val - new_val) > 0.0005:
        by_id[pid][store] = f"{new_val:.3f}"
        stats['updated'] += 1
        bump_store(store_stats, store, 'updated')
        print(f"UPDATED [{source_tag}] {pid} {store}: {old_val:.3f} -> {new_val:.3f}")
    else:
        stats['same'] += 1
        bump_store(store_stats, store, 'same')


STOP_WORDS = {"with", "pack", "pcs", "bags", "size", "fresh", "pure", "original", "family", "bahrain", "local", "the", "and", "for"}
VARIANT_TOKENS = {
    "zero", "diet", "light", "low", "skimmed", "full",
    "chocolate", "strawberry", "mango", "mint", "lemon", "orange", "apple",
    "wings", "night", "baby", "kitten", "cat", "dog", "decaf",
    "chicken", "beef", "lamb", "tuna", "salmon", "shrimp",
    "spicy", "mild", "salted", "unsalted", "sugar", "free",
    "liquid", "powder", "gel", "capsules", "pods", "loose",
    "classic", "gold",
    "olive", "corn", "sunflower", "canola", "vegetable", "sesame", "coconut", "avocado",
    "basmati", "jasmine", "brown", "parboiled", "sella", "egyptian",
    "whole", "breast", "thigh", "drumstick", "fillet", "minced",
    "frozen", "smoked", "roasted", "sliced", "shredded", "grated",
    "sparkling", "still", "organic", "canned",
}
TOKEN_SYNONYMS = {
    "yoghurt": "yogurt",
    "yougurt": "yogurt",
    "cream": "cream",
    "ltr": "l",
    "ltrs": "l",
    "litre": "l",
    "litres": "l",
    "liter": "l",
    "liters": "l",
    "gm": "g",
    "gms": "g",
    "gram": "g",
    "grams": "g",
    "kilo": "kg",
    "kgs": "kg",
    "mls": "ml",
}
UNIT_GROUPS = {
    "g": ("g", "gm", "gms", "gram", "grams"),
    "kg": ("kg", "kgs", "kilo"),
    "ml": ("ml", "mls"),
    "l": ("l", "ltr", "ltrs", "litre", "litres", "liter", "liters"),
    "oz": ("oz",),
    "pcs": ("pcs", "pc", "s", "pack", "packs", "bags", "bag", "rolls", "roll", "teabags", "count", "sticks", "cubes"),
}


def normalize_synonyms(text):
    t = text.lower()
    t = rx_sub(r'\bfull\s+cream\b', 'full fat', t)
    t = rx_sub(r'\bsemi\s*[-]?\s*skimmed\b', 'low fat', t)
    t = rx_sub(r'\byoghurt\b|\byougurt\b', 'yogurt', t)
    return t


def norm_unit(u):
    u = u.lower()
    for k, grp in UNIT_GROUPS.items():
        if u in grp:
            return k
    return u


def to_base_measure(num_str, unit):
    try:
        val = float(num_str)
    except Exception:
        return (num_str, unit)
    if unit == "kg":
        return (round(val * 1000, 1), "g")
    if unit == "g":
        return (round(val, 1), "g")
    if unit == "l":
        return (round(val * 1000, 1), "ml")
    if unit == "ml":
        return (round(val, 1), "ml")
    return (round(val, 3), unit)


def _extract_size_sig_base(text):
    t = normalize_synonyms(text)
    multi = rx_search(r'\b(\d+)\s*[x×]\s*(\d+(?:\.\d+)?)\s*(kg|kgs|kilo|g|gm|gms|ml|mls|l|ltr|ltrs|litre|litres|liter|liters|oz|pcs|s)?\b', t)
    if multi:
        cnt = int(multi.group(1))
        unit = norm_unit(multi.group(3) or "")
        bval, bunit = to_base_measure(multi.group(2), unit) if unit else (multi.group(2), "")
        return ("multi", cnt, bval, bunit)
    single = rx_search(r'\b(\d+(?:\.\d+)?)\s*(kg|kgs|kilo|g|gm|gms|gram|grams|ml|mls|l|ltr|ltrs|litre|litres|liter|liters|oz|pcs|pc|bags|rolls|teabags|count|sticks|cubes|s)\b', t)
    if single:
        unit = norm_unit(single.group(2))
        bval, bunit = to_base_measure(single.group(1), unit)
        return ("single", bval, bunit)
    per_kg = rx_search(r'(?:/|\bper\s+)\s*(kg|kgs|kilo)\b', t)
    if per_kg:
        return ("single", 1000.0, "g")
    per_l = rx_search(r'(?:/|\bper\s+)\s*(l|ltr|ltrs|litre|litres|liter|liters)\b', t)
    if per_l:
        return ("single", 1000.0, "ml")
    return None


def extract_size_sig(text):
    """Enhanced size signature wrapper (v8.9.5): reversed multipacks and GM/GR variants."""
    if not text:
        return _extract_size_sig_base(text)
    import re as _re_sz
    s = str(text)
    m_rev = _re_sz.search(
        r'(?i)(?<!\d)(\d+(?:\.\d+)?)\s*'
        r'(kg|kgs|kilo|kilos|g|gm|gms|gr|grs|gram|grams|l|lt|ltr|ltrs|liter|liters|litre|litres|ml)'
        r'\s*[x×]\s*(\d{1,3})'
        r'(?:\s*(?:pc|pcs|pk|pack|packs|btl|btls|bottle|bottles|can|cans|sachet|sachets|bag|bags|box|boxes|bar|bars|roll|rolls|piece|pieces|unit|units))?\b',
        s,
    )
    if m_rev:
        val = float(m_rev.group(1))
        raw_u = m_rev.group(2).lower()
        cnt = int(m_rev.group(3))
        if 2 <= cnt <= 100 and val > 0:
            if raw_u in ("kg", "kgs", "kilo", "kilos"):
                return ("multi", cnt, round(val * 1000.0, 3), "g")
            if raw_u in ("g", "gm", "gms", "gr", "grs", "gram", "grams"):
                return ("multi", cnt, round(val, 3), "g")
            if raw_u in ("l", "lt", "ltr", "ltrs", "liter", "liters", "litre", "litres"):
                return ("multi", cnt, round(val * 1000.0, 3), "ml")
            if raw_u == "ml":
                return ("multi", cnt, round(val, 3), "ml")
    s_norm = _re_sz.sub(r'(?i)(\d+(?:\.\d+)?)\s*(?:gms|grs|gm|gr|grams|gram)\b', r'\1g', s)
    s_norm = _re_sz.sub(r'(?i)(\d+(?:\.\d+)?)\s*(?:ltrs|ltr|litres|litre|liters|liter|lt)\b', r'\1l', s_norm)
    s_norm = _re_sz.sub(r'(?i)(\d+(?:\.\d+)?)\s*(?:kgs|kilo|kilos)\b', r'\1kg', s_norm)
    return _extract_size_sig_base(s_norm)


def _is_teabag_count_equiv(single_sig, multi_sig, text_a, text_b):
    if not single_sig or not multi_sig:
        return False
    if single_sig[0] != "single" or multi_sig[0] != "multi":
        return False
    _, s_val, s_unit = single_sig
    _, m_cnt, m_bval, m_bunit = multi_sig
    if s_unit != "pcs" or m_bunit != "g":
        return False
    try:
        if abs(float(s_val) - float(m_cnt)) > 0.01:
            return False
        per_bag = float(m_bval)
    except Exception:
        return False
    if not (0.5 <= per_bag <= 5.0):
        return False
    combined = f"{text_a} {text_b}".lower()
    return bool(rx_search(r'\b(tea|teabags?|bags?|lipton|brooke|red\s*label|rabea)\b', combined))


def build_catalog_matchers(rows):
    matchers = []
    for r in rows:
        en = normalize_synonyms(r.get('name_en') or '')
        raw_tokens = [TOKEN_SYNONYMS.get(t, t) for t in rx_findall(r'[a-z]+', en)]
        tokens = [t for t in raw_tokens if len(t) >= 3 and t not in STOP_WORDS]
        variants = {t for t in tokens if t in VARIANT_TOKENS}
        size_sig = extract_size_sig(en)
        if len(tokens) >= 2:
            matchers.append((r['id'], tokens[:6], size_sig, variants))
    return matchers


def sizes_match(sig, chunk, ref_text=""):
    if not sig:
        return True
    c_sig = extract_size_sig(chunk)
    if sig[0] == "multi":
        _, cnt, bval, bunit = sig
        if not c_sig:
            return False
        if c_sig[0] != "multi":
            return _is_teabag_count_equiv(c_sig, sig, chunk, ref_text)
        _, c_cnt, c_bval, c_bunit = c_sig
        if c_cnt != cnt:
            return False
        if bunit and c_bunit and bunit != c_bunit:
            return False
        try:
            return abs(float(bval) - float(c_bval)) < 0.5
        except Exception:
            return str(bval) == str(c_bval)
    _, bval, bunit = sig
    if c_sig:
        if c_sig[0] == "multi":
            return _is_teabag_count_equiv(sig, c_sig, ref_text, chunk)
        if c_sig[2] != bunit:
            return False
        try:
            return abs(float(c_sig[1]) - float(bval)) < 0.5
        except Exception:
            return str(c_sig[1]) == str(bval)
    return False


def verify_flyer_match(item_row, seen_text, store, pid, store_stats):
    if not item_row:
        return False
    seen = (seen_text or "").strip()
    if not seen:
        print(f"SKIP_NO_TEXT {pid} {store}")
        return False
    cat_name = normalize_synonyms(item_row.get('name_en') or '')
    seen_norm = normalize_synonyms(seen)

    cat_sig = extract_size_sig(cat_name)
    seen_sig = extract_size_sig(seen_norm)
    if cat_sig is not None:
        if seen_sig is None:
            bump_store(store_stats, store, 'skip_size')
            print(f"SKIP_NO_SIZE {pid} {store}: cat={cat_sig} seen={seen!r}")
            return False
        if not sizes_match(cat_sig, seen_norm, ref_text=cat_name):
            bump_store(store_stats, store, 'skip_size')
            print(f"SKIP_SIZE {pid} {store}: cat={cat_sig} seen_sig={seen_sig} seen={seen!r}")
            return False

    cat_words = {TOKEN_SYNONYMS.get(w, w) for w in rx_findall(r'[a-z]+', cat_name)}
    seen_words = {TOKEN_SYNONYMS.get(w, w) for w in rx_findall(r'[a-z]+', seen_norm)}
    cat_vars = cat_words & VARIANT_TOKENS
    seen_vars = seen_words & VARIANT_TOKENS
    if cat_vars != seen_vars:
        bump_store(store_stats, store, 'skip_variant')
        print(f"SKIP_VARIANT {pid} {store}: cat={sorted(cat_vars)} seen={sorted(seen_vars)} text={seen!r}")
        return False
    return True


def _extract_candidates_from_line(line):
    pat_a = rx_findall(r'([A-Za-z0-9\s\-\.\(\)\/&]{8,90}?)\s+(?:BHD|BD)\s*(\d+\.\d{2,3})\b', line, flags=IGNORECASE)
    pat_b = rx_findall(r'([A-Za-z0-9\s\-\.\(\)\/&]{8,90}?)\s+(\d+\.\d{2,3})\s*(?:BHD|BD)\b', line, flags=IGNORECASE)
    return pat_a + pat_b


def auto_match_text(page_text, store, matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str):
    if not page_text:
        return
    if "\n" in page_text:
        candidates = []
        for raw_line in page_text.splitlines():
            line = raw_line.strip()
            if len(line) < 10:
                continue
            candidates.extend(_extract_candidates_from_line(line))
    else:
        candidates = _extract_candidates_from_line(page_text)

    if candidates:
        bump_store(store_stats, store, 'raw_cands', len(candidates))

    for title_raw, price_str in candidates:
        title_chunk = normalize_synonyms(title_raw)
        try:
            price_val = float(price_str)
        except Exception:
            continue
        chunk_words = {TOKEN_SYNONYMS.get(w, w) for w in rx_findall(r'[a-z]+', title_chunk)}
        chunk_variants = chunk_words & VARIANT_TOKENS
        for pid, req_tokens, size_sig, variants in matchers:
            if (store, pid) in seen:
                continue
            if req_tokens[0] not in chunk_words:
                continue
            if not sizes_match(size_sig, title_chunk, ref_text=" ".join(req_tokens)):
                continue
            if variants != chunk_variants and (variants or chunk_variants):
                if (variants - chunk_variants) or (chunk_variants - variants):
                    continue
            hits = sum(1 for tok in req_tokens if tok in chunk_words)
            n = len(req_tokens)
            needed = n if n <= 3 else max(3, int((n * 3 + 3) // 4))
            if hits >= needed:
                apply_price(by_id, pid, store, price_val, 'AUTO', stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                break


def call_gemini_flyer(api_key, img_bytes, catalog_text, store):
    mime = detect_image_mime(img_bytes)
    if not mime:
        print(f"IMG_SKIP_NOT_IMAGE {store}: len={len(img_bytes or b'')}")
        return [], "skip"

    b64 = base64.b64encode(img_bytes).decode('ascii')
    prompt = (
        "Extract grocery item prices in Bahraini Dinar (BHD) from this supermarket flyer image. "
        "Match ONLY when BOTH the exact brand/product variant AND the exact pack size/weight/count clearly match an item in this list:\n"
        + catalog_text
        + "\nReturn ONLY a valid JSON array of objects with exact fields: "
        '[{"id":"p1","price":4.990,"seen_text":"Tilda Basmati Rice 5kg"}]. '
        "seen_text MUST copy the exact product name, variant, and pack size/weight/count printed on the flyer in English. "
        "If the pack size, weight, count, or variant is missing or unclear in the image, skip it. "
        "If nothing matches with 100% confidence, return []."
    )
    payload = json.dumps({
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": mime, "data": b64}}
            ]
        }]
    }).encode('utf-8')

    last_err = None
    saw_429 = False
    for model_name in GEMINI_MODELS:
        for attempt in range(2):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            req = Request(url, data=payload, headers={'Content-Type': 'application/json'})
            try:
                with urlopen(req, timeout=60) as resp:
                    raw = getattr(resp, 'read')().decode('utf-8', errors='ignore')
                    data = json.loads(raw)
                    txt = data['candidates'][0]['content']['parts'][0]['text'].strip()
                    m = rx_search(r'\[.*\]', txt, DOTALL)
                    return (json.loads(m[0]) if m else []), "ok"
            except HTTPError as he:
                err_body = ""
                try:
                    err_body = he.read().decode('utf-8', errors='ignore').replace('\n', ' ')[:260]
                except Exception:
                    pass
                last_err = f"{model_name} ({mime}): HTTP {he.code} {he.reason} | {err_body}"
                if he.code == 429:
                    saw_429 = True
                    retry_wait = 15 if attempt == 0 else 25
                    ra = he.headers.get('Retry-After') if he.headers else None
                    if ra:
                        try:
                            retry_wait = max(5, min(45, int(float(ra))))
                        except Exception:
                            pass
                    time.sleep(retry_wait)
                    continue
                if he.code in (500, 502, 503, 504):
                    time.sleep(5)
                    continue
                break
            except Exception as exc:
                last_err = f"{model_name} ({mime}): {exc}"
                time.sleep(4)
    print(f"GEMINI_ERR {store}: {last_err}")
    return [], ("429" if saw_429 else "err")


def main():
    with open(CSV_PATH, 'r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    fields = list(rows[0].keys()) if rows else []

    by_id = {r['id']: r for r in rows}
    NEW_STORES = ["أنصار جاليري", "أسواق العوافي", "سوبرماركت جواد", "طلال ماركت", "داي تو داي", "أسواق المنتزه"]
    added_cols = False
    for ns in NEW_STORES:
        if ns not in fields:
            fields.append(ns)
            for r in rows:
                r[ns] = ""
            added_cols = True

    store_cols = [c for c in fields if c not in META_COLS]
    matchers = build_catalog_matchers(rows)
    catalog_text = "\n".join(f"{r['id']}: {r['name_en']}" for r in rows)
    cache = {}
    stats = {
        'updated': 0, 'same': 0, 'miss': 0,
        'skip_outlier': 0, 'skip_sanity': 0,
        'gemini_ok': 0, 'gemini_429': 0, 'gemini_err': 0,
    }
    store_stats = {
        st: {'raw_cands': 0, 'updated': 0, 'same': 0, 'skip_outlier': 0, 'skip_sanity': 0, 'skip_variant': 0, 'skip_size': 0}
        for st in store_cols
    }
    seen = set()

    today_dt = datetime.now(timezone.utc)
    today_str = today_dt.strftime("%Y-%m-%d")
    cutoff_str = (today_dt - timedelta(days=FRESH_DAYS)).strftime("%Y-%m-%d")
    history_cutoff_str = (today_dt - timedelta(days=30)).strftime("%Y-%m-%d")

    verified_map = {}
    verified_dates = {}
    if os.path.exists(VERIFIED_PATH):
        try:
            with open(VERIFIED_PATH, 'r', encoding='utf-8') as vf:
                old_data = json.load(vf)
            old_dates = old_data.get('verified_dates')
            if isinstance(old_dates, dict):
                for st_name, pid_map in old_dates.items():
                    if not isinstance(pid_map, dict):
                        continue
                    for pid, dstr in pid_map.items():
                        if pid in by_id and isinstance(dstr, str) and dstr >= history_cutoff_str:
                            verified_dates.setdefault(st_name, {})[pid] = dstr
                            if dstr >= cutoff_str:
                                verified_map.setdefault(st_name, set()).add(pid)
            else:
                legacy_date = str(old_data.get('updated_at') or '')
                if legacy_date >= cutoff_str:
                    old_ver = old_data.get('verified', {})
                    for st_name, pid_list in old_ver.items():
                        for pid in pid_list:
                            if pid in by_id:
                                verified_dates.setdefault(st_name, {})[pid] = legacy_date
                                verified_map.setdefault(st_name, set()).add(pid)
        except Exception as exc:
            print(f"VERIFIED_LOAD_ERR: {exc}")

    if ENABLE_LOOSE_HTML_REGEX:
        for pid, store, url, pattern in HTML_SOURCES:
            if url not in cache:
                try:
                    raw = fetch_bytes(url).decode('utf-8', errors='ignore')
                    cache[url] = clean_html_text(raw)
                    time.sleep(random.uniform(0.5, 1.0))
                except Exception as exc:
                    print(f"HTML_ERR {url}: {exc}")
                    cache[url] = ''
            txt = cache[url]
            if not txt:
                continue
            m = rx_search(pattern, txt, IGNORECASE | DOTALL)
            if m:
                try:
                    apply_price(by_id, pid, store, float(m[1]), 'HTML', stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                except Exception:
                    stats['miss'] += 1
            else:
                stats['miss'] += 1
    else:
        print("HTML_SOURCES_SKIPPED: loose decimal regex disabled for price accuracy")

    for url in ALOSRA_CATEGORY_URLS:
        if url not in cache:
            try:
                raw = fetch_bytes(url).decode('utf-8', errors='ignore')
                cache[url] = clean_html_text(raw)
                time.sleep(random.uniform(0.4, 0.9))
            except Exception as exc:
                print(f"ALOSRA_CAT_ERR {url}: {exc}")
                cache[url] = ''
        auto_match_text(cache[url], "أسواق الأسرة", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)

    for base_url in LULU_CATEGORY_URLS:
        for pg in (1, 2, 3, 4, 5):
            url = base_url if pg == 1 else f"{base_url}?page={pg}"
            if url not in cache:
                try:
                    raw = fetch_bytes(url).decode('utf-8', errors='ignore')
                    cache[url] = extract_lulu_text(raw)
                    time.sleep(random.uniform(0.4, 0.8))
                except Exception as exc:
                    print(f"LULU_ERR {url}: {exc}")
                    cache[url] = ''
            if not cache[url]:
                break
            auto_match_text(cache[url], "لولو هايبرماركت", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)

    print("MEGAMART_DEFERRED: fetched via Playwright to avoid HTTP 403")

    api_key = os.environ.get('GEMINI_API_KEY', '').strip()

    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--disable-http2"])
            context = browser.new_context(
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
                locale='en-BH'
            )
            page = context.new_page()

            for store, url, items in PW_SOURCES:
                try:
                    page.goto(url, wait_until='domcontentloaded', timeout=25000)
                    page.wait_for_timeout(random.randint(1200, 1800))
                    body_text = page.inner_text('body')
                    if ENABLE_LOOSE_HTML_REGEX:
                        for pid, pat in items:
                            m = rx_search(pat, body_text, IGNORECASE | DOTALL)
                            if m:
                                apply_price(by_id, pid, store, float(m[1]), 'PW', stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                            else:
                                stats['miss'] += 1
                    auto_match_text(body_text, store, matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                except Exception as exc:
                    print(f"PW_ERR {url}: {exc}")

            for pg in range(1, MEGAMART_PAGES + 1):
                mm_url = f"https://megamart.bh/en/catalogue/?page={pg}"
                try:
                    page.goto(mm_url, wait_until='domcontentloaded', timeout=25000)
                    page.wait_for_timeout(random.randint(1200, 1800))
                    mm_html = page.content()
                    mm_text = extract_megamart_text(mm_html)
                    if not mm_text:
                        break
                    auto_match_text(mm_text, "ميغامارت", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                except Exception as exc:
                    print(f"MEGAMART_PW_ERR {mm_url}: {exc}")
                    break

            for url in JAZIRA_EXTRA_URLS:
                try:
                    page.goto(url, wait_until='domcontentloaded', timeout=25000)
                    page.wait_for_timeout(random.randint(1000, 1600))
                    body_text = page.inner_text('body')
                    auto_match_text(body_text, "سوبرماركت الجزيرة", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                except Exception as exc:
                    print(f"JAZIRA_EXTRA_ERR {url}: {exc}")

            bp_urls = list(BAHRAIN_PRIDE_URLS)
            try:
                page.goto("https://bahrainpride.com/", wait_until='domcontentloaded', timeout=25000)
                page.wait_for_timeout(1500)
                found_bp = page.eval_on_selector_all(
                    'a[href]',
                    "els => els.map(e => e.href).filter(h => /bahrainpride\\.com\\/(c|d)\\/\\d+/.test(h))"
                )
                for u in found_bp:
                    base_u = u.split('?')[0]
                    if base_u not in bp_urls:
                        bp_urls.append(base_u)
            except Exception as exc:
                print(f"BP_DISCOVER_ERR: {exc}")
            for base_bp in bp_urls[:14]:
                for bp_pg in range(1, BAHRAIN_PRIDE_PAGES + 1):
                    url = base_bp if bp_pg == 1 else f"{base_bp}?page={bp_pg}"
                    try:
                        page.goto(url, wait_until='domcontentloaded', timeout=25000)
                        page.wait_for_timeout(random.randint(1000, 1500))
                        body_text = page.inner_text('body')
                        if not body_text or 'BHD' not in body_text.upper():
                            break
                        bp_lines = extract_bahrain_pride_text(body_text)
                        auto_match_text(bp_lines or body_text, "بحرين برايد", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                    except Exception as exc:
                        print(f"BP_ERR {url}: {exc}")
                        break

            for url in RAMEZ_SHOP_URLS:
                try:
                    page.goto(url, wait_until='domcontentloaded', timeout=25000)
                    page.wait_for_timeout(2000)
                    for _ in range(5):
                        page.evaluate("window.scrollBy(0, 1400)")
                        page.wait_for_timeout(700)
                    body_text = page.inner_text('body')
                    if body_text and len(body_text) >= 200:
                        auto_match_text(body_text, "رامز هايبرماركت", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                except Exception as exc:
                    print(f"RAMEZ_SHOP_ERR {url}: {exc}")

            hm_err_streak = 0
            for base_hm in HYPERMAX_URLS:
                if hm_err_streak >= 2:
                    print("HYPERMAX_STOP: 2 consecutive errors — skipping remaining Hypermax URLs.")
                    break
                max_pg = HYPERMAX_MAX_PAGES
                hm_pg = 0
                while hm_pg < max_pg:
                    url = base_hm if hm_pg == 0 else f"{base_hm}?currentPage={hm_pg}"
                    try:
                        page.goto(url, wait_until='domcontentloaded', timeout=25000)
                        page.wait_for_timeout(random.randint(1200, 1800))
                        hm_text, total_pages, item_count = extract_hypermax_text(page.content())
                        if hm_pg == 0 and total_pages > 0:
                            max_pg = min(total_pages, HYPERMAX_MAX_PAGES)
                        if item_count > 0:
                            auto_match_text(hm_text, "هايبر ماكس", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                        else:
                            for _ in range(4):
                                page.evaluate("window.scrollBy(0, 1400)")
                                page.wait_for_timeout(700)
                            body_text = page.inner_text('body')
                            if not body_text or len(body_text) < 200:
                                break
                            auto_match_text(body_text, "هايبر ماكس", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                    except Exception as exc:
                        print(f"HYPERMAX_ERR {url}: {exc}")
                        hm_err_streak += 1
                        break
                    hm_pg += 1

            for store_name, url in EXTRA_WEB_STORES:
                if any(store_name in r for r in rows[:1]):
                    ext_page = None
                    try:
                        ext_page = context.new_page()
                        ext_page.goto(url, wait_until='domcontentloaded', timeout=25000)
                        ext_page.wait_for_timeout(2000)
                        for _ in range(4):
                            ext_page.evaluate("window.scrollBy(0, 1200)")
                            ext_page.wait_for_timeout(600)
                        body_text = ext_page.inner_text('body')
                        if body_text and len(body_text) >= 200:
                            auto_match_text(body_text, store_name, matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                    except Exception as exc:
                        print(f"EXTRA_STORE_ERR {store_name} {url}: {exc}")
                    finally:
                        if ext_page is not None:
                            try:
                                ext_page.close()
                            except Exception:
                                pass

            if api_key:
                rot = today_dt.timetuple().tm_yday % len(FLYER_SOURCES)
                rotated_flyers = FLYER_SOURCES[rot:] + FLYER_SOURCES[:rot]
                print(f"FLYER_ROTATE offset={rot} first_store={rotated_flyers[0][0]}")
                quota_streak = 0
                err_streak = 0
                stop_flyers = False
                seen_img_global = set()
                for store, url in rotated_flyers:
                    if stop_flyers:
                        break
                    f_page = None
                    try:
                        f_page = context.new_page()
                        target_pages = [url]
                        f_page.goto(url, wait_until='domcontentloaded', timeout=25000)
                        f_page.wait_for_timeout(3000)
                        if 'clicflyer.com' in url:
                            flyer_links = f_page.eval_on_selector_all(
                                'a[href]',
                                "els => els.map(e => e.href).filter(h => h.includes('/flyer') || h.includes('/flyers/'))"
                            )
                            uniq_flyers = list(dict.fromkeys(flyer_links))[:CLIC_MAX_FLYERS]
                            if uniq_flyers:
                                target_pages = uniq_flyers
                        seen_imgs = set()
                        store_imgs = []
                        for tp in target_pages:
                            if tp != url:
                                print(f"CLIC_OPEN {store}: {tp}")
                                f_page.goto(tp, wait_until='domcontentloaded', timeout=25000)
                                f_page.wait_for_timeout(2500)
                            for _ in range(5):
                                f_page.evaluate("window.scrollBy(0, 1800)")
                                f_page.wait_for_timeout(700)
                            imgs = f_page.eval_on_selector_all(
                                'img',
                                "els => els.map(e => ({src: e.currentSrc || e.src || '', w: e.naturalWidth || 0})).filter(x => x.w >= 350 && x.src.startsWith('http')).map(x => x.src)"
                            )
                            for src in imgs:
                                if src not in seen_imgs and src not in seen_img_global:
                                    seen_imgs.add(src)
                                    seen_img_global.add(src)
                                    store_imgs.append(src)
                                if len(store_imgs) >= FLYER_MAX_IMGS:
                                    break
                        unique_imgs = store_imgs[:FLYER_MAX_IMGS]
                        print(f"FLYER_IMGS {store}: found={len(unique_imgs)} pages={len(target_pages)}")
                        for img_url in unique_imgs:
                            if stop_flyers:
                                break
                            try:
                                img_bytes = fetch_bytes(img_url)
                            except Exception as iexc:
                                print(f"IMG_ERR {store}: {iexc}")
                                continue
                            matches, status = call_gemini_flyer(api_key, img_bytes, catalog_text, store)
                            if status == "skip":
                                continue
                            if status == "429":
                                stats['gemini_429'] += 1
                                quota_streak += 1
                                err_streak = 0
                                if quota_streak >= MAX_429_STREAK:
                                    print(f"GEMINI_QUOTA_STOP: {quota_streak} consecutive 429s — stopping flyer calls cleanly.")
                                    stop_flyers = True
                                    break
                                continue
                            if status == "err":
                                stats['gemini_err'] += 1
                                err_streak += 1
                                if err_streak >= MAX_ERR_STREAK:
                                    print(f"GEMINI_ERR_STOP: {err_streak} consecutive non-429 errors — check GEMINI_ERR message above.")
                                    stop_flyers = True
                                    break
                                continue
                            stats['gemini_ok'] += 1
                            quota_streak = 0
                            err_streak = 0
                            print(f"GEMINI_MATCH {store}: count={len(matches)}")
                            for item in matches:
                                pid = str(item.get('id', ''))
                                seen_text = str(item.get('seen_text', '') or '')
                                if not verify_flyer_match(by_id.get(pid), seen_text, store, pid, store_stats):
                                    continue
                                apply_price(by_id, pid, store, float(item.get('price', 0)), 'GEMINI', stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                            time.sleep(GEMINI_PACE_SEC)
                    except Exception as exc:
                        print(f"FLYER_ERR {url}: {exc}")
                    finally:
                        if f_page is not None:
                            try:
                                f_page.close()
                            except Exception:
                                pass

            browser.close()
    except Exception as exc:
        print(f"PLAYWRIGHT_UNAVAILABLE: {exc}")

    if (stats['updated'] > 0 or added_cols) and fields:
        with open(CSV_PATH, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    fresh_total = sum(len(v) for v in verified_map.values())
    if verified_map or verified_dates:
        v_out = {
            "updated_at": today_str,
            "fresh_days": FRESH_DAYS,
            "verified": {k: sorted(v) for k, v in verified_map.items() if v},
            "verified_dates": {k: dict(sorted(v.items())) for k, v in verified_dates.items() if v},
        }
        with open(VERIFIED_PATH, 'w', encoding='utf-8') as vf:
            json.dump(v_out, vf, ensure_ascii=False, indent=2)

    print("=== PER-STORE AUDIT ===")
    for st in store_cols:
        s = store_stats.get(st, {})
        print(
            f"STORE [{st}]: raw_cands={s.get('raw_cands', 0)} updated={s.get('updated', 0)} same={s.get('same', 0)} "
            f"skip_outlier={s.get('skip_outlier', 0)} skip_sanity={s.get('skip_sanity', 0)} "
            f"skip_variant={s.get('skip_variant', 0)} skip_size={s.get('skip_size', 0)}"
        )
    print("=== END PER-STORE AUDIT ===")

    print(
        f"SUMMARY updated={stats['updated']} same={stats['same']} miss={stats['miss']} "
        f"skip_outlier={stats['skip_outlier']} skip_sanity={stats['skip_sanity']} "
        f"gemini_ok={stats['gemini_ok']} gemini_429={stats['gemini_429']} gemini_err={stats['gemini_err']} "
        f"fresh_verified={fresh_total}"
    )


if __name__ == '__main__':
    main()
