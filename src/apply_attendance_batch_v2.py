import argparse
import csv
import hashlib
from io import StringIO

import pandas as pd
from sqlalchemy import text

from db import make_engine
from apply_attendance_batch import CLAIM_SQL, COLUMNS, ROOT
from clean_attendance import clean_rows


UPSERT_SQL = """
INSERT INTO core.attendance AS a
    (student_code, lecture_code, attendance_date, status)
SELECT s.student_code, s.lecture_code, s.attendance_date, s.status
FROM staging.attendance_clean AS s
JOIN raw.attendance_import AS r
    ON s.import_id = r.import_id
WHERE r.source_file = :source_file
  AND s.decision = 'ready'
ON CONFLICT (student_code, lecture_code, attendance_date)
DO UPDATE SET status = EXCLUDED.status
WHERE a.status IS DISTINCT FROM EXCLUDED.status
RETURNING student_code, lecture_code, attendance_date, status
"""


def read_input(filename):
    from pathlib import Path
    if Path(filename).name != filename or not filename.endswith(".csv"):
        raise ValueError("CSVファイル名を指定してください")

    payload = (ROOT / "data" / "fixtures" / filename).read_bytes()
    digest = hashlib.sha256(payload).hexdigest()

    # CSVの列数・構造を検証し、空欄も文字列として保持する
    rows = list(csv.reader(
        StringIO(payload.decode("utf-8-sig"), newline=""),
        strict=True,
    ))
    if not rows or rows[0] != COLUMNS or len(rows) == 1:
        raise ValueError("ヘッダーまたは行数が不正です")
    if any(len(row) != len(COLUMNS) for row in rows[1:]):
        raise ValueError("CSV内の列数が不正です")

    return pd.DataFrame(rows[1:], columns=COLUMNS), digest


def apply_batch(engine, df, filename, digest, fail=False):
    params = {
        "source_file": filename,
        "sha256": digest,
        "row_count": len(df),
    }

    with engine.begin() as conn:
        # 第5章と同じバッチ台帳の仕組み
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

        # 1. rawに元の文字列を保存
        df.assign(source_file=filename).to_sql(
            name="attendance_import",
            schema="raw",
            con=conn,
            if_exists="append",
            index=False,
        )

        # 2. 同じトランザクションでrawを読み出す
        raw = pd.read_sql(
            text("""
                SELECT import_id, student_code, lecture_code,
                       attendance_date, status
                FROM raw.attendance_import
                WHERE source_file = :source_file
                ORDER BY import_id
            """),
            conn,
            params={"source_file": filename},
        )

        # 3. マスターを参照して、クレンジング・名寄せ
        student_codes = set(conn.execute(
            text("SELECT student_code FROM core.students")
        ).scalars())

        session_keys = set(tuple(row) for row in conn.execute(
            text("""
                SELECT lecture_code, attendance_date
                FROM core.lecture_sessions
            """)
        ))

        stage = clean_rows(raw, student_codes, session_keys)

        # 4. 採用・重複・拒否の判定を全行保存
        stage.to_sql(
            name="attendance_clean",
            schema="staging",
            con=conn,
            if_exists="append",
            index=False,
        )

        # 5. readyだけをcoreへ反映
        changed = conn.execute(
            text(UPSERT_SQL), params
        ).fetchall()
        counts = stage["decision"].value_counts()

        if fail:
            raise RuntimeError("意図的な障害: COMMIT直前")

    # COMMIT後に結果を表示する
    return (
        f"COMMIT: raw {len(raw)}件、staging {len(stage)}件、"
        f"ready {counts.get('ready', 0)}件、"
        f"duplicate {counts.get('duplicate', 0)}件、"
        f"rejected {counts.get('rejected', 0)}件、"
        f"core変更 {len(changed)}件"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("filename")
    parser.add_argument("--fail", action="store_true")
    args = parser.parse_args()

    df, digest = read_input(args.filename)
    engine = make_engine()
    try:
        print(apply_batch(
            engine, df, args.filename, digest, args.fail
        ))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
