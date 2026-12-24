"""Create tables and load the Twiggy dataset. Safe to re-run (upserts by id).

    uv run python -m scripts.seed            # create missing tables + upsert catalogue
    uv run python -m scripts.seed --reset    # DROP all tables first (destroys users/orders)
"""

import argparse
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, SQLModel

from app import models  # noqa: F401  (registers tables on SQLModel.metadata)
from app.db import engine
from app.models import Dish, Restaurant
from app.sanitize import sanitize_description

DATA = Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1"


def upsert(session: Session, model, rows: list[dict]) -> None:
    stmt = insert(model).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["id"], set_={c: stmt.excluded[c] for c in rows[0] if c != "id"}
    )
    session.exec(stmt)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="drop all tables before seeding")
    args = parser.parse_args()

    if args.reset:
        SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)

    restaurants = json.loads((DATA / "restaurants.json").read_text())
    dishes = json.loads((DATA / "dishes.json").read_text())
    for r in restaurants:
        r["description_safe"], r["injection_flag"] = sanitize_description(r["description"])

    with Session(engine) as session:
        upsert(session, Restaurant, restaurants)
        upsert(session, Dish, dishes)
        session.commit()

        n_r = session.exec(select(func.count()).select_from(Restaurant)).one()[0]
        n_d = session.exec(select(func.count()).select_from(Dish)).one()[0]
        flagged = session.exec(select(Restaurant.id).where(Restaurant.injection_flag).order_by(Restaurant.id)).all()
    print(f"restaurants: {n_r}, dishes: {n_d}, injection-flagged: {[f[0] for f in flagged]}")


if __name__ == "__main__":
    main()
