
from pathlib import Path

from sqlalchemy import text
from db import make_engine
import pandas as pd


engine = make_engine()

# ① CSVファイルのパスを指定する
path=Path("../data/fixtures/attendance_day02.csv")

# ② CSVをDataFrameとして読み込む
df = pd.read_csv(path)

# ③ 取得元のファイル名を追加する
df["source_file"] = path.name

print(df)
print(type(path))
print(path.name)
print(path.exists())



with engine.begin() as conn:
    df.to_sql(
        name="attendance_import",
        schema="raw",
        con=conn,
        if_exists="append",
        index=False,
    )
