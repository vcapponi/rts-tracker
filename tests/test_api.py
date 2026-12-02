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
