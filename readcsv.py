import pandas as pd

df = pd.read_csv(
    "data/raw/attendance_day02.csv",
    dtype="string",
    keep_default_na=False,
)
print(df)
print(df.dtypes)
