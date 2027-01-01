# 第6章｜データクレンジングと名寄せ

## 1. 今回の目的

第5章では、rawへの取り込みとcoreへのUPSERTを一つのトランザクションにまとめ、障害時のロールバックと冪等性を実現した。

今回は、整ったCSVだけではなく、表記揺れ・欠損・不正な日付・重複・矛盾を含むCSVを取り扱う。これまで空だったstaging層を利用し、**機械的に補正できるデータと、人間による判断が必要なデータを区別する**。

- 想定時間：90〜120分（まずは全体像を理解し、コードの定着は二巡目以降）
- 前提：第5章完了。core.attendanceは6件、S001の出席時間は180分、S002は300分。
- 使用するデータは完全に架空のものに限る。
- 第5章までのファイル・rawデータは変更しない。

| 到達段階 | 達成の証拠 |
| --- | --- |
| 最低 | 表記揺れ・名寄せ・重複と矛盾の違いを説明できる。 |
| 標準 | rawからstagingを経由し、妥当な行だけをcoreへ反映できる。 |
| 発展 | 判定ルールの根拠、取り込みと品質保証の違い、未解決データの扱いを説明できる。 |

Issue #1の学習フロー：理解 → トレース → 予測 → 実践 → 検証 → 想起 → 記録。

## 2. 実行前の問い

1. 「S001」「 s001 」「Ｓ００１」は同じ学生だと判断してよいか。
2. 「S-002」と「S002」の対応関係を誰が決めるべきか。
3. 同じ学生・実施回にpresentとabsentが含まれていたら、どちらを採用するか。
4. 日付が不正な行は削除するべきか、それとも残すべきか。
5. 正常な行だけを登録する仕組みと、ファイル全体を拒否する仕組みの違いは何か。

最初に自分の予想をメモする。

## 3. クレンジング・正規化・名寄せの違い

| 処理 | 目的 | 今回の例 |
| --- | --- | --- |
| クレンジング | データを扱える状態に整える | 空白の除去、不正日付の検出 |
| 表記の正規化 | 表記を所定の形式にそろえる | 全角英数字→半角、大文字・小文字の統一 |
| 名寄せ（Entity Resolution） | 別の表記・識別子で表される同一実体を対応付ける | S-002→S002 |
| 重複排除 | 同じ業務上の事実を複数件として扱わない | 同じ出席キーとstatusの重複を除く |
| データ品質検証 | データが定めた条件を満たすか確認する | マスターにない学生や授業を拒否する |

文字列を整えることと、同一人物・同一設備であることを証明することは別の問題である。

今回は、マスターと事前に確認済みの対応辞書を利用する決定的（ルールベース）な名寄せを扱う。似た氏名やコードを自動で同一と推定する曖昧一致は扱わない。

## 4. データフローの設計

```mermaid
flowchart TD
    A[CSV] --> B[raw: 元の文字列を保持]
    B --> C[staging: 正規化・辞書・マスター照合]
    C --> D{判定}
    D -->|ready| E[core: UPSERT]
    D -->|duplicate| F[staging: 重複として記録]
    D -->|rejected| G[staging: 理由を記録し確認待ち]
    E --> H[mart: 集計・BI 将来]
```

今回のstagingは、rawの1行に対して判定結果を1行保持する方式を採用する。

| スキーマ | 今回の役割 |
| --- | --- |
| raw | CSVから読み取った元の文字列・取得元・取り込みID |
| staging | 整形後の値・採用可否・不採用理由 |
| core | 業務上利用可能な出席記録 |
| mart | 分析・可視化用のデータ（後の章） |

stagingは一般に一時的な作業領域として実装する方法もある。今回は、どのraw行をどの理由で採用・拒否したか追えるようにテーブルに判定結果を残す。

### 今回の業務ルール（演習上の仮定）

