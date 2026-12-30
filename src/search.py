import json
import re
import sys

import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

from build_index import MODEL_NAME
from data_files import data_file

# This model works better when a question starts with this sentence
QUESTION_START = "Represent this sentence for searching relevant passages: "
RERANKER_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"
CANDIDATES = 20  # how many chunks each search passes on

# Very common words that do not help keyword search
COMMON_WORDS = set(
    "a an and any are as at be by can do does for from get have how i if in is it "
    "me my not of on or that the their they this to was what when which will with you your".split()
)

chunks = json.loads(data_file("chunks.json").read_text(encoding="utf-8"))
vectors = np.load(data_file("vectors.npy"))
if len(chunks) != len(vectors):
    sys.exit("Chunks and vectors do not match. Run: python src\\build_index.py")

model = SentenceTransformer(MODEL_NAME)
reranker = CrossEncoder(RERANKER_NAME)


def words(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in COMMON_WORDS]


# Each policy gets its own keyword search
policy_chunks = {}
for i, chunk in enumerate(chunks):
    policy_chunks.setdefault(chunk["policy"], []).append(i)
keyword_index = {
    policy: BM25Okapi([words(chunks[i]["text"]) for i in ids])
    for policy, ids in policy_chunks.items()
}


def vector_search(question, policy):
    """Search by meaning."""
    ids = policy_chunks[policy]
    question_vector = model.encode(QUESTION_START + question, normalize_embeddings=True)
    scores = vectors[ids] @ question_vector
    return [(ids[i], float(scores[i])) for i in np.argsort(-scores)[:CANDIDATES]]


def keyword_search(question, policy):
    """Search by exact words. Rare words count more."""
    ids = policy_chunks[policy]
    scores = keyword_index[policy].get_scores(words(question))
    best = np.argsort(-scores)[:CANDIDATES]
    return [(ids[i], float(scores[i])) for i in best if scores[i] > 0]


def hybrid_search(question, policy):
    """Join both lists. A chunk ranked high in either list gets more points."""
    points = {}
    for results in (vector_search(question, policy), keyword_search(question, policy)):
        for rank, (i, _) in enumerate(results, start=1):
            points[i] = points.get(i, 0) + 1 / (60 + rank)
    return sorted(points.items(), key=lambda item: -item[1])


def rerank_search(question, policy):
    """A second model reads the question with each chunk, then sorts them again."""
    ids = [i for i, _ in hybrid_search(question, policy)]
    scores = reranker.predict([(question, chunks[i]["text"]) for i in ids])
    return sorted(zip(ids, map(float, scores)), key=lambda item: -item[1])


def mixed_search(question, policy):
    """Rerank, but the best two keyword and meaning matches always keep a place."""
    vector = vector_search(question, policy)
    keyword = keyword_search(question, policy)
    reranked = rerank_search(question, policy)

    results, used = [], set()

    def add(found):
        for i, score in found:
            if i not in used:
                used.add(i)
                results.append((i, score))

    for place in range(2):
        add(reranked[place:place + 1])
        add(keyword[place:place + 1])
        add(vector[place:place + 1])
    add(reranked)
    return results


MODES = {
    "vector": vector_search,
    "keyword": keyword_search,
    "hybrid": hybrid_search,
    "rerank": rerank_search,
    "mixed": mixed_search,
}


def search(question, policy, top_k=10, mode="mixed", rewritten=None):
    results = MODES[mode](question, policy)

    if rewritten:
        # Take turns between the person's own words and the policy words
        extra = MODES[mode](rewritten, policy)
        together, used = [], set()
        for pair in zip(results, extra):
            for i, score in pair:
                if i not in used:
                    used.add(i)
                    together.append((i, score))
        results = together

    return [{**chunks[i], "score": score} for i, score in results[:top_k]]


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit('Use it like this: python src\\search.py star_family_health_optima "your question"')

    mode = sys.argv[3] if len(sys.argv) == 4 else "mixed"
    for rank, r in enumerate(search(sys.argv[2], sys.argv[1], mode=mode), start=1):
        print(f"\n--- {rank}. page {r['page']} ({r['kind']}) score {r['score']:.2f} ---")
        print(r["text"][:500])