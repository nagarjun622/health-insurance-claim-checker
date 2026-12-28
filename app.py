import os
import sys
from datetime import date
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))

st.set_page_config(page_title="Health Insurance Claim Checker", page_icon="🩺")

# On Streamlit Cloud the key is in "secrets". On your laptop it is in .env
try:
    if "GROQ_API_KEY" in st.secrets:
        os.environ["GROQ_API_KEY"] = st.secrets["GROQ_API_KEY"]
except FileNotFoundError:
    pass


@st.cache_resource(show_spinner="Loading the policies. The first time takes about a minute...")
def load():
    import answer
    import claim_check
    import rules
    return claim_check.check_claim, answer.answer, rules.FACTS


check_claim, answer_question, FACTS = load()

if not os.getenv("GROQ_API_KEY"):
    st.error("GROQ_API_KEY is missing. Add it to the .env file and restart the app.")
    st.stop()


# Keep results for an hour, so the same check does not use another Groq call
@st.cache_data(ttl=3600, show_spinner=False)
def cached_claim(**details):
    return check_claim(**details)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_answer(question, policy):
    return answer_question(question, policy)


def run(task, **details):
    """Run a check, and show a simple message if Groq has a problem."""
    try:
        with st.spinner("Reading the policy..."):
            return task(**details)
    except ValueError as error:
        st.error(str(error))
    except Exception as error:
        print(f"{type(error).__name__}: {error}")
        if type(error).__name__ == "RateLimitError":
            st.error("The free daily or per-minute limit is used up. Wait a minute and try again.")
        else:
            st.error("Something went wrong while checking. Please try again in a minute.")
    return None


def page_text(pages):
    if not pages:
        return ""
    return f"PDF page {', '.join(map(str, pages))}"


def without_notes(text):
    """Remove the helper lines that were added to a chunk for the search."""
    lines = text.split("\n")
    while len(lines) > 1 and lines[0].startswith(("(This may continue", "(From page")):
        lines.pop(0)
    return "\n".join(lines)


def show_sources(sources):
    seen = set()
    for source in sources:
        text = without_notes(source["text"])
        if text in seen:
            continue
        seen.add(text)
        with st.expander(f"Policy text, PDF page {source['page']}"):
            if source["kind"] == "table":
                st.markdown(text)
            else:
                st.text(text)


ICONS = {"pass": "✅", "fail": "❌", "unclear": "❓", "info": "💰"}

st.title("Health Insurance Claim Checker")
st.write("Check what your policy says before you go to hospital, with the page it comes from.")
st.info("This is guidance, not a claim decision. Only your insurer can decide. "
        "Do not enter names, policy numbers or medical records. What you type is sent to an AI service (Groq).")

policy = st.selectbox("Your policy", list(FACTS), format_func=lambda key: FACTS[key]["name"])
st.caption(f"Policy version (UIN): {FACTS[policy]['uin']}. Check that yours has the same UIN.")

claim_tab, question_tab = st.tabs(["Check a treatment", "Ask a question"])

with claim_tab:
    with st.form("claim"):
        treatment = st.text_input("Treatment or illness", placeholder="Example: hernia surgery", max_chars=200)
        left, right = st.columns(2)
        with left:
            start = st.date_input("When did the policy first start?", value=None, format="DD/MM/YYYY",
                                  min_value=date(1990, 1, 1), max_value=date.today(),
                                  help="The first start date, if you renewed every year without a break.")
            lakh = st.number_input("Sum insured (in lakh)", min_value=0.5, max_value=200.0, value=5.0, step=0.5)
            entry_age = st.number_input("Patient's age when first joining", min_value=0, max_value=110, value=30)
        with right:
            admission = st.date_input("Hospital admission date", value=date.today(), format="DD/MM/YYYY")
            room_rent = st.number_input("Room rent per day (Rs)", min_value=0, max_value=200000, value=5000, step=500)
            plans = list(FACTS[policy]["room_rent"]["plans"])
            plan = st.selectbox("Plan", plans, disabled=len(plans) == 1)
        accident = st.radio("Is it because of an accident?", ["No", "Yes"], horizontal=True) == "Yes"
        pre_existing = st.radio("Did the patient have this illness before buying the policy?",
                                ["No", "Yes", "Not sure"], index=2, horizontal=True).lower()
        submitted = st.form_submit_button("Check my policy", type="primary")

    if submitted:
        if not treatment.strip() or start is None:
            st.warning("Enter the treatment and the policy start date.")
        else:
            report = run(cached_claim, policy=policy, treatment=treatment.strip(), start=start,
                         admission=admission, sum_insured=int(lakh * 100000), room_rent=int(room_rent),
                         entry_age=int(entry_age), pre_existing=pre_existing, accident=accident, plan=plan)
            if report:
                box = {"Likely covered": st.success, "Likely not covered": st.error}.get(report["verdict"], st.warning)
                box(f"### {report['verdict']}")
                for check in report["checks"]:
                    st.markdown(f"{ICONS[check['status']]} **{check['name']}**")
                    st.write(check["message"])
                    if check["pages"]:
                        st.caption(page_text(check["pages"]))
                show_sources(report["sources"])

                st.subheader("Ask your insurer before admission")
                st.markdown("- Is this treatment covered under my policy today?\n"
                            "- Is this hospital cashless for my policy?\n"
                            "- Is my room within my limit?\n"
                            "- How much of the bill will I pay myself?")

with question_tab:
    with st.form("question"):
        question = st.text_input("Your question", max_chars=300,
                                 placeholder="Example: How long after discharge are my medicines covered?")
        asked = st.form_submit_button("Ask", type="primary")

    if asked:
        if not question.strip():
            st.warning("Enter a question.")
        else:
            reply = run(cached_answer, question=question.strip(), policy=policy)
            if reply and not reply["found"]:
                st.warning("The policy text I found does not answer this. Ask your insurer.")
            elif reply:
                st.write(reply["answer"])
                st.caption(page_text(reply["pages"]))
                show_sources(reply["used"])