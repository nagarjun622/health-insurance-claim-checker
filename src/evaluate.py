import csv

from search import MODES, search

TOP_K = 8

with open("eval/questions.csv", encoding="utf-8-sig") as file:
    questions = [q for q in csv.DictReader(file) if q["pages"]]

# ranks["vector"][0] is where vector search found question 1 (None means missed)
ranks = {mode: [] for mode in MODES}

print("Position of the first correct page (- means not in the top 8)\n")
print("Question  " + "".join(f"{mode:>9}" for mode in MODES))

for q in questions:
    correct = {int(page) for page in q["pages"].split(";")}
    line = f"Q{q['id']:<9}"
    for mode in MODES:
        found = [r["page"] for r in search(q["question"], q["policy"], TOP_K, mode)]
        rank = next((i for i, page in enumerate(found, start=1) if page in correct), None)
        ranks[mode].append(rank)
        line += f"{rank or '-':>9}"
    print(line)

print(f"\nScore on {len(questions)} questions")
for k in (1, 3, 5, 8):
    line = f"Top {k:<6}"
    for mode in MODES:
        line += f"{sum(1 for rank in ranks[mode] if rank and rank <= k):>9}"
    print(line)