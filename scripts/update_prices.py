import csv
import os
from re import findall, search, IGNORECASE, DOTALL
from urllib.request import Request, urlopen

CSV_PATH = os.path.join(os.path.dirname(__file__), '..', 'prices.csv')

DIRECT_TARGETS = [
    # Lulu Hypermarket Bahrain
    ('p1', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-rice-pasta-noodles-rice/', r'Tilda[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p2', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-rice-pasta-noodles-rice/', r'Abu\s*Kass[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p3', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-rice-pasta-noodles-rice/', r'Sunwhite[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p131', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/Online-Exclusive/c/CPBHN037/', r'Al\s*Walimah[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p4', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Afia', r'Afia[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p5', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Noor', r'Noor[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p10', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Al%20Osra', r'Fine\s+Sugar[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p16', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Saudia', r'Tomato\s+Paste[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p21', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Quaker', r'Oats[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p22', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Kellogg', r'Corn\s+Flakes[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p31', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Heinz', r'Ketchup[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p36', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Almarai', r'UHT[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p38', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Nido', r'Nido[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p52', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/Online-Exclusive/c/CPBHN037/', r'White\s+Egg[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p56', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Sadia', r'Chicken[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p74', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Lipton', r'Yellow\s+Label[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p86', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Tide', r'Tide[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD'),
    ('p89', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/fairy-max-plus-dish-washing-liquid-lemon-1-litre/p/2068814/', r'(\d+\.\d{2,3})\s*BHD'),

    # Alosra Online Bahrain (including Fresh Produce & Staples)
    ('p1', 'أسواق الأسرة', 'https://www.alosraonline.com/', r'Tilda\s+Original\s+Basmati\s+Rice\s+5kg.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p27', 'أسواق الأسرة', 'https://www.alosraonline.com/', r'White\s+Sandwich\s+Bread\s+600g.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p101', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Fresh\s+Local\s+Tomato.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p102', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Fresh\s+Red\s+Indian\s+Onion.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p103', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Potato\s+M\.E.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p104', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Fresh\s+Small\s+Cucumber.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p105', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Carrots.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p106', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Green\s+Capsicum.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p108', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Fresh\s+Eggplant.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p111', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Cabbage\s+White.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p112', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Cauliflower.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p114', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Garlic\s+China.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p115', 'أسواق الأسرة', 'https://www.alosraonline.com/vegetables.html', r'Fresh\s+Ginger.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p107', 'أسواق الأسرة', 'https://www.alosraonline.com/', r'Fresh\s+Lemon.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p117', 'أسواق الأسرة', 'https://www.alosraonline.com/', r'Banana.{0,180}?BD\s*(\d+\.\d{2,3})'),
    ('p124', 'أسواق الأسرة', 'https://www.alosraonline.com/', r'Watermelon.{0,180}?BD\s*(\d+\.\d{2,3})'),

    # Al Jazira Supermarket Bahrain
    ('p4', 'سوبرماركت الجزيرة', 'https://www.aljazirasupermarkets.com/brand/AFIA/', r'BHD\s*(\d+\.\d{2,3})'),
    ('p31', 'سوبرماركت الجزيرة', 'https://www.aljazirasupermarkets.com/brand/HEINZ/', r'BHD\s*(\d+\.\d{2,3})'),
    ('p36', 'سوبرماركت الجزيرة', 'https://www.aljazirasupermarkets.com/brand/ALMARAI/', r'BHD\s*(\d+\.\d{2,3})'),
    ('p56', 'سوبرماركت الجزيرة', 'https://www.aljazirasupermarkets.com/brand/SADIA/', r'BHD\s*(\d+\.\d{2,3})'),
    ('p86', 'سوبرماركت الجزيرة', 'https://www.aljazirasupermarkets.com/brand/TIDE/', r'BHD\s*(\d+\.\d{2,3})'),
    ('p89', 'سوبرماركت الجزيرة', 'https://www.aljazirasupermarkets.com/brand/FAIRY/', r'BHD\s*(\d+\.\d{2,3})'),
]

D4D_FEEDS = [
    ('نستو هايبرماركت', 'https://d4donline.com/en/bahrain/bahrain/offers/nesto-441/products/38/rice', [('p1', r'Tilda'), ('p2', r'Abu\s*Kass'), ('p3', r'Sunwhite'), ('p131', r'Walimah')]),
    ('نستو هايبرماركت', 'https://d4donline.com/en/bahrain/bahrain/offers/nesto-441/products/60/sugar-sweetener', [('p10', r'Al\s*Osra'), ('p11', r'SIS')]),
    ('نستو هايبرماركت', 'https://d4donline.com/en/bahrain/bahrain/offers/nesto-441/products/39/oil-ghee', [('p4', r'Afia'), ('p5', r'Noor'), ('p6', r'Rahma')]),
    ('لولو هايبرماركت', 'https://d4donline.com/en/bahrain/bahrain/offers/lulu-hypermarket-4/products/38/rice', [('p1', r'Tilda'), ('p2', r'Abu\s*Kass'), ('p3', r'Sunwhite')]),
]


def fetch_html(url):
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
    with urlopen(req, timeout=12) as resp:
        read_fn = getattr(resp, 'read')
        return read_fn().decode('utf-8', errors='ignore')


def main():
    with open(CSV_PATH, 'r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
        fieldnames = list(rows[0].keys()) if rows else []

    by_id = {r['id']: r for r in rows}
    cache = {}
    updated = 0

    for pid, store_col, url, pattern in DIRECT_TARGETS:
        if pid not in by_id or store_col not in fieldnames:
            continue
        try:
            if url not in cache:
                cache[url] = fetch_html(url)
            m = search(pattern, cache[url], IGNORECASE | DOTALL)
            if m:
                val = float(m[1])
                if 0.05 <= val <= 50.0:
                    by_id[pid][store_col] = f'{val:.3f}'
                    updated += 1
        except Exception as e:
            print(f'Skip {pid} ({store_col}): {e}')

    for store_col, url, items in D4D_FEEDS:
        if store_col not in fieldnames:
            continue
        try:
            if url not in cache:
                cache[url] = fetch_html(url)
            html = cache[url]
            for pid, kw in items:
                if pid not in by_id:
                    continue
                m = search(kw + r'.{0,350}?BHD\s*(\d+\.\d{2,3})', html, IGNORECASE | DOTALL)
                if m:
                    prices = [float(x) for x in findall(r'BHD\s*(\d+\.\d{2,3})', m[0], IGNORECASE)]
                    if prices:
                        best = min(prices)
                        if 0.05 <= best <= 50.0:
                            by_id[pid][store_col] = f'{best:.3f}'
                            updated += 1
        except Exception as e:
            print(f'Skip D4D ({store_col}): {e}')

    with open(CSV_PATH, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f'Updated {updated} live Bahrain prices across stores.')


if __name__ == '__main__':
    main()
