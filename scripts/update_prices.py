import csv
import os
from re import search, IGNORECASE, DOTALL
from urllib.request import Request, urlopen

CSV_PATH = os.path.join(os.path.dirname(__file__), '..', 'prices.csv')

TARGETS = [
    ('p1', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-rice-pasta-noodles-rice/', r'Tilda[^0-9]{0,120}?(\d+\.\d{2,3})\s*BHD'),
    ('p3', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-rice-pasta-noodles-rice/', r'Sunwhite[^0-9]{0,120}?(\d+\.\d{2,3})\s*BHD'),
    ('p4', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Afia', r'Afia[^0-9]{0,120}?(\d+\.\d{2,3})\s*BHD'),
    ('p10', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Al%20Osra', r'Fine\s+Sugar[^0-9]{0,120}?(\d+\.\d{2,3})\s*BHD'),
    ('p89', 'لولو هايبرماركت', 'https://gcc.luluhypermarket.com/en-bh/fairy-max-plus-dish-washing-liquid-lemon-1-litre/p/2068814/', r'(\d+\.\d{2,3})\s*BHD'),
    ('p4', 'سوبرماركت الجزيرة', 'https://www.aljazirasupermarkets.com/brand/AFIA/', r'BHD\s*(\d+\.\d{2,3})'),
    ('p86', 'سوبرماركت الجزيرة', 'https://www.aljazirasupermarkets.com/brand/TIDE/', r'BHD\s*(\d+\.\d{2,3})'),
    ('p89', 'سوبرماركت الجزيرة', 'https://www.aljazirasupermarkets.com/brand/FAIRY/', r'BHD\s*(\d+\.\d{2,3})'),
]

def fetch_html(url):
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urlopen(req, timeout=20) as resp:
        read_fn = getattr(resp, 'read')
        return read_fn().decode('utf-8', errors='ignore')

def main():
    with open(CSV_PATH, 'r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
        fieldnames = list(rows[0].keys()) if rows else []

    by_id = {r['id']: r for r in rows}
    cache = {}
    updated = 0

    for pid, store_col, url, pattern in TARGETS:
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

    with open(CSV_PATH, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f'Updated {updated} prices safely.')

if __name__ == '__main__':
    main()