- コードは大文字英数字を正規形とし、前後空白・全角英数字を整える。
- S-002、L-001は確認済みの別名とする。ハイフンを無条件に削除しない。
- 日付はYYYY-MM-DD、YYYY/MM/DDの2形式を受け付ける。
- 出席・欠席の表記を辞書でpresent・absentへ変換する。
- 学生・授業実施回はcoreのマスターに存在すること。
- 正規化後の業務キー（学生コード・授業コード・実施日）とstatusが一致する正常候補は1件だけ採用する。
- 同じ業務キーの正常候補に異なるstatusが存在する場合は全件を保留（rejected）とし、coreを更新しない。
- 形式が不正な行はrejectedとして保持し、正常候補の比較対象から外す。
- day06はday05の後に届いた正式な訂正を含むものと仮定する。別バッチ間の更新順序は今回も自動では保証しない。

不採用行があっても、その他の正常行は登録する部分受入方式を採用する。ファイル全体が一つの正式な帳票として完全でなければならない場合は、全体を保留する設計も必要になる。

## 5. 環境と初期状態の確認

```bash
cd ~/data-engineering-lab
docker compose up -d --wait
source .venv/bin/activate
docker compose exec db psql -U etl_user -d etl_lab
```

```sql
\dt raw.*
\dt staging.*
\dt core.*

SELECT * FROM core.attendance
ORDER BY student_code, attendance_date, lecture_code;

SELECT * FROM core.lecture_sessions
ORDER BY attendance_date, lecture_code;

SELECT COUNT(*) FROM raw.attendance_import
WHERE source_file = 'attendance_day06.csv';
```

第5章終了時点のcoreは次の6件。day06のrawは0件であること。

| student_code | lecture_code | attendance_date | status |
| --- | --- | --- | --- |
| S001 | L001 | 2027-01-05 | present |
| S001 | L002 | 2027-01-05 | absent |
| S001 | L001 | 2027-01-06 | present |
| S002 | L001 | 2027-01-05 | present |
| S002 | L002 | 2027-01-05 | present |
| S002 | L001 | 2027-01-06 | present |

すでにday06を投入していた場合は削除せず、処理からどこまで進めたか確認する。

psqlを `\q` で抜ける。

## 6. 汚れたデータを準備する

`data/fixtures/attendance_day06.csv` を作成する。引用符内の空白と全角文字も演習の一部なので、そのまま保存する。

```csv
student_code,lecture_code,attendance_date,status
" s001 "," l002 ",2027/01/05,出席
Ｓ００１,L002,2027-01-05," PRESENT "
S-002,L-001,2027-01-06,欠席
S999,L001,2027-01-05,present
S001,L999,2027-01-05,present
S001,L001,2027-02-30,present
S002,L002,2027-01-05,late
S001,L001,2027-01-05,present
S001,L001,2027-01-05,absent
,L001,2027-01-06,present
S002,L002,2027-01-05,出席
```

まず11行を目視し、各行をready / duplicate / rejectedのどれにするか予測する。

今回のファイルは、第5章の `apply_attendance_batch.py` では処理できない。厳格な入力チェックによって空欄や不正なstatusなどが拒否されるためである。旧スクリプトやload_attendance.pyでday06を取り込まず、後述のv2を使う。

## 7. stagingテーブルを作成する

`sql/009_create_staging_attendance.sql` を新規作成する。

```sql
CREATE TABLE IF NOT EXISTS staging.attendance_clean (
    import_id BIGINT PRIMARY KEY
        REFERENCES raw.attendance_import (import_id),
    student_code TEXT,
    lecture_code TEXT,
    attendance_date DATE,
    status TEXT CHECK (status IN ('present', 'absent')),
    decision TEXT NOT NULL
        CHECK (decision IN ('ready', 'duplicate', 'rejected')),
    reason TEXT,
    CHECK (
        (decision = 'ready' AND reason IS NULL
            AND student_code IS NOT NULL
            AND lecture_code IS NOT NULL
            AND attendance_date IS NOT NULL
            AND status IS NOT NULL)
        OR
        (decision IN ('duplicate', 'rejected') AND reason IS NOT NULL)
    )
);
```

- import_id：rawの1行を特定する。同じIDを複数回登録できない。
- student_code等：整形後の値。変換できない項目はNULLにできる。
- decision：ready（採用候補）、duplicate（重複）、rejected（確認待ち）。
- reason：不採用理由。正常行ではNULL。

stagingには不正な参照先や不正値を検出した記録も残すため、学生・授業の外部キーは付けていない。最終的なcoreでは外部キーを維持する。

