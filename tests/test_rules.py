import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from rules import (  # noqa: E402
    add_months, check_co_payment, check_initial_wait, check_pre_existing, check_room_rent,
    check_treatment_wait, final_verdict, rupees,
)

AROGYA, STAR, HDFC = "arogya_sanjeevani", "star_family_health_optima", "hdfc_optima_secure"
START = date(2025, 1, 1)


def test_add_months_at_end_of_month():
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_months(date(2024, 12, 15), 24) == date(2026, 12, 15)


def test_rupees_uses_indian_commas():
    assert rupees(500) == "Rs 500"
    assert rupees(2500000) == "Rs 25,00,000"


def test_first_30_days():
    assert check_initial_wait(AROGYA, START, date(2025, 1, 30), False)["status"] == "fail"
    assert check_initial_wait(AROGYA, START, date(2025, 1, 31), False)["status"] == "pass"
    assert check_initial_wait(AROGYA, START, date(2025, 1, 2), True)["status"] == "pass"


def test_treatment_wait_ends_on_the_right_day():
    assert check_treatment_wait(24, START, date(2026, 12, 31), False, True, [])["status"] == "fail"
    assert check_treatment_wait(24, START, date(2027, 1, 1), False, True, [])["status"] == "pass"


def test_accident_skips_the_wait_only_if_the_rule_says_so():
    day = date(2025, 6, 1)
    assert check_treatment_wait(24, START, day, True, True, [])["status"] == "pass"
    assert check_treatment_wait(24, START, day, True, False, [])["status"] == "fail"


def test_pre_existing():
    day = date(2026, 1, 1)
    assert check_pre_existing(STAR, START, day, "yes")["status"] == "fail"
    assert check_pre_existing(STAR, START, day, "not sure")["status"] == "unclear"
    assert check_pre_existing(STAR, START, day, "no")["status"] == "pass"
    assert check_pre_existing(STAR, START, date(2028, 1, 1), "yes")["status"] == "pass"


def test_room_rent_uses_the_lower_limit():
    assert "Rs 5,000 a day" in check_room_rent(AROGYA, "Standard", 300000, 8000)["message"]
    assert "Rs 3,000 a day yourself" in check_room_rent(AROGYA, "Standard", 300000, 8000)["message"]
    assert "Rs 2,000 a day" in check_room_rent(AROGYA, "Standard", 100000, 2500)["message"]


def test_star_room_table():
    assert "Rs 2,000 a day" in check_room_rent(STAR, "Standard", 200000, 3000)["message"]
    assert "Single Standard A/C Room" in check_room_rent(STAR, "Standard", 500000, 3000)["message"]
    assert "no room limit" in check_room_rent(STAR, "Standard", 250000, 3000)["message"]


def test_hdfc_plans():
    assert "actual cost" in check_room_rent(HDFC, "Optima Secure", 1000000, 9000)["message"]
    assert "Rs 10,000 a day" in check_room_rent(HDFC, "Optima Lite", 1000000, 9000)["message"]


def test_co_payment_by_entry_age():
    assert "5%" in check_co_payment(AROGYA, 30)["message"]
    assert "20%" in check_co_payment(STAR, 61)["message"]
    assert "No standard" in check_co_payment(STAR, 60)["message"]


def test_verdict():
    def checks(*statuses):
        return [{"status": s} for s in statuses]

    assert final_verdict(checks("pass", "unclear", "fail")) == "Likely not covered"
    assert final_verdict(checks("pass", "unclear", "info")) == "Unclear"
    assert final_verdict(checks("pass", "info")) == "Likely covered"