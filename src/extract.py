import json
import re
from pathlib import Path

import pymupdf

pages = []

for pdf in sorted(Path("data/policies").glob("*.pdf")):
    policy_pages = []

    # Read the PDF one page at a time
    with pymupdf.open(pdf) as doc:
        for number, page in enumerate(doc, start=1):
            policy_pages.append({
                "policy": pdf.stem,
                "page": number,
                "text": page.get_text(),
            })

    # Count empty pages and look for the policy ID (UIN)
    all_text = " ".join(p["text"] for p in policy_pages)
    empty = sum(not p["text"].strip() for p in policy_pages)
    uins = sorted(set(re.findall(r"[A-Z]{3}HLIP\d{5}V\d{6}", all_text)))

    print(f"{pdf.stem}: {len(policy_pages)} pages, {empty} empty, UIN: {uins}")
    pages.extend(policy_pages)

# Save everything in one file
Path("data/pages.json").write_text(
    json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"Saved {len(pages)} pages to data/pages.json")