import json
import sys
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from build_index import MODEL_NAME

# This model works better when a question starts with this sentence
QUESTION_START = "Represent this sentence for searching relevant passages: "

chunks = json.loads(Path("data/chunks.json").read_text(encoding="utf-8"))
vectors = np.load("data/vectors.npy")
if len(chunks) != len(vectors):
    sys.exit("Chunks and vectors do not match. Run: python src\\build_index.py")
model = SentenceTransformer(MODEL_NAME)


def search(question, policy, top_k=5):
    """Return the chunks of one policy that are closest in meaning to the question."""
    question_vector = model.encode(QUESTION_START + question, normalize_embeddings=True)
    scores = vectors @ question_vector

    results = []
    for i in np.argsort(-scores):
        if chunks[i]["policy"] == policy:
            results.append({**chunks[i], "score": float(scores[i])})
            if len(results) == top_k:
                break
    return results


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit('Use it like this: python src\\search.py star_family_health_optima "your question"')

    for rank, r in enumerate(search(sys.argv[2], sys.argv[1]), start=1):
        print(f"\n--- {rank}. page {r['page']} ({r['kind']}) score {r['score']:.2f} ---")
        print(r["text"][:500])