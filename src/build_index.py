import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

MODEL_NAME = "BAAI/bge-small-en-v1.5"


def main():
    chunks = json.loads(Path("data/chunks.json").read_text(encoding="utf-8"))
    texts = [c["text"] for c in chunks]
    model = SentenceTransformer(MODEL_NAME)

    # The model ignores anything after its limit, so count chunks that are too long
    limit = model.max_seq_length
    too_long = [
        c for c in chunks
        if len(model.tokenizer(c["text"], truncation=False, verbose=False)["input_ids"]) > limit
    ]
    print(f"{len(too_long)} chunks are too long for the model (limit {limit} tokens)")
    for c in too_long:
        print(f"  {c['policy']} page {c['page']} ({c['kind']})")

    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
    np.save("data/vectors.npy", vectors)
    print(f"Saved {vectors.shape[0]} vectors with {vectors.shape[1]} numbers each")


if __name__ == "__main__":
    main()