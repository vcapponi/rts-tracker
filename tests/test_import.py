from datetime import date
import pytest
from openpyxl import Workbook
from sqlmodel import Session, create_engine, select

import app.db as db_module
import app.import_excel as import_module
from app.models import Assignment, StatusEnum


def test_import_exported_format(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    test_engine = create_engine(f"sqlite:///{test_db}")
    monkeypatch.setattr(db_module, "engine", test_engine)

    wb = Workbook()
    ws = wb.active
    ws.title = "Tracker"
    ws.append(["Person", "Account", "Product", "Status", "Start Date", "End Date", "Notes", "Effort"])
    ws.append(["Alice Smith", "Acme Corp", "Vault", "Confirmed", "2026-06-01", "2026-06-30", "Lead architect", 0.8])
    ws.append(["Bob Jones", "Beta Bank", "Instana", "Possible", "2026-07-01", "2026-07-31", "", "50%"])
    ws.append(["", "Gamma LLC", "Turbonomic", "Active", "2026-08-01", "2026-08-31", "", 1.0])

    xlsx_path = tmp_path / "test_import.xlsx"
    wb.save(xlsx_path)

    import_module.import_xlsx(str(xlsx_path))

    with Session(test_engine) as session:
        assignments = session.exec(select(Assignment).order_by(Assignment.id)).all()
        assert len(assignments) == 3
        
        # Row 1
        assert assignments[0].person == "Alice Smith"
        assert assignments[0].account == "Acme Corp"
        assert assignments[0].product == "Vault"
        assert assignments[0].status == StatusEnum.Confirmed
        assert assignments[0].start_date == date(2026, 6, 1)
        assert assignments[0].end_date == date(2026, 6, 30)
        assert assignments[0].effort == 0.8

        # Row 2
        assert assignments[1].person == "Bob Jones"
        assert assignments[1].status == StatusEnum.Possible
        assert assignments[1].effort == 0.5

        # Row 3 (carry-down Bob Jones)
        assert assignments[2].person == "Bob Jones"
        assert assignments[2].account == "Gamma LLC"
        assert assignments[2].status == StatusEnum.Confirmed  # "Active" maps to Confirmed
        assert assignments[2].effort == 1.0


def test_import_legacy_format(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    test_engine = create_engine(f"sqlite:///{test_db}")
    monkeypatch.setattr(db_module, "engine", test_engine)

    wb = Workbook()
    ws = wb.active
    ws.title = "Tracker"
    # Row 1-3 empty or title
    ws.append(["Title of Sheet"])
    ws.append([])
    ws.append([])
    # Row 4 header
    ws.append(["Assignee", "Account", "SKU", "Status", "Start Date", "End Date", "Notes"])
    ws.append(["Charlie", "Delta Inc", "RSA 6M FT Vault", "Definite", "01/06/2026", "30/06/2026", ""])
    ws.append(["", "Echo Co", "RSE 3M PT Instana", "Probable", "01/07/2026", "31/07/2026", "2 days/week"])

    xlsx_path = tmp_path / "legacy.xlsx"
    wb.save(xlsx_path)

    import_module.import_xlsx(str(xlsx_path))

    with Session(test_engine) as session:
        assignments = session.exec(select(Assignment).order_by(Assignment.id)).all()
        assert len(assignments) == 2
        assert assignments[0].person == "Charlie"
        assert assignments[0].product == "Vault"
        assert assignments[0].status == StatusEnum.Confirmed
        assert assignments[0].effort == 1.0  # FT

        assert assignments[1].person == "Charlie"  # carry down
        assert assignments[1].product == "Instana"
        assert assignments[1].status == StatusEnum.Possible
        assert assignments[1].effort == 0.4  # 2 days/week = 2/5


def test_import_alternative_headers(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    test_engine = create_engine(f"sqlite:///{test_db}")
    monkeypatch.setattr(db_module, "engine", test_engine)

    wb = Workbook()
    ws = wb.active
    ws.append(["Resource", "Client", "Offering", "State", "Start", "End", "Comment", "Allocation"])
    ws.append(["Diana Prince", "Wayne Enterprises", "Turbonomic", "Committed", "2026-09-01", "2026-09-30", "Full time", "100%"])

    xlsx_path = tmp_path / "alt.xlsx"
    wb.save(xlsx_path)

    import_module.import_xlsx(str(xlsx_path))

    with Session(test_engine) as session:
        assignments = session.exec(select(Assignment)).all()
        assert len(assignments) == 1
        assert assignments[0].person == "Diana Prince"
        assert assignments[0].account == "Wayne Enterprises"
        assert assignments[0].product == "Turbonomic"
        assert assignments[0].status == StatusEnum.Confirmed
        assert assignments[0].effort == 1.0


def test_import_does_not_delete_existing_data(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    test_engine = create_engine(f"sqlite:///{test_db}")
    monkeypatch.setattr(db_module, "engine", test_engine)

    # Pre-populate database with an existing assignment
    db_module.init_db()
    with Session(test_engine) as session:
        session.add(
            Assignment(
                person="Existing User",
                account="Old Corp",
                product="Legacy App",
                status=StatusEnum.Confirmed,
                start_date=date(2026, 1, 1),
                end_date=date(2026, 12, 31),
                effort=1.0,
            )
        )
        session.commit()

    # Import new spreadsheet
    wb = Workbook()
    ws = wb.active
    ws.append(["Person", "Account", "Product", "Status", "Start Date", "End Date", "Notes", "Effort"])
    ws.append(["New User", "New Corp", "Vault", "Confirmed", "2026-06-01", "2026-06-30", "", 0.5])

    xlsx_path = tmp_path / "new_data.xlsx"
    wb.save(xlsx_path)

    import_module.import_xlsx(str(xlsx_path))

    with Session(test_engine) as session:
        assignments = session.exec(select(Assignment).order_by(Assignment.id)).all()
        assert len(assignments) == 2
        people = {a.person for a in assignments}
        assert people == {"Existing User", "New User"}


def test_import_rts_tracker_export_file(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    test_engine = create_engine(f"sqlite:///{test_db}")
    monkeypatch.setattr(db_module, "engine", test_engine)

    wb = Workbook()
    ws = wb.active
    ws.append(["Person", "Account", "Product", "Status", "Start Date", "End Date", "Notes", "Effort"])
    ws.append(["Test Person", "Example Bank", "Terraform", "In progress", "2026-03-02", "Present", "", 0.5])
    target_file = tmp_path / "rts_tracker_export.xlsx"
    wb.save(target_file)

    import_module.import_xlsx(str(target_file))

    with Session(test_engine) as session:
        assignments = session.exec(select(Assignment)).all()
        assert len(assignments) == 1
        people = {a.person for a in assignments}
        assert "Test Person" in people


HEADERS = ["Person", "Account", "Product", "Status", "Start Date", "End Date", "Notes", "Effort"]


@pytest.fixture()
def run_import(tmp_path, monkeypatch):
    """Import the given rows into a temporary database and return its contents."""
    test_engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(db_module, "engine", test_engine)

    def _run(*rows):
        wb = Workbook()
        wb.active.append(HEADERS)
        for row in rows:
            wb.active.append(row)
        path = tmp_path / "in.xlsx"
        wb.save(path)
        import_module.import_xlsx(str(path))
        with Session(test_engine) as session:
            return session.exec(select(Assignment).order_by(Assignment.id)).all()

    return _run


def _row(start, end, status="Confirmed", notes="n", effort=0.5):
    return ["Ann", "Acme", "Vault", status, start, end, notes, effort]


def test_reimport_changes_nothing(run_import):
    first = run_import(_row("2026-01-01", "2026-03-31"))
    second = run_import(_row("2026-01-01", "2026-03-31"))
    assert [a.updated_at for a in first] == [a.updated_at for a in second]


@pytest.mark.parametrize("start,end", [
    ("2026-01-01", "2026-06-30"),  # extended
    ("2026-02-01", "2026-03-31"),  # moved start
    ("2026-01-01", "Present"),     # now ongoing
])
def test_changed_dates_update_in_place(run_import, start, end):
    run_import(_row("2026-01-01", "2026-03-31"))
    result = run_import(_row(start, end))
    assert len(result) == 1
    assert result[0].start_date == date.fromisoformat(start)
    assert result[0].end_date == (None if end == "Present" else date.fromisoformat(end))


def test_later_renewal_is_added(run_import):
    run_import(_row("2026-01-01", "2026-03-31"))
    assert len(run_import(_row("2026-05-01", "2026-08-31"))) == 2


def test_ambiguous_overlap_is_added_not_overwritten(run_import):
    run_import(_row("2026-01-01", "2026-03-31"), _row("2026-02-01", "2026-04-30"))
    assert len(run_import(_row("2026-03-01", "2026-05-31"))) == 3


def test_blank_cells_keep_stored_values(run_import):
    run_import(_row("2026-01-01", "2026-03-31", notes="keep", effort=0.8))
    (a,) = run_import(_row("2026-01-01", None, status=None, notes=None, effort=None))
    assert a.end_date == date(2026, 3, 31)
    assert (a.status, a.notes, a.effort) == (StatusEnum.Confirmed, "keep", 0.8)


@pytest.mark.parametrize("text,expected", [
    ("Unconfirmed", "Possible"), ("Not confirmed", "Possible"), ("Inactive", "Possible"),
    ("Incomplete", "Possible"), ("Closed Lost", "Possible"), ("On hold", "Possible"),
    (None, "Possible"), ("Confirmed", "Confirmed"), ("In progress", "Confirmed"),
    ("Completed", "Confirmed"), ("Closed Won", "Confirmed"), ("Active", "Confirmed"),
])
def test_status_wording(text, expected):
    assert import_module._normalise_status(text).value == expected


@pytest.mark.parametrize("value,expected", [
    (0.5, 0.5), (1.5, 1.5), (2, 2.0), (50, 0.5), (150, 1.5), ("150%", 1.5), ("1.5%", 0.01),
    (-1, None), (900, None), ("lots", None), ("nan", None), (None, None), (0, 0.0),
])
def test_parse_effort(value, expected):
    assert import_module._parse_effort(value) == expected


def test_large_allocation_survives_export_and_reimport(run_import):
    (a,) = run_import(_row("2026-01-01", "2026-03-31", effort=1.5))
    (b,) = run_import(_row("2026-01-01", "2026-03-31", effort=a.effort))
    assert b.effort == 1.5


def test_person_spellings_are_merged(run_import):
    row = _row("2026-01-01", "2026-03-31")
    result = run_import(row, ["ann ", "Other", *row[2:]])
    assert {a.person for a in result} == {"Ann"}


def test_unreadable_values_are_reported(run_import, capsys):
    run_import(_row("soon", "2026-03-31", effort="lots"))
    out = capsys.readouterr().out
    assert "start date 'soon'" in out and "allocation 'lots'" in out
