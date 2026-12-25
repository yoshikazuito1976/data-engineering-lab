from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine

ROOT = Path(__file__).resolve().parents[1]


def make_engine():
    config = dotenv_values(ROOT / ".env")

    required = (
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DB",
    )
    if not all(config.get(key) for key in required):
        raise RuntimeError("Database configuration is missing")

    url = URL.create(
        drivername="postgresql+psycopg",
        username=config["POSTGRES_USER"],
        password=config["POSTGRES_PASSWORD"],
        host="127.0.0.1",
        port=15432,
        database=config["POSTGRES_DB"],
    )

    return create_engine(url)
