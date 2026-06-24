from datetime import date
from app.rules import role, is_active_in_month, derive_effort


# --- role() ---

def test_role_rsa():
    assert role("RSA 6M PT Vault") == "RSA"

def test_role_rse():
    assert role("RSE 2M PT TFE") == "RSE"

def test_role_other():
    assert role("A&A Vault") == "Other"

def test_role_lowercase_input():
    assert role("rsa 3m ft") == "RSA"


# --- is_active_in_month() ---

def test_active_in_june():
    assert is_active_in_month(date(2026, 6, 25), date(2026, 7, 30), date(2026, 6, 1)) is True

def test_active_in_july():
    assert is_active_in_month(date(2026, 6, 25), date(2026, 7, 30), date(2026, 7, 1)) is True

def test_not_active_in_may():
    assert is_active_in_month(date(2026, 6, 25), date(2026, 7, 30), date(2026, 5, 1)) is False

def test_not_active_in_august():
    assert is_active_in_month(date(2026, 6, 25), date(2026, 7, 30), date(2026, 8, 1)) is False

def test_missing_start_date():
    assert is_active_in_month(None, date(2026, 7, 30), date(2026, 6, 1)) is False

def test_missing_end_date():
    assert is_active_in_month(date(2026, 6, 25), None, date(2026, 6, 1)) is False

def test_spans_full_month():
    assert is_active_in_month(date(2026, 5, 1), date(2026, 8, 31), date(2026, 6, 1)) is True

def test_ends_on_first_of_month():
    assert is_active_in_month(date(2026, 5, 1), date(2026, 6, 1), date(2026, 6, 1)) is True

def test_starts_on_last_of_month():
    assert is_active_in_month(date(2026, 6, 30), date(2026, 7, 31), date(2026, 6, 1)) is True


# --- derive_effort() ---

def test_effort_percentage_range():
    assert derive_effort("RSA T&M", "Estimated 10-20%") == 0.15

def test_effort_day_per_week():
    assert derive_effort("RSA 2M PT", "1 day/week") == 0.2

def test_effort_hours_per_week_compact():
    assert derive_effort("RSA 12M 2H Vault", "2hrs/wk") == 0.05

def test_effort_sku_ft():
    assert derive_effort("RSE 3M FT TFE", "") == 1.0

def test_effort_sku_pt():
    assert derive_effort("RSA 2M PT Vault", "") == 0.5

def test_effort_tilde_percent():
    assert derive_effort("RSA T&M", "~15%") == 0.15

def test_effort_days_per_month():
    result = derive_effort("RSA xM", "1 day/month")
    assert abs(result - round(1/21, 2)) < 0.001

def test_effort_hours_per_week_spaced():
    assert derive_effort("RSA xM", "2 hrs/week") == 0.05

def test_effort_hours_per_month():
    assert derive_effort("RSA xM", "8 hrs/month") == 0.05

def test_effort_default():
    assert derive_effort("A&A Vault", "") == 0.5
