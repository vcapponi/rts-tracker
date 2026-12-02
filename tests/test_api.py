import pytest
from fastapi.testclient import TestClient
from sqlmodel import create_engine

import app.db as db_module
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    test_engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(db_module, "engine", test_engine)
    with TestClient(app) as c:
        yield c


def _make(client, **overrides):
    body = {
        "person": "Alice",
        "account": "Acme Bank",
        "product": "Vault",
        "status": "Confirmed",
        "start_date": "2026-06-01",
        "end_date": "2026-06-30",
        "notes": "",
        "effort": 0.5,
    }
    body.update(overrides)
    return client.post("/api/assignments", json=body)


# --- Assignment CRUD ---

def test_create_assignment(client):
    r = _make(client)
    assert r.status_code == 201
    body = r.json()
    assert body["person"] == "Alice"
    assert body["status"] == "Confirmed"
    assert body["id"] is not None


def test_create_missing_required_field_rejected(client):
    r = _make(client, person="")
    assert r.status_code == 422


def test_create_invalid_status_rejected(client):
    r = _make(client, status="Bogus")
    assert r.status_code == 422


def test_create_end_before_start_rejected(client):
    r = _make(client, start_date="2026-06-30", end_date="2026-06-01")
    assert r.status_code == 422


def test_list_assignments(client):
    _make(client, person="Alice")
    _make(client, person="Bob")
    r = client.get("/api/assignments")
    assert r.status_code == 200
    people = {a["person"] for a in r.json()}
    assert people == {"Alice", "Bob"}


def test_update_assignment(client):
    created = _make(client).json()
    r = client.patch(f"/api/assignments/{created['id']}", json={"status": "Possible", "effort": 0.8})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "Possible"
    assert body["effort"] == 0.8
    assert body["updated_at"] != created["updated_at"]


def test_update_nonexistent_assignment_404(client):
    r = client.patch("/api/assignments/9999", json={"status": "Possible"})
    assert r.status_code == 404


def test_delete_assignment(client):
    created = _make(client).json()
    r = client.delete(f"/api/assignments/{created['id']}")
    assert r.status_code == 204
    assert client.get("/api/assignments").json() == []


def test_delete_nonexistent_assignment_404(client):
    r = client.delete("/api/assignments/9999")
    assert r.status_code == 404


# --- Person delete (cascades) ---

def test_delete_person_removes_all_their_assignments(client):
    _make(client, person="Alice", account="Acme Bank")
    _make(client, person="Alice", account="Other Client")
    _make(client, person="Bob")

    r = client.delete("/api/people/Alice")
    assert r.status_code == 204

    remaining = client.get("/api/assignments").json()
    assert {a["person"] for a in remaining} == {"Bob"}


def test_delete_nonexistent_person_404(client):
    r = client.delete("/api/people/Nobody")
    assert r.status_code == 404


# --- Views ---

def test_timeline_excludes_assignments_without_dates(client):
    _make(client, person="Alice", start_date="2026-06-01", end_date="2026-06-30")
    _make(client, person="Bob", start_date=None, end_date=None)

    r = client.get("/api/views/timeline")
    assert r.status_code == 200
    people = {a["person"] for a in r.json()}
    assert people == {"Alice"}


def test_timeline_includes_status_colour(client):
    _make(client, person="Alice", status="Confirmed")
    r = client.get("/api/views/timeline")
    assert r.json()[0]["colour"]["bg"] == "#00ca8e"


def test_capacity_view_reflects_created_assignment(client):
    _make(client, person="Alice", effort=0.5, start_date="2026-06-01", end_date="2026-06-30")
    r = client.get("/api/views/capacity?start=2026-06&months=1")
    assert r.status_code == 200
    body = r.json()
    assert body["people"] == ["Alice"]
    assert body["matrix"]["Alice"] == [50]


# --- Export ---

def test_export_xlsx_returns_workbook(client):
    _make(client)
    r = client.get("/api/export.xlsx")
    assert r.status_code == 200
    assert r.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert len(r.content) > 0


# --- Date handling ---

def test_update_rejects_end_before_start(client):
    a = _make(client).json()
    r = client.patch(f"/api/assignments/{a['id']}", json={"end_date": "2006-06-30"})
    assert r.status_code == 422
    assert client.get("/api/assignments").json()[0]["end_date"] == "2026-06-30"


def test_update_rejects_invalid_status(client):
    a = _make(client).json()
    assert client.patch(f"/api/assignments/{a['id']}", json={"status": "Maybe"}).status_code == 422


def test_ongoing_assignment_is_shown(client):
    _make(client, end_date=None)
    assert len(client.get("/api/views/timeline").json()) == 1
    r = client.get("/api/views/capacity?start=2026-06&months=3").json()
    assert r["matrix"]["Alice"] == [50, 50, 50]


# --- Browser caching ---

