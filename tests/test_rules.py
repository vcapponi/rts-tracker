from datetime import date
from app.rules import is_active_in_month, derive_effort, availability, utilisation_matrix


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
    assert result["matrix"]["Alice"] == [88]  # 50 + 70 x 12/22 working days

def test_utilisation_excludes_inactive_month():
    assignments = [
        {"person": "Alice", "start_date": date(2026, 6, 1), "end_date": date(2026, 6, 30), "effort": 0.5},
    ]
    result = utilisation_matrix(assignments, [date(2026, 7, 1)])
    assert result["matrix"]["Alice"] == [0]


def _a(start, end, effort=1.0, person="P"):
    return {"person": person, "start_date": start, "end_date": end, "effort": effort}

JAN = date(2026, 1, 1)

def test_handover_is_not_overload():
    work = [_a(JAN, date(2026, 1, 15)), _a(date(2026, 1, 16), date(2026, 1, 31))]
    assert utilisation_matrix(work, [JAN])["matrix"]["P"] == [100]

def test_impossible_dates_count_as_nothing():
    work = [_a(date(2026, 1, 20), date(2026, 1, 10))]
    assert utilisation_matrix(work, [JAN])["matrix"]["P"] == [0]

def test_part_time_hours_set_capacity():
    work = [_a(JAN, None, 0.5)]
    assert utilisation_matrix(work, [JAN], {"P": 20})["matrix"]["P"] == [100]

def test_idle_person_and_leave_month():
    leave = [{"person": "P", "start_date": JAN, "end_date": date(2026, 1, 31)}]
    result = utilisation_matrix([], [JAN, date(2026, 2, 1)], {"P": 40}, leave)
    assert result["matrix"]["P"] == [None, 0]

def test_part_month_leave_does_not_change_the_average():
    leave = [{"person": "P", "start_date": JAN, "end_date": date(2026, 1, 9)}]
    assert utilisation_matrix([_a(JAN, None)], [JAN], {"P": 40}, leave)["matrix"]["P"] == [100]

def test_availability():
    leave = [{"person": "Q", "start_date": date(2026, 1, 5), "end_date": date(2026, 1, 5)}]
    work = [_a(JAN, date(2026, 1, 6), 1.0)]
    q, p = availability(work, {"P": 40, "Q": 40}, leave, date(2026, 1, 5), date(2026, 1, 9))
    assert (q["person"], q["average_free"], q["lowest_free"], q["leave_days"]) == ("Q", 80, 0, 1)
    assert (p["person"], p["average_free"], p["lowest_free"]) == ("P", 60, 0)
