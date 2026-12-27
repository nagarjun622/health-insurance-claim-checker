import json
import sys
from pathlib import Path

if len(sys.argv) != 3:
    sys.exit('Use it like this: python src\\find.py arogya_sanjeevani "room rent"')

policy = sys.argv[1]
phrase = sys.argv[2].lower()

pages = json.loads(Path("data/pages.json").read_text(encoding="utf-8"))

count = 0
for p in pages:
    if p["policy"] != policy:
        continue

    # Join broken lines so a phrase split over two lines is still found
    text = " ".join(p["text"].split())
    start = text.lower().find(phrase)

    while start != -1:
        count += 1
        snippet = text[max(0, start - 120): start + 180]
        print(f"\n--- page {p['page']} ---\n{snippet}")
        start = text.lower().find(phrase, start + len(phrase))

print(f"\n{count} results")