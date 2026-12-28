from dotenv import load_dotenv
from groq import Groq

load_dotenv()
REWRITE_MODEL = "openai/gpt-oss-20b"  # a small, fast model is enough here

INSTRUCTIONS = """A person is asking about their Indian health insurance policy in everyday words.
Write the formal words that an insurance policy would use for the same thing, so that
a search can find the right clause.
Reply with one line of 5 to 12 search words only. Do not answer the question.

Example: My leg broke when I slipped at home. Is it paid?
Reply: fracture accidental injury accident hospitalisation expenses covered"""


def rewrite(question):
    """Turn everyday words into policy words. Returns None if it fails."""
    try:
        reply = Groq().chat.completions.create(
            model=REWRITE_MODEL,
            temperature=0,
            reasoning_effort="low",
            max_completion_tokens=500,
            messages=[
                {"role": "system", "content": INSTRUCTIONS},
                {"role": "user", "content": question},
            ],
        )
        text = " ".join((reply.choices[0].message.content or "").split())
        return text[:300] or None
    except Exception as error:
        # The search still works with the original question
        print(f"Could not rewrite the question ({type(error).__name__})")
        return None