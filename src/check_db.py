from sqlalchemy import text
from db import make_engine

engine = make_engine()

try:
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT
                current_database() AS database_name,
                current_user AS user_name
        """))
        print(dict(result.mappings().one()))
finally:
    engine.dispose()
