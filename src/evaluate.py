import csv

from search import search

TOP_K = 5

with open("eval/questions.csv", encoding="utf-8-sig") as file:
    questions = list(csv.DictReader(file))

ranks = []
not_in_policy = []

for q in questions:
    results = search(q["question"], q["policy"], TOP_K)

    if not q["pages"]:
        not_in_policy.append((q["id"], results[0]["score"]))
        continue

    correct = {int(page) for page in q["pages"].split(";")}
    found = [r["page"] for r in results]
    # Position of the first chunk that comes from a correct page
    rank = next((i for i, page in enumerate(found, start=1) if page in correct), None)
    ranks.append(rank)

    status = f"found at {rank}" if rank else "MISSED"
    print(f"Q{q['id']:<3} {status:<11} top score {results[0]['score']:.2f}  "
          f"correct {sorted(correct)}  got {found}")

print("\nQuestions with no answer in the policy:")
for number, score in not_in_policy:
    print(f"Q{number:<3} top score {score:.2f}")

print(f"\nScore on {len(ranks)} questions")
for k in (1, 3, 5):
    hits = sum(1 for rank in ranks if rank and rank <= k)
    print(f"Correct page in top {k}: {hits}/{len(ranks)}")