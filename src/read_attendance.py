import pandas as pd

from sqlalchemy import text
from db import make_engine

engine = make_engine()

sql = text("""
    SELECT *
    FROM raw.attendance_import
    WHERE status = :status
    ORDER BY import_id;
""")

try:
    with engine.connect() as conn:
        df = pd.read_sql_query(
            sql,
            con=conn,
            params={"status": "present"}
        )

    print(df)
    print(f"取得件数: {len(df)}")

finally:
    engine.dispose()
