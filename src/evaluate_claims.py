import csv
import time
from datetime import date
from pathlib import Path

from claim_check import check_claim

OUTPUT = Path("eval/claims_results.csv")
WAIT_SECONDS = 60  # stay under the free limit of tokens per minute
COLUMNS = ["id", "treatment", "expected", "got", "verdict_ok", "wait_ok", "treatment_message", "pages"]


def read_csv(path):
    with open(path, encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


# If the run stopped halfway, carry on from there
if not OUTPUT.exists():
    with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as file:
        csv.DictWriter(file, COLUMNS).writeheader()
done = {row["id"] for row in read_csv(OUTPUT)}

for claim in read_csv("eval/claims.csv"):
    if claim["id"] in done:
        continue

    report = check_claim(
        claim["policy"], claim["treatment"],
        date.fromisoformat(claim["start"]), date.fromisoformat(claim["admission"]),
        sum_insured=500000, room_rent=5000, entry_age=30,
        pre_existing=claim["pre_existing"], accident=claim["accident"] == "yes",
    )
    treatment = report["checks"][0]
    row = {
        "id": claim["id"],
        "treatment": claim["treatment"],
        "expected": claim["expected"],
        "got": report["verdict"],
        "verdict_ok": report["verdict"] == claim["expected"],
        # The right verdict with the wrong number of months is still a mistake
        "wait_ok": not claim["wait"] or f"{claim['wait']} month" in treatment["message"],
        "treatment_message": treatment["message"],
        "pages": treatment["pages"],
    }
    with open(OUTPUT, "a", newline="", encoding="utf-8-sig") as file:
        csv.DictWriter(file, COLUMNS).writerow(row)

    mark = "OK   " if row["verdict_ok"] and row["wait_ok"] else "WRONG"
    print(f"\n{mark} {row['id']} {row['treatment']}\n  Expected: {row['expected']} | Got: {row['got']}"
          f"\n  {treatment['message']} (page {treatment['pages']})", flush=True)
    time.sleep(WAIT_SECONDS)

rows = read_csv(OUTPUT)
right = sum(r["verdict_ok"] == "True" and r["wait_ok"] == "True" for r in rows)
# The most dangerous mistake: telling someone they are covered when they are not
dangerous = [r["id"] for r in rows if r["got"] == "Likely covered" and r["expected"] != "Likely covered"]
print(f"\nCorrect: {right}/{len(rows)}")
print(f"Wrongly said 'Likely covered': {len(dangerous)} {dangerous or ''}")