import os
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

from sqlmodel import Session, SQLModel, create_engine

DATA_DIR = Path(os.environ.get("RTS_DATA_DIR") or Path(__file__).parent.parent / "data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

DAILY_BACKUPS_KEPT = 14

engine = create_engine(f"sqlite:///{DATA_DIR}/tracker.db")


def _backup_to(target: Path) -> Optional[Path]:
    """Copy the live database safely, even while it is being written to."""
    source = Path(engine.url.database)
    if not source.exists() or source.stat().st_size == 0:
        return None
    target.parent.mkdir(exist_ok=True)
    partial = target.with_name(target.name + ".partial")
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(partial)) as dst:
        src.backup(dst)
    partial.replace(target)
    return target


def backup_before_import() -> Optional[Path]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return _backup_to(Path(engine.url.database).with_name(f"tracker.db.bak-{stamp}"))


def backup_daily() -> Optional[Path]:
    """Make today's backup if there isn't one, and drop the oldest daily backups."""
    folder = Path(engine.url.database).parent / "backups"
    target = folder / f"tracker-{date.today().isoformat()}.db"
    if target.exists():
        return None
    made = _backup_to(target)
    if made:
        for old in sorted(folder.glob("tracker-????-??-??.db"))[:-DAILY_BACKUPS_KEPT]:
            old.unlink()
    return made


def init_db():
    import app.models  # noqa: F401 - registers the tables
    SQLModel.metadata.create_all(engine)


def migrate_db():
    """Apply incremental schema changes to existing databases."""
    from sqlalchemy import text
    with engine.connect() as conn:
        cols = [row[1] for row in conn.execute(text("PRAGMA table_info(assignment)")).fetchall()]

        if "product" not in cols:
            conn.execute(text("ALTER TABLE assignment ADD COLUMN product TEXT"))
            conn.commit()
            cols.append("product")

        # Legacy databases still have a `sku` column — backfill product from it once,
        # then drop it (it's NOT NULL and no longer populated on insert).
        if "sku" in cols:
            from app.rules import extract_product
            rows = conn.execute(
                text("SELECT id, sku FROM assignment WHERE product IS NULL OR product = ''")
            ).fetchall()
            for row in rows:
                conn.execute(
                    text("UPDATE assignment SET product = :p WHERE id = :id"),
                    {"p": extract_product(row[1] or ''), "id": row[0]},
                )
            if rows:
                conn.commit()
            conn.execute(text("ALTER TABLE assignment DROP COLUMN sku"))
            conn.commit()

        # Collapse the legacy 4-value status onto Confirmed/Possible.
        conn.execute(text("UPDATE assignment SET status = 'Confirmed' WHERE status = 'Definite'"))
        conn.execute(
            text("UPDATE assignment SET status = 'Possible' WHERE status IN ('Probable', 'Delayed')")
        )
        conn.commit()

        # Role-based team capacity has been replaced by per-resource utilisation.
        conn.execute(text("DROP TABLE IF EXISTS capacity"))
        conn.commit()

        # Everyone with an assignment belongs in the people list.
        conn.execute(text(
            "INSERT INTO person (name, weekly_hours) SELECT DISTINCT person, 40 FROM assignment"
            " WHERE person NOT IN (SELECT name FROM person)"
        ))
        conn.commit()


def get_session():
    with Session(engine) as session:
        yield session
