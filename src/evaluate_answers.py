import csv
import sys
import time
from pathlib import Path

from answer import answer

NAME = sys.argv[1] if len(sys.argv) == 2 else "questions"
OUTPUT = Path(f"eval/answers_{NAME}.csv")
WAIT_SECONDS = 60  # stay under the free limit of tokens per minute
COLUMNS = ["id", "question", "expected", "answer", "rule", "pages", "quote_checked", "found_ok", "correct"]

with open(f"eval/{NAME}.csv", encoding="utf-8-sig") as file:
    questions = list(csv.DictReader(file))

# If the run stopped halfway, carry on from there
done = set()
if OUTPUT.exists():
    with open(OUTPUT, encoding="utf-8-sig") as file:
        done = {row["id"] for row in csv.DictReader(file)}
else:
    with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as file:
        csv.DictWriter(file, COLUMNS).writeheader()

for q in questions:
    if q["id"] in done:
        continue

    result = answer(q["question"], q["policy"])
    should_find = q["answer"] != "NOT IN POLICY"
    row = {
        "id": q["id"],
        "question": q["question"],
        "expected": q["answer"],
        "answer": result["answer"],
        "rule": result["rule"],
        "pages": result["pages"],
        "quote_checked": result["quote_checked"],
        "found_ok": result["found"] == should_find,
        "correct": "",  # you fill this in: yes or no
    }
    with open(OUTPUT, "a", newline="", encoding="utf-8-sig") as file:
        csv.DictWriter(file, COLUMNS).writerow(row)

    print(f"\nQ{q['id']}: {q['question']}\n  Expected: {q['answer']}\n  Got:      {result['answer']}", flush=True)
    time.sleep(WAIT_SECONDS)

print(f"\nFinished. Open {OUTPUT} and mark each answer yes or no.")