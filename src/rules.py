"""Date and money rules. Plain Python: no search and no LLM, so it is easy to test."""
import calendar
import json
from datetime import date, timedelta
from pathlib import Path

FACTS = json.loads(
    (Path(__file__).parent.parent / "facts" / "policy_facts.json").read_text(encoding="utf-8")
)


def add_months(day, months):
    """31 January + 1 month = 28 or 29 February."""
    total = day.month - 1 + months
    year, month = day.year + total // 12, total % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def result(name, status, message, pages=()):
    """status is pass, fail, unclear or info (info is only about money)."""
    return {"name": name, "status": status, "message": message, "pages": list(pages)}


def show(day):
    return f"{day.day} {day:%b %Y}"


def rupees(amount):
    """100000 -> Rs 1,00,000"""
    text = str(int(amount))
    head, tail = text[:-3], text[-3:]
    parts = []
    while head:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return "Rs " + ",".join(parts + [tail])


def check_initial_wait(policy, start, admission, accident):
    rule = FACTS[policy]["initial_wait"]
    end = start + timedelta(days=rule["days"])
    name = f"First {rule['days']} days"
    if accident:
        return result(name, "pass", "This waiting period does not apply to accidents.", rule["pages"])
    if admission < end:
        return result(name, "fail", f"Illness is not covered until {show(end)}.", rule["pages"])
    return result(name, "pass", f"This waiting period ended on {show(end)}.", rule["pages"])


def check_pre_existing(policy, start, admission, pre_existing):
    """pre_existing is yes, no or not sure."""
    rule = FACTS[policy]["pre_existing_wait"]
    end = add_months(start, rule["months"])
    name = "Illness you had before the policy"
    note = " " + rule["note"] if "note" in rule else ""
    if pre_existing == "no":
        return result(name, "pass", "You said this is not an earlier illness.", rule["pages"])
    if admission >= end:
        return result(name, "pass", f"The {rule['months']} month wait ended on {show(end)}. It is covered "
                      "only if you declared the illness when buying and the insurer accepted it.", rule["pages"])
    if pre_existing == "yes":
        return result(name, "fail", f"The {rule['months']} month wait ends on {show(end)}.{note}", rule["pages"])
    return result(name, "unclear", f"If you had this illness before buying, the wait ends on {show(end)}.{note}",
                  rule["pages"])


def check_treatment_wait(months, start, admission, accident, accident_exempt, pages):
    end = add_months(start, months)
    name = "Waiting period for this treatment"
    if accident and accident_exempt:
        return result(name, "pass", f"The {months} month wait does not apply to accidents.", pages)
    if admission < end:
        return result(name, "fail", f"This treatment has a {months} month wait, which ends on {show(end)}.", pages)
    return result(name, "pass", f"The {months} month wait ended on {show(end)}.", pages)


def check_room_rent(policy, plan, sum_insured, room_rent):
    facts = FACTS[policy]["room_rent"]
    pages, name = facts["pages"], "Room rent"
    rule = next(
        (r for r in facts["plans"][plan] if r.get("from", 0) <= sum_insured <= r.get("to", float("inf"))), None
    )
    if rule is None:
        return result(name, "info", f"The policy has no room limit for a sum insured of {rupees(sum_insured)}. "
                      "Check the amount.", pages)
    if rule["type"] == "actuals":
        return result(name, "info", "Paid at actual cost, unless your policy schedule says otherwise.", pages)
    if rule["type"] == "category":
        return result(name, "info", f"You are covered for a {rule['category']}. Ask the hospital if your room is "
                      "in this category.", pages)

    limit = rule.get("maximum", float("inf"))
    if rule["type"] == "percent":
        limit = min(limit, sum_insured * rule["percent"] / 100)
    if room_rent <= limit:
        return result(name, "info", f"Your room is within the limit of {rupees(limit)} a day.", pages)
    return result(name, "info", f"The limit is {rupees(limit)} a day. You may pay {rupees(room_rent - limit)} a day "
                  "yourself, and other hospital charges may also be cut.", pages)


def check_co_payment(policy, entry_age):
    facts = FACTS[policy]["co_payment"]
    percent = max((r["percent"] for r in facts["rules"] if entry_age >= r["min_entry_age"]), default=0)
    note = " " + facts["note"] if "note" in facts else ""
    message = f"You pay {percent}% of the claim yourself." if percent else "No standard co-payment was found."
    return result("Your share of the bill", "info", message + note, facts["pages"])


def final_verdict(checks):
    statuses = [c["status"] for c in checks]
    if "fail" in statuses:
        return "Likely not covered"
    if "unclear" in statuses:
        return "Unclear"
    return "Likely covered"