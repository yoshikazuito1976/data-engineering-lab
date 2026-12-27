import sys
from pathlib import Path

from db import make_engine
import pandas as pd


engine = make_engine()

ROOT = Path(__file__).resolve().parents[1]
print(f"ROOT:{ROOT}")



# ① CSVファイルのパスを指定する
#path=Path("../data/fixtures/attendance_day02.csv")

filename=sys.argv[1] if len(sys.argv) > 1 else "attendance_day02.csv"

path = ROOT / "data"/ "fixtures"/filename

print(f"path:{path}")


# ② CSVをDataFrameとして読み込む
df = pd.read_csv(path,dtype="string",keep_default_na=False)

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