```bash
docker compose exec -T db psql -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 --single-transaction -f - \
  < sql/009_create_staging_attendance.sql

docker compose exec db psql -U etl_user -d etl_lab \
  -c '\d staging.attendance_clean'
```

## 8. Pythonでクレンジングと名寄せを実装する

まず、DB接続を行わず、与えられたDataFrameを変換する関数を作る。処理と入出力を分けると、第7章でpytestによるテストがしやすくなる。

`src/clean_attendance.py` を作成する。

```python
from datetime import date
import unicodedata

import pandas as pd


KEY = ["student_code", "lecture_code", "attendance_date"]

# 業務側で同一と確認済みの別名だけを登録する
STUDENT_ALIASES = {"S-002": "S002"}
LECTURE_ALIASES = {"L-001": "L001"}
STATUS_MAP = {
    "present": "present",
    "absent": "absent",
    "出席": "present",
    "欠席": "absent",
}


def normalize(value):
    # rawは文字列をNOT NULLで保持する
    return unicodedata.normalize("NFKC", value).strip()


def normalize_code(value, aliases):
    code = normalize(value).upper()
    return aliases.get(code, code)


def parse_date(value):
    candidate = normalize(value).replace("/", "-")
    try:
        parsed = date.fromisoformat(candidate)
    except ValueError:
        return None
    # YYYY-MM-DDのみを正規形として許容
    return parsed if parsed.isoformat() == candidate else None


def clean_rows(raw, student_codes, session_keys):
    records = []

    # rawをimport_id順に処理して重複時の採用順を明確にする
    for row in raw.sort_values("import_id").itertuples(index=False):
        student = normalize_code(row.student_code, STUDENT_ALIASES)
        lecture = normalize_code(row.lecture_code, LECTURE_ALIASES)
        day = parse_date(row.attendance_date)
        status = STATUS_MAP.get(normalize(row.status).lower())

        # 最初に検出した不採用理由を記録する
        reason = None
        if not student or not lecture:
            reason = "missing_code"
        elif day is None:
            reason = "invalid_date"
        elif status is None:
            reason = "unknown_status"
        elif student not in student_codes:
            reason = "unknown_student"
        elif (lecture, day) not in session_keys:
            reason = "unknown_session"

        records.append({
            "import_id": row.import_id,
            "student_code": student or None,
            "lecture_code": lecture or None,
            "attendance_date": day,
            "status": status,
            "decision": "rejected" if reason else "ready",
            "reason": reason,
        })

    stage = pd.DataFrame(records)

    # 行単位の検証に合格した候補だけを業務キー別に比較する
    candidates = stage.loc[stage["decision"].eq("ready")]
    for _, group in candidates.groupby(KEY, sort=False):
        if group["status"].nunique() > 1:
            # 同じキーで出席・欠席が競合する場合、全候補を保留
            stage.loc[group.index, "decision"] = "rejected"
            stage.loc[group.index, "reason"] = "conflicting_status"
        elif len(group) > 1:
            # 同じ事実は最初の1件だけを採用する
            duplicates = group.index[1:]
            stage.loc[duplicates, "decision"] = "duplicate"
            stage.loc[duplicates, "reason"] = "duplicate_same_fact"

    return stage
```

### トレースのポイント

| コード | 意味 |
| --- | --- |
| NFKC | 全角英数字等の互換文字を正規化する |
| strip / upper / lower | 空白・大小文字を統一する |
| aliases.get(code, code) | 確認済み辞書にあれば置換し、なければ元の正規化コードを使う |
| date.fromisoformat | 実在する日付に変換する。2月30日等は失敗する |
| student_codes / session_keys | マスターに存在するかを集合による照合で確認する |
| groupby(KEY) | 業務キーが一致する行をまとめる |
| nunique() | グループ内のstatusの種類数を調べる |

名寄せ辞書の運用では、誰が対応関係を承認するか、履歴・版をどう管理するかも必要になる。今回はコード内の小さな辞書で始めるが、将来はマッピングテーブルにする方法もある。

また、NFKCは英数字以外の文字も変換しうる。コードの仕様や業務上の意味に応じて、正規化を適用する対象を限定する必要がある。

