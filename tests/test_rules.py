from datetime import date
from app.rules import is_active_in_month, derive_effort, utilisation_matrix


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

def test_missing_end_date_means_ongoing():
    assert is_active_in_month(date(2026, 6, 25), None, date(2026, 6, 1)) is True
    assert is_active_in_month(date(2026, 6, 25), None, date(2030, 1, 1)) is True
    assert is_active_in_month(date(2026, 6, 25), None, date(2026, 5, 1)) is False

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


# --- utilisation_matrix() ---

def test_utilisation_single_assignment():
    assignments = [
        {"person": "Alice", "start_date": date(2026, 6, 1), "end_date": date(2026, 6, 30), "effort": 0.5},
    ]
    result = utilisation_matrix(assignments, [date(2026, 6, 1)])
    assert result["matrix"]["Alice"] == [50]

def test_utilisation_stacks_multiple_assignments():
    assignments = [
        {"person": "Alice", "start_date": date(2026, 6, 1), "end_date": date(2026, 6, 30), "effort": 0.5},
        {"person": "Alice", "start_date": date(2026, 6, 15), "end_date": date(2026, 7, 15), "effort": 0.7},
    ]
    result = utilisation_matrix(assignments, [date(2026, 6, 1)])
    assert result["matrix"]["Alice"] == [120]

def test_utilisation_excludes_inactive_month():
    assignments = [
        {"person": "Alice", "start_date": date(2026, 6, 1), "end_date": date(2026, 6, 30), "effort": 0.5},
    ]
    result = utilisation_matrix(assignments, [date(2026, 7, 1)])
    assert result["matrix"]["Alice"] == [0]
