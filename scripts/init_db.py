"""Create the schema and (optionally) load demo data.

Usage (from the project root):

    python scripts/init_db.py                 # create tables + demo data (uses .env)
    python scripts/init_db.py --reset         # drop and recreate everything
    python scripts/init_db.py --no-seed       # schema only
    python scripts/init_db.py --url mysql+pymysql://root:pwd@127.0.0.1:3306/meeting_room

The MySQL DDL in sql/schema.sql remains the authoritative schema for DBAs;
this script is the developer/CI path and also works on SQLite.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialise the meeting room database")
    parser.add_argument("--url", help="SQLAlchemy database URL (overrides DATABASE_URL)")
    parser.add_argument("--reset", action="store_true", help="drop all tables before creating them")
    parser.add_argument("--no-seed", action="store_true", help="skip demo data")
    parser.add_argument("--print-sql", action="store_true", help="print the DDL that would be executed")
    args = parser.parse_args()

    if args.url:
        os.environ["DATABASE_URL"] = args.url
    if args.no_seed:
        os.environ["SEED_DEMO_DATA"] = "false"
    os.environ.setdefault("AUTO_CREATE_TABLES", "true")

    from app import models  # noqa: F401 - register models
    from app.database import Base, SessionLocal, active_database_url, get_engine
    from app.seed_data import seed

    engine = get_engine()
    print("target database : " + active_database_url())
    print("dialect         : " + engine.dialect.name)

    if args.reset:
        print("dropping existing tables ...")
        Base.metadata.drop_all(bind=engine)

    if args.print_sql:
        from sqlalchemy.schema import CreateTable

        for table in Base.metadata.sorted_tables:
            print(str(CreateTable(table).compile(engine)).strip() + ";")
        return 0

    Base.metadata.create_all(bind=engine)
    print("tables created  : " + ", ".join(sorted(Base.metadata.tables.keys())))

    if not args.no_seed:
        with SessionLocal() as db:
            result = seed(db)
        print("seed result     : " + str(result))
    else:
        print("seed            : skipped")

    if engine.dialect.name != "mysql":
        print("")
        print("提示：生产环境请使用 MySQL，并执行 sql/schema.sql 与 sql/seed.sql。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