## 9. 第5章のパイプラインにstagingを組み込む

旧版はそのまま残し、`src/apply_attendance_batch_v2.py` を新規作成する。

今回の変更点：

- 読み込み時にはCSV構造だけを厳密に確認する。空欄や不正な日付などの行レベルの問題はrawへ保持する。
- rawへ取り込んだ行をimport_id付きで読み出してクレンジングする。
- 判定結果をstagingへ保存し、readyの行だけをcoreへ反映する。
- 第5章のファイル名・ハッシュ・台帳・同一トランザクションの仕組みを再利用する。

```python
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
```

今回も、全てのDB操作に同じconnを使用する。途中でSQLエラーや例外が発生した場合は、今回の台帳、raw、staging、coreの更新を一括してロールバックする。

ただし、行単位の業務上の不採用（rejected）は想定された処理結果であり、例外とは区別する。

台帳のrow_countは入力行数である。台帳に1行あることは全件がcoreへ反映されたという意味ではない。今後、採用件数・拒否件数・処理状態等も台帳で管理する方法を検討する。

## 10. 実践と検証

### A. 実行前の予測

11行のうち、何行が採用され、何行が重複または拒否されるか予測する。coreの件数と出席時間の変化も計算する。

### B. 障害テスト（発展・正常実行より前に行う）

```bash
python src/apply_attendance_batch_v2.py attendance_day06.csv --fail
```

意図的なエラー終了後、次の確認SQLでday06のraw・staging・台帳が0件、coreが6件であることを確認する。その後、通常の実行へ進む。

### C. 正常実行

```bash
python src/apply_attendance_batch_v2.py attendance_day06.csv
```

期待する表示：

```text
COMMIT: raw 11件、staging 11件、ready 3件、duplicate 1件、rejected 7件、core変更 2件
```

### D. SQLでデータの流れを確認する

```bash
docker compose exec db psql -U etl_user -d etl_lab
```

```sql
SELECT 'raw_day06' AS target, COUNT(*) AS row_count
FROM raw.attendance_import
WHERE source_file = 'attendance_day06.csv'
UNION ALL
SELECT 'staging_day06', COUNT(*)
FROM staging.attendance_clean AS s
JOIN raw.attendance_import AS r USING (import_id)
WHERE r.source_file = 'attendance_day06.csv'
UNION ALL
SELECT 'batch_day06', COUNT(*)
FROM raw.attendance_batches
WHERE source_file = 'attendance_day06.csv'
UNION ALL
SELECT 'core_all', COUNT(*) FROM core.attendance;
```

期待する結果：raw=11、staging=11、台帳=1、core=6。

元のデータと整形後のデータを比較する。

```sql
SELECT
    r.import_id,
    r.student_code AS raw_student,
    s.student_code AS clean_student,
    r.lecture_code AS raw_lecture,
    s.lecture_code AS clean_lecture,
    r.attendance_date AS raw_date,
    s.attendance_date AS clean_date,
    r.status AS raw_status,
    s.status AS clean_status,
    s.decision,
    s.reason
FROM raw.attendance_import AS r
JOIN staging.attendance_clean AS s USING (import_id)
WHERE r.source_file = 'attendance_day06.csv'
ORDER BY r.import_id;
```

```sql
SELECT s.decision, s.reason, COUNT(*) AS row_count
FROM staging.attendance_clean AS s
JOIN raw.attendance_import AS r USING (import_id)
WHERE r.source_file = 'attendance_day06.csv'
GROUP BY s.decision, s.reason
ORDER BY s.decision, s.reason;
```

### 期待する判定（予測後に確認）

| CSV明細行 | 判定 | 理由 |
| ---: | --- | --- |
| 1 | ready | S001、L002、2027-01-05、presentへ正規化 |
| 2 | duplicate | 1行目と同じ事実 |
| 3 | ready | 確認済みの辞書でS002、L001、absentへ変換 |
| 4 | rejected | unknown_student |
| 5 | rejected | unknown_session |
| 6 | rejected | invalid_date |
| 7 | rejected | unknown_status |
| 8 | rejected | conflicting_status |
| 9 | rejected | conflicting_status |
| 10 | rejected | missing_code |
| 11 | ready | 既存のcoreと同じ内容（変更なし） |

