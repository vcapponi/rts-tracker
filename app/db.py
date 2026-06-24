from datetime import date
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine, select

DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

engine = create_engine(f"sqlite:///{DATA_DIR}/tracker.db")


def init_db():
    SQLModel.metadata.create_all(engine)


def migrate_db():
    """Apply incremental schema changes to existing databases."""
    from sqlalchemy import text
    from app.rules import extract_product
    with engine.connect() as conn:
        try:
            conn.execute(text("ALTER TABLE assignment ADD COLUMN product TEXT"))
            conn.commit()
        except Exception:
            pass  # column already exists
        rows = conn.execute(
            text("SELECT id, sku FROM assignment WHERE product IS NULL")
        ).fetchall()
        if rows:
            for row in rows:
                conn.execute(
                    text("UPDATE assignment SET product = :p WHERE id = :id"),
                    {"p": extract_product(row[1] or ''), "id": row[0]},
                )
            conn.commit()


def get_session():
    with Session(engine) as session:
        yield session


def seed_capacity():
    from app.models import Capacity, RoleEnum

    rsa_caps = [5, 5, 5, 6, 6, 6, 6]
    rse_caps = [5, 5, 6, 6, 6, 6, 6]

    months = [
        date(2026, 6, 1), date(2026, 7, 1), date(2026, 8, 1),
        date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1),
    ]

    with Session(engine) as session:
        for i, m in enumerate(months):
            for role_enum, caps in [(RoleEnum.RSA, rsa_caps), (RoleEnum.RSE, rse_caps)]:
                existing = session.exec(
                    select(Capacity).where(Capacity.role == role_enum).where(Capacity.month == m)
                ).first()
                if not existing:
                    session.add(Capacity(role=role_enum, month=m, max_capacity=caps[i]))
        session.commit()
