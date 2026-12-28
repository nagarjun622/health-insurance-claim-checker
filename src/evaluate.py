import csv
import re
import sys

from search import MODES, chunks, search

TOP_K = 10
NAME = sys.argv[1] if len(sys.argv) == 2 else "questions"


def simple(text):
    """Keep only letters and numbers, so spaces and symbols do not matter."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def read_csv(path):
    with open(path, encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


# A chunk is correct only if it contains one of the key phrases of the question
keys = {
    row["id"]: [simple(phrase) for phrase in row["key"].split("|")]
    for row in read_csv("eval/key_phrases.csv")
}
questions = [q for q in read_csv(f"eval/{NAME}.csv") if q["answer"] != "NOT IN POLICY"]

# A fresh question file has its key phrases in its own "key" column
for q in questions:
    if q.get("key"):
        keys[q["id"]] = [simple(phrase) for phrase in q["key"].split("|")]


def is_correct(chunk, question_id):
    text = simple(chunk["text"])
    return any(phrase in text for phrase in keys[question_id])


# Check the test itself: every question needs a phrase that exists in its policy
for q in questions:
    if q["id"] not in keys:
        raise SystemExit(f"Q{q['id']} has no key phrase")
    if not any(c["policy"] == q["policy"] and is_correct(c, q["id"]) for c in chunks):
        print(f"WARNING: no chunk contains the key phrase of Q{q['id']}")

ranks = {mode: [] for mode in MODES}

print(f"\nPosition of the first chunk with the correct rule (- means not in the top {TOP_K})\n")
print("Question  " + "".join(f"{mode:>9}" for mode in MODES))

for q in questions:
    line = f"Q{q['id']:<9}"
    for mode in MODES:
        found = search(q["question"], q["policy"], TOP_K, mode)
        rank = next((n for n, c in enumerate(found, start=1) if is_correct(c, q["id"])), None)
        ranks[mode].append(rank)
        line += f"{rank or '-':>9}"
    print(line)

print(f"\nScore on {len(questions)} questions")
for k in (1, 3, 5, 8, 10):
    line = f"Top {k:<6}"
    for mode in MODES:
        line += f"{sum(1 for rank in ranks[mode] if rank and rank <= k):>9}"
    print(line)