readyが3件であっても、core変更は2件である。第4章のIS DISTINCT FROMを利用し、同じ内容は更新しないためである。

```sql
SELECT * FROM core.attendance
ORDER BY student_code, attendance_date, lecture_code;
```

- S001・L002・1月5日：absent→present
- S002・L001・1月6日：present→absent
- 矛盾したS001・L001・1月5日：元のpresentを保持
- 新規出席キーの採用はないので件数は6件

### E. 出席時間への影響

```sql
SELECT
    s.student_code,
    s.student_name,
    SUM(CASE WHEN a.status = 'present'
             THEN ls.duration_minutes ELSE 0 END) AS present_minutes
FROM core.students AS s
LEFT JOIN core.attendance AS a
    ON s.student_code = a.student_code
LEFT JOIN core.lecture_sessions AS ls
    ON a.lecture_code = ls.lecture_code
    AND a.attendance_date = ls.attendance_date
GROUP BY s.student_code, s.student_name
ORDER BY s.student_code;
```

| 学生 | 第5章終了時 | 第6章終了時（期待値） |
| --- | ---: | ---: |
| S001 | 180分 | 300分 |
| S002 | 300分 | 210分 |

### F. 冪等性を確認する

psqlを `\q` で抜け、先ほどと同じコマンドを再実行する。

```bash
python src/apply_attendance_batch_v2.py attendance_day06.csv
```

期待：SKIP。件数・判定内容・coreの状態が変わらないことを再確認する。

処理済みの同名CSVは書き換えない。確認待ちの訂正を行う場合は承認済みの新しいバッチを作る設計が必要になる。

## 11. 設計上のトレードオフとDMBOKとの関係

| 選択 | メリット | 懸念 |
| --- | --- | --- |
| rawを元の文字列で保持 | 再検証・根拠の追跡が可能 | 容量や保護、元ファイルの保管方針が必要 |
| 辞書による名寄せ | 判断の根拠が明示される | 辞書の更新・承認・版管理が必要 |
| stagingに不採用理由を保存 | 現場に確認できる | 確認待ち行の解消フローが必要 |
| 正常行のみ採用 | 業務を継続しやすい | incompleteな結果を利用者が誤認しない対策が必要 |
| 同一トランザクション | 障害時に不整合を防ぐ | 大量データへの適用時は処理時間・ロック等を検討 |

DMBOKでの学習とのつながり：

- Data Quality：品質の判定ルール、欠損・矛盾の扱い
- Reference & Master Data Management：マスター・コード・名寄せ辞書
- Metadata Management：元データの取得元、変換結果、判定理由
- Data Integration & Interoperability：異なる表記・形式の統合
- Data Governance：対応関係や訂正を誰が承認するか

製造業の場合も、設備コードや品目コードの別名、単位・日付の違い、工程実績の二重登録などに同じ考え方を適用できる。

今回のrawはCSVの値を文字列として保持するが、ファイル全体のバイト列はDBに保存していない。厳密な原本保管が必要であれば、別途原本の保存・ハッシュ・保管場所を管理する。また、同一ソース内の矛盾を検知するだけでは、別バッチ間の訂正順序や同時実行の業務上の競合は解決しない。

## 12. 想起問題

資料を閉じ、自分の言葉で答える。

1. 正規化と名寄せの違いは何か。
2. rawで不正な文字列をそのまま保持する理由は何か。
3. なぜDISTINCTだけでは出席・欠席の矛盾を解消できないか。
4. stagingで不採用理由を残すメリットは何か。
5. readyの件数とcoreの変更件数が異なる理由は何か。
6. rejectedを例外とせずコミットする設計にはどんな前提があるか。
7. 辞書や品質ルールは誰が決定し、管理すべきか。

## 13. 振り返り・次回

`docs/reflections/REFLECTION_06.md` に、予測と結果、コードの理解、業務ルール、残った課題を簡潔に記録する。

第7章では、今回の変換関数を利用して品質チェックをテストに落とし込み、pytestやGitHub Actionsによる継続的な検証（CI）へ発展させる。
