from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

engine = create_engine(f"sqlite:///{DATA_DIR}/tracker.db")


def init_db():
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


def get_session():
    with Session(engine) as session:
        yield session
