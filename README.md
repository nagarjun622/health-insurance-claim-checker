# Health Insurance Claim Checker

Checks whether a hospital treatment is likely covered by an Indian health insurance policy, and shows the page the answer comes from.

**[Try the app](https://health-insurance-claim-checker.streamlit.app/)** (the first load can take 2 to 3 minutes)

| Enter the claim | See the answer, with page numbers |
|---|---|
| ![The form, filled in for hernia surgery](docs/screenshot.png) | ![The result: likely not covered, because of a 24 month wait](docs/result.png) |

## The problem

Health policies are long and full of conditions. A treatment can be covered in general but still be refused because of a waiting period, or paid only in part because of a room rent limit or co-payment. This app checks those rules before admission.

It gives one of three answers: **Likely covered**, **Likely not covered** or **Unclear**. It is guidance only. The insurer makes the decision.

## How it works

```mermaid
flowchart LR
    A[Policy PDFs] --> B[One rule per chunk]
    B --> C[Meaning + keyword search]
    C --> D[Reranker]
    D --> E[LLM finds the rule]
    E --> F[Python checks dates and money]
    F --> G[Answer with page number]
```

The main idea: **the LLM finds the rule, and Python applies it.**

- **Chunking:** Indian health policies share standard exclusion codes. `Excl02`, for example, is always the list of treatments with a waiting period. The exclusions are cut at these codes, so every chunk knows which rule it belongs to.
- **Search:** embeddings (`bge-small-en-v1.5`) and BM25, then a cross-encoder reranker.
- **Waiting periods:** once a treatment is found on a waiting period list, Python compares the dates. The LLM does not decide.
- **Room rent, co-payment and general waiting periods:** read from a [facts file](facts/policy_facts.json) that was checked by hand, with page numbers.
- **Safety rule:** the LLM saying "covered" is never enough to show "Likely covered".

## Results

| Test | Result |
|---|---|
| Claims: correct answer | **9/10** (first version: 6/10) |
| Claims: wrongly said "Likely covered" | **0** (first version: 3) |
| Fresh questions: correct rule in the top 10 | **5/8** |
| Fresh questions: fully correct answer | **6/10** |
| Questions used while building: correct rule in the top 10 | 20/20 |
| Unit tests for date, money and safety rules | 21 passing |

How to read these numbers:

- **The fresh questions are the fairest score.** They were written after the search was finished. The 20/20 is on questions I used to improve the search, so it is too optimistic.
- The 10 claims were also used to find and fix mistakes, so 9/10 is a score after fixes. The LLM can vary: an earlier run of a similar version scored 8/10.
- The fresh answers were scored before the last changes to chunking and were not scored again.
- The test sets are small. The questions were drafted with AI help and checked against the policy PDFs.

## What went wrong, and what I changed

1. **A real quote with a wrong answer.** The app said a hernia operation was covered and quoted the policy correctly. The list was on one page and its "excluded until 24 months" heading was on the page before. Chunks now carry their heading.
2. **A test that was too kind.** My search test counted the right page as correct, even when it was the wrong rule on that page. It now looks for the exact rule.
3. **A table read wrongly.** The PDF library misread merged cells and turned a Rs 12,000 limit into Rs 2,00,000. I now use the position of each cell on the page.
4. **Three dangerous answers.** The first claim test said "Likely covered" for three claims that were not covered. One later change to the prompt also flipped an answer to "covered". That decision is now made in code, with tests.
5. **An idea that did not help.** Rewriting questions in policy language found 24 of 28 rules, the same as without it, so I left it out.

## Known limits

- Only three policies, in the exact versions listed below.
- Everyday words can miss a rule. "Glasses" does not find "spectacles", for example.
- In "Ask a question", similar rules can be mixed up, such as returning a new policy (30 days) and cancelling one (7 days' notice).
- The app often says "Unclear" when no rule names the treatment. This is on purpose.
- It does not know your policy schedule, add-ons or past claims.

## Policies

| Policy | Insurer | UIN |
|---|---|---|
| Arogya Sanjeevani | Go Digit | GODHLIP24179V022324 |
| Family Health Optima | Star Health | SHAHLIP27046V102627 |
| my:Optima Secure | HDFC ERGO | HDFHLIP25041V062425 |

The policy text belongs to the insurers, so it is not published here. The online app reads it from an encrypted file.

This is a student project. It is not connected to any insurer.

## Run it yourself

You need Python 3.11 and a free [Groq](https://console.groq.com) API key.

```bash
git clone https://github.com/nagarjun622/health-insurance-claim-checker.git
cd health-insurance-claim-checker
python -m venv .venv
.venv\Scripts\activate          # Mac or Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
```

1. Create a `.env` file with `GROQ_API_KEY=your_key`.
2. Download the three policy wordings from the insurers' websites into `data/policies/`, named `arogya_sanjeevani.pdf`, `star_family_health_optima.pdf` and `hdfc_optima_secure.pdf`.
3. Build the data and start the app:

```bash
python src/make_chunks.py
python src/build_index.py
streamlit run app.py
```

Run the tests:

```bash
python -m pytest tests             # date, money and safety rules (no API key needed)
python src/evaluate.py             # search
python src/evaluate_claims.py      # claims (uses Groq)
```

## Built with

Python, PyMuPDF, sentence-transformers, rank-bm25, Groq (`gpt-oss-120b`), Streamlit and pytest.

## Author

Nagarjun Maharana