@pytest.mark.parametrize("path", ["/", "/static/app.js", "/static/styles.css", "/api/assignments"])
def test_browser_must_check_for_newer_version(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-cache"


# --- Validation ---

@pytest.mark.parametrize("bad", [
    {"start_date": "x"}, {"effort": "abc"}, {"effort": -3}, {"effort": 9}, {"person": "  "},
])
def test_bad_input_rejected(client, bad):
    assert _make(client, **bad).status_code == 422
    id = _make(client).json()["id"]
    assert client.patch(f"/api/assignments/{id}", json=bad).status_code == 422


@pytest.mark.parametrize("field", ["person", "status", "effort"])
def test_patch_rejects_null(client, field):
    id = _make(client).json()["id"]
    assert client.patch(f"/api/assignments/{id}", json={field: None}).status_code == 422


@pytest.mark.parametrize("query", ["start=", "start=2026-13", "months=0", "months=9999"])
def test_bad_capacity_query_rejected(client, query):
    assert client.get(f"/api/views/capacity?{query}").status_code == 422


def test_names_differing_only_in_case_or_spaces_are_one_person(client):
    _make(client)
    assert _make(client, person=" alice  ").json()["person"] == "Alice"


def test_other_websites_cannot_write(client):
    r = client.post("/api/people", json={"name": "X"}, headers={"origin": "http://evil.example"})
    assert r.status_code == 403
    r = client.post("/api/people", json={"name": "X"}, headers={"origin": "http://testserver"})
    assert r.status_code == 201


# --- Undo ---

def _undo_last(client):
    return client.post(f"/api/history/{client.get('/api/history').json()[0]['id']}/undo").status_code


def _without_times(client):
    return [{k: v for k, v in a.items() if not k.endswith("_at")}
            for a in client.get("/api/assignments").json()]


def test_undo_create_edit_and_delete(client):
    id = _make(client).json()["id"]
    original = _without_times(client)

    client.patch(f"/api/assignments/{id}", json={"account": "New", "end_date": None})
    assert _undo_last(client) == 204
    assert _without_times(client) == original

    r = client.delete(f"/api/assignments/{id}")
    assert client.post(f"/api/history/{r.headers['X-Change-Id']}/undo").status_code == 204
    assert _without_times(client) == original


def test_undo_create_removes_assignment_and_new_person(client):
    _make(client)
    assert _undo_last(client) == 204
    assert client.get("/api/assignments").json() == client.get("/api/people").json() == []
    assert _undo_last(client) == 409  # only once


def test_undo_person_delete_restores_everything(client):
    _make(client, person="A/B")
    _make(client, person="A/B", start_date=None, end_date=None)
    client.patch("/api/people/A%2FB", json={"weekly_hours": 20})
    client.post("/api/leave", json={"person": "A/B", "start_date": "2026-06-01", "end_date": "2026-06-02"})
    before = _without_times(client), client.get("/api/people").json()
    assert client.delete("/api/people/A%2FB").status_code == 204
    assert client.get("/api/people").json() == []
    assert _undo_last(client) == 204
    assert (_without_times(client), client.get("/api/people").json()) == before


def test_undo_refuses_to_overwrite_later_edit(client):
    id = _make(client).json()["id"]
    client.patch(f"/api/assignments/{id}", json={"account": "One"})
    first = client.get("/api/history").json()[0]["id"]
    client.patch(f"/api/assignments/{id}", json={"account": "Two"})
    assert client.post(f"/api/history/{first}/undo").status_code == 409
    assert client.get("/api/assignments").json()[0]["account"] == "Two"


def test_undo_delete_when_id_was_reused(client):
    id = _make(client).json()["id"]
    r = client.delete(f"/api/assignments/{id}")
    _make(client, account="Newer")
    assert client.post(f"/api/history/{r.headers['X-Change-Id']}/undo").status_code == 204
    assert {a["account"] for a in client.get("/api/assignments").json()} == {"Acme Bank", "Newer"}


# --- People, leave and planning ---

def test_duplicate_person_and_bad_hours_rejected(client):
    assert client.post("/api/people", json={"name": "Zoe"}).status_code == 201
    assert client.post("/api/people", json={"name": "zoe "}).status_code == 409
    assert client.patch("/api/people/Zoe", json={"weekly_hours": 0}).status_code == 422


def test_leave_dates_must_be_in_order(client):
    r = client.post("/api/leave", json={"person": "Z", "start_date": "2026-06-02", "end_date": "2026-06-01"})
    assert r.status_code == 422


def test_confirmed_only(client):
    _make(client, status="Possible")
    path = "/api/views/capacity?start=2026-06&months=1"
    assert client.get(path).json()["matrix"]["Alice"] == [50]
    assert client.get(path + "&confirmed_only=true").json()["matrix"]["Alice"] == [0]


def test_free_view(client):
    _make(client)
    (row,) = client.get("/api/views/free?start=2026-06-01&end=2026-06-30").json()
    assert row["average_free"] == 50
    assert client.get("/api/views/free?start=2026-06-30&end=2026-06-01").status_code == 422


# --- Import and backups ---

def test_import_preview_then_apply_then_undo(client, tmp_path):
    _make(client)
    content = client.get("/api/export.xlsx").content
    client.delete("/api/people/Alice")
    files = {"file": ("x.xlsx", content)}

    preview = client.post("/api/import/preview", files=files).json()
    assert len(preview["added"]) == 1
    assert client.get("/api/assignments").json() == []  # nothing saved yet

    data = {"fingerprint": preview["fingerprint"]}
    assert client.post("/api/import/apply", files=files, data=data).status_code == 200
    assert len(client.get("/api/assignments").json()) == 1
    assert list(tmp_path.glob("tracker.db.bak-*"))
    assert client.post("/api/import/apply", files=files, data=data).status_code == 409

    assert _undo_last(client) == 204
    assert client.get("/api/assignments").json() == []


def test_import_preview_rejects_other_files(client):
    assert client.post("/api/import/preview", files={"file": ("x.xlsx", b"nope")}).status_code == 422


def test_daily_backup_is_made_once_and_pruned(client, tmp_path):
    folder = tmp_path / "backups"
    folder.mkdir(exist_ok=True)
    for day in range(1, 21):
        (folder / f"tracker-2020-01-{day:02}.db").touch()
    assert db_module.backup_daily() is not None
    assert db_module.backup_daily() is None
    assert len(list(folder.glob("*.db"))) == db_module.DAILY_BACKUPS_KEPT
