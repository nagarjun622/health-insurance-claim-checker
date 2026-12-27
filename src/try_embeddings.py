from sentence_transformers import SentenceTransformer

model = SentenceTransformer("BAAI/bge-small-en-v1.5")

question = "How much hospital room rent is covered?"
sentences = [
    "Single Standard A/C Room for sum insured of 5 lakh and above",
    "Boarding and nursing expenses up to Rs 5,000 per day",
    "Cosmetic surgery is excluded from this policy",
    "The policy may be cancelled by giving written notice",
]

question_numbers = model.encode(question, normalize_embeddings=True)
sentence_numbers = model.encode(sentences, normalize_embeddings=True)

print(f"Each sentence became {len(question_numbers)} numbers\n")

scores = sentence_numbers @ question_numbers
for score, sentence in sorted(zip(scores, sentences), reverse=True):
    print(f"{score:.2f}  {sentence}")