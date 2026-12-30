import argparse
import hashlib
from datetime import date
from io import BytesIO
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from db import make_engine


ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ["student_code", "lecture_code", "attendance_date", "status"]
KEY = ["student_code", "lecture_code", "attendance_date"]

CLAIM_SQL = """
INSERT INTO raw.attendance_batches
    (source_file, sha256, row_count)
VALUES (:source_file, :sha256, :row_count)
ON CONFLICT (source_file) DO NOTHING
RETURNING source_file
"""

UPSERT_SQL = """
INSERT INTO core.attendance AS a
    (student_code, lecture_code, attendance_date, status)
SELECT student_code, lecture_code, attendance_date::DATE, status
FROM raw.attendance_import
WHERE source_file = :source_file
ON CONFLICT (student_code, lecture_code, attendance_date)
DO UPDATE SET status = EXCLUDED.status
WHERE a.status IS DISTINCT FROM EXCLUDED.status
RETURNING student_code, lecture_code, attendance_date, status
"""


def read_input(filename):
    # fixtures内のCSVファイル名のみ受け付ける
    if Path(filename).name != filename or not filename.endswith(".csv"):
        raise ValueError("CSVファイル名を指定してください")

    path = ROOT / "data" / "fixtures" / filename
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()

    # ハッシュを計算したバイト列そのものを読み込む
    df = pd.read_csv(
        BytesIO(payload), dtype="string", keep_default_na=False
    )

    # 今回は最低限の形式検証だけ行う
    if list(df.columns) != COLUMNS or df.empty:
        raise ValueError("ヘッダーまたは行数が不正です")

    if any(df[col].str.strip().eq("").any() for col in COLUMNS):
        raise ValueError("空欄があります")

    if not df["status"].isin(["present", "absent"]).all():
        raise ValueError("statusが不正です")

    for value in df["attendance_date"]:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("日付はYYYY-MM-DD形式としてください")

    if df.duplicated(subset=KEY).any():
        raise ValueError("CSV内に重複する出席キーがあります")

    return df, digest


def apply_batch(engine, df, filename, digest, fail=False):
    params = {
        "source_file": filename,
        "sha256": digest,
        "row_count": len(df),
    }

    # このブロックが一つのトランザクション
    with engine.begin() as conn:
        claimed = conn.execute(
            text(CLAIM_SQL), params
        ).scalar_one_or_none()

        if claimed is None:
            saved_digest = conn.execute(
                text("""
                    SELECT sha256 FROM raw.attendance_batches
                    WHERE source_file = :source_file
                """),
                params,
            ).scalar_one()

            if saved_digest != digest:
                raise ValueError("処理済みファイルと内容が異なります")

            return "SKIP: 処理済みのバッチです"

        # 台帳導入前などに同じファイルがrawへ直接投入された場合は停止
        already_exists = conn.execute(
            text("""
                SELECT EXISTS (
                    SELECT 1 FROM raw.attendance_import
                    WHERE source_file = :source_file
                )
            """),
            params,
        ).scalar_one()

        if already_exists:
            raise RuntimeError("台帳のない既存rawデータがあります")

        # 同じconnを使用することが重要
        df.assign(source_file=filename).to_sql(
            name="attendance_import",
            schema="raw",
            con=conn,
            if_exists="append",
            index=False,
        )

        changed = conn.execute(
            text(UPSERT_SQL), params
        ).fetchall()

        # 障害を再現するための演習専用オプション
        if fail:
            print(f"未確定: raw {len(df)}件、core変更 {len(changed)}件")
            raise RuntimeError("意図的な障害: COMMIT直前")

    # engine.begin()のブロックを抜け、正常にCOMMITされた後
    return f"COMMIT: raw {len(df)}件、core変更 {len(changed)}件"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("filename")
    parser.add_argument("--fail", action="store_true")
    args = parser.parse_args()

    df, digest = read_input(args.filename)
    engine = make_engine()

    try:
        result = apply_batch(
            engine, df, args.filename, digest, fail=args.fail
        )
        print(result)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
