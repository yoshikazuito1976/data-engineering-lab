# 第5章｜トランザクションと冪等性

## 1. 今回の目的

第4章ではUPSERTによって、core層の重複登録を防ぎ、出欠の訂正を反映した。
今回は、CSVの取り込みからcore層の更新までを一つの処理として扱い、途中で障害が発生しても安全に再実行できるデータパイプラインに発展させる。

- 学習時間の目安：90〜120分
- 前提：第4章まで完了し、core.attendanceに5件の出席記録がある。
- 使用するのは完全に架空のデータのみ。既存のrawデータは削除しない。
- 今回の核：**途中まで成功した処理を残さないことと、同じ処理を繰り返しても結果が変わらないことは別の問題である。**

| 到達段階 | 達成の証拠 |
| --- | --- |
| 最低 | BEGIN、COMMIT、ROLLBACKの役割を説明し、SQLで確認できる。 |
| 標準 | Pythonでraw・core・処理済み台帳の更新を一つのトランザクションにし、失敗・再実行を検証できる。 |
| 発展 | ファイル単位の冪等性の前提と限界、データ品質との違いを説明できる。 |

学習の順序：理解 → コードのトレース → 結果の予測 → 実行 → 検証 → 想起 → 記録。

## 2. まずは考える（実行前の問い）

1. 第4章のUPSERTが冪等であっても、CSVを再投入するとrawの件数は増えるのではないか。
2. CSVをrawへ書き込み、coreへの更新中にエラーが発生した場合、どの状態が残るべきか。
3. 処理済みの記録を残すなら、処理を始める前と終える時のどちらで確定するべきか。
4. 同じ名前のCSVでも内容が変わっていたら、再実行とみなしてよいか。
5. トランザクションが正常終了しても、業務上間違ったデータが登録されることはないと言えるか。

コードの実行前に、自分の考えをメモする。

## 3. トランザクションとは

複数のデータベース操作を、一つの論理的な作業単位として扱う仕組み。

| SQL | 役割 |
| --- | --- |
| BEGIN | トランザクションを開始する |
| COMMIT | 変更を確定する |
| ROLLBACK | 未確定の変更を取り消す |

### ACID

| 性質 | 意味 | 今回の例 |
| --- | --- | --- |
| Atomicity（原子性） | 全体が成立するか、全体が取り消されるか | rawとcoreの更新が片方だけ確定しない |
| Consistency（一貫性） | 定義された整合性を維持する | PK、FK、CHECK制約を満たす |
| Isolation（独立性） | 並行する処理の干渉を分離レベルに応じて制御する | 別の接続から未確定の更新を読ませない |
| Durability（永続性） | 確定した変更を障害後も維持する | COMMITされた出席記録をDBが保持する |

PostgreSQLの通常の分離レベルはREAD COMMITTED。トランザクションを使えばすべての並行更新の問題がなくなるわけではない。

また、一貫性とはDBに定義されたルールの面での整合性であり、出席・欠席のどちらが実際の事実かをDBが判断することではない。

## 4. 冪等性とは

同じ操作を何度実行しても、意図した結果が1回実行した場合と同じになる性質。

第4章のUPSERTでは、複合主キーをもとに同じ出席記録を更新し、変更がなければUPDATEを行わなかった。

しかし、前章までのPythonはrawへの追記を繰り返すと、そのたびに取り込み行が増える。

| 機能 | 守るもの |
| --- | --- |
| 主キー・UPSERT | coreの業務上の一意性と更新 |
| トランザクション | 一連の更新が途中まで確定しないこと |
| 処理済み台帳（バッチ管理） | 同一バッチの再取り込みを防ぐこと |
| データ品質検証 | 取り込むデータの形式・妥当性（業務ルールは別途必要） |

今回、rawは元データを保持する方針のままにする。ただし、新方式で同一バッチが再実行された際は、そのraw行を追加しない。

## 5. 現在の状態を確認する

リポジトリのルートで実行する。

```bash
cd ~/data-engineering-lab
docker compose up -d --wait
source .venv/bin/activate
docker compose exec db psql -U etl_user -d etl_lab
```

```sql
SELECT COUNT(*) FROM raw.attendance_import;

SELECT *
FROM core.attendance
ORDER BY student_code, attendance_date, lecture_code;

SELECT * FROM core.lecture_sessions
ORDER BY attendance_date, lecture_code;

SELECT COUNT(*)
FROM raw.attendance_import
WHERE source_file = 'attendance_day05.csv';
```

期待するcoreの状態（第4章終了時）：

| student_code | lecture_code | attendance_date | status |
| --- | --- | --- | --- |
| S001 | L001 | 2027-01-05 | present |
| S001 | L002 | 2027-01-05 | present |
| S001 | L001 | 2027-01-06 | present |
| S002 | L001 | 2027-01-05 | present |
| S002 | L002 | 2027-01-05 | present |

raw全体の件数は過去の実行回数によって異なるため、実測値を記録する。以下ではこれをN件とする。day05のrawは0件であることを確認する。

すでにday05が登録されている場合は、消去せず実行状況を確認すること。以下は第4章直後の初回実行を前提とする。

## 6. SQLでトランザクションを体験する

まずはPythonを使わず、psqlで実験する。

### Test A：正常な変更を途中で取り消す

```sql
BEGIN;

UPDATE core.attendance
SET status = 'absent'
WHERE student_code = 'S001'
  AND lecture_code = 'L002'
  AND attendance_date = DATE '2027-01-05';

SELECT * FROM core.attendance
WHERE student_code = 'S001' AND lecture_code = 'L002';

ROLLBACK;

SELECT * FROM core.attendance
WHERE student_code = 'S001' AND lecture_code = 'L002';
```

予測：トランザクションの中ではabsentが見える。ROLLBACK後はpresentに戻る。

### Test B：先行する正常処理も取り消す

```sql
BEGIN;

UPDATE core.attendance
SET status = 'absent'
WHERE student_code = 'S001'
  AND lecture_code = 'L002'
  AND attendance_date = DATE '2027-01-05';

UPDATE core.attendance
SET status = 'unknown'
WHERE student_code = 'S002'
  AND lecture_code = 'L002'
  AND attendance_date = DATE '2027-01-05';

-- CHECK制約違反が発生する（想定内）。
-- このトランザクションはエラー状態になる。
ROLLBACK;

SELECT * FROM core.attendance
WHERE lecture_code = 'L002';
```

2件目の操作が失敗したとき、1件目の正常なUPDATEも取り消される。両方presentであることを確認する。

psqlの対話モードでは通常、個々のSQLが自動コミットされる。明示的なBEGINを使うことで、複数のSQLをまとめて確定・取消できる。

前章で使用した次のオプションも振り返る：

- `-v ON_ERROR_STOP=1`：SQLスクリプトのエラーでpsqlによる実行を停止する。
- `--single-transaction -f -`：標準入力から読むSQLスクリプトを一つのトランザクションで実行する。
- これらはそのpsql実行の範囲に限られる。別のPythonプロセスですでに確定したINSERTまで取り消せるわけではない。

psqlを抜ける：`\q`

## 7. 今回の設計：ファイル単位の一括取り込み

### 業務ルール（演習上の仮定）

- ファイル名は一つのバッチを識別する。登録後の同名ファイルは変更しない。
- 1つのCSVの中には同じ出席キーが複数存在しない。
- day05は、day04より後の正式な訂正データとして扱う。
- 学生・授業実施回のマスターは登録済みとする。
- 内容の異なる同名ファイルは自動で上書きせず、エラーとして扱う。

```mermaid
flowchart TD
    A[架空のCSV] --> B[読み込み・基本チェック・SHA-256]
    B --> C[トランザクション開始]
    C --> D{処理済み台帳にファイル名があるか}
    D -->|同じ内容| E[スキップ]
    D -->|異なる内容| F[エラー]
    D -->|未登録| G[台帳への登録]
    G --> H[rawへ追記]
    H --> I[coreへUPSERT]
    I --> J{正常終了か}
    J -->|はい| K[COMMIT]
    J -->|いいえ| L[ROLLBACK]
    F --> L
```

実装では、台帳に対して最初にINSERTを試し、主キーが競合したときにハッシュを比較する。台帳への登録・rawへの書き込み・coreへの更新は同じ接続・同じトランザクション内で行う。

台帳は正常終了時だけ他の接続から確定結果として見える。失敗したバッチは台帳にも残らない。

### 7-1. バッチ管理テーブル

`sql/008_create_attendance_batches.sql` を作成する。

```sql
CREATE TABLE IF NOT EXISTS raw.attendance_batches (
    source_file TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
    row_count INTEGER NOT NULL CHECK (row_count > 0),
    registered_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

| カラム | 役割 |
| --- | --- |
| source_file | バッチ識別子（今回はファイル名） |
| sha256 | ファイル内容のハッシュ（バイト単位） |
| row_count | ファイルに含まれる明細行数 |
| registered_at | 登録トランザクションの時刻 |

SHA-256は入力内容の同一性を確認するために使う。ファイルの内容が正しいことを証明するものではない。また、registered_atはCOMMITの厳密な時刻を表すものではない。

```bash
docker compose exec -T db psql -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 --single-transaction -f - \
  < sql/008_create_attendance_batches.sql

docker compose exec db psql -U etl_user -d etl_lab \
  -c '\d raw.attendance_batches'
```

### 7-2. 新しいCSVを準備する

`data/fixtures/attendance_day05.csv` を作成する。

```csv
student_code,lecture_code,attendance_date,status
S001,L002,2027-01-05,absent
S002,L001,2027-01-06,present
S001,L001,2027-01-05,present
```

この3行には役割がある。

| 行 | 内容 | coreに期待する変化 |
| --- | --- | --- |
| 1 | 出席から欠席への正式な訂正 | UPDATE |
| 2 | 未登録の出席記録 | INSERT |
| 3 | 既存データと同じ記録 | 変更なし |

既存5件から何件になるか、S001・S002の出席時間がどう変化するかを実行前に計算する。

今回は従来の `src/load_attendance.py` でday05を取り込まない。次の一括処理がrawへの投入も担当する。

## 8. Pythonでトランザクションを実装する

`src/apply_attendance_batch.py` を新規作成する。従来の `load_attendance.py` と `db.py` は残す。

まず、コード全体の処理単位を見つける。その後、各関数で何を受け取り、何を返しているかを確認する。

```python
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
```

### トレースのポイント

| コード | 確認する意味 |
| --- | --- |
| `path.read_bytes()` | CSVの元のバイト列を取得する。 |
| `hashlib.sha256(...).hexdigest()` | 同名ファイルの内容の違いを検出する。 |
| `df.duplicated(subset=KEY)` | 業務上のキーの重複を検出する。 |
| `with engine.begin() as conn:` | 正常終了でCOMMIT、例外でROLLBACKする。 |
| `RETURNING source_file` | 台帳のINSERTが新規に成立したかを判断する。 |
| `scalar_one_or_none()` | 1件なら値、0件ならNoneを返す。 |
| `con=conn` | pandasの書き込みも同じSQLAlchemy Connectionのトランザクションに参加させる。 |
| `:source_file` | SQLに値を安全にバインドするパラメータ。 |
| `IS DISTINCT FROM` | 既存と新規の値が異なるときのみ更新する。 |
| `raise RuntimeError(...)` | Python例外でトランザクションの正常終了を妨げる。 |

**重要：** `to_sql(con=engine)` として別途取得した接続で書き込むのではなく、すべて同じ `conn` にまとめる。例外をトランザクション内で握りつぶさない。

このコードは第4章のUPSERTと同じ考え方だが、day05のファイル名をパラメータにした。今回、重複キーを事前に拒否し、既存のrawへの同名投入も拒否するため、SELECT DISTINCTを使っていない。

## 9. 障害発生と再実行の検証

### Test C：わざと失敗させる【最初に実行する】

```bash
python src/apply_attendance_batch.py attendance_day05.csv --fail
```

rawへの書き込みとcoreへのUPSERTを実行した後、COMMIT直前で意図的な例外が発生する。エラー終了は想定内。

以下の確認用SQLを使い、台帳・raw・coreを比較する。

```sql
SELECT 'raw_day05' AS target, COUNT(*) AS row_count
FROM raw.attendance_import
WHERE source_file = 'attendance_day05.csv'
UNION ALL
SELECT 'batch_day05', COUNT(*)
FROM raw.attendance_batches
WHERE source_file = 'attendance_day05.csv'
UNION ALL
SELECT 'core_all', COUNT(*)
FROM core.attendance;

SELECT * FROM core.attendance
ORDER BY student_code, attendance_date, lecture_code;
```

psqlに入るコマンド：

```bash
docker compose exec db psql -U etl_user -d etl_lab
```

期待：rawのday05は0件、台帳も0件、coreは元の5件。S001のL002はpresentのまま。

### Test D：失敗したバッチを正常に再実行する

psqlを `\q` で抜けて実行する。

```bash
python src/apply_attendance_batch.py attendance_day05.csv
```

期待する表示：

```text
COMMIT: raw 3件、core変更 2件
```

再度確認用SQLを実行する。

- rawのday05は3件。
- 台帳のday05は1件。
- coreは6件。
- S001のL002（1月5日）がabsentに訂正された。
- S002のL001（1月6日）がpresentで追加された。
- 既存と同じS001のL001（1月5日）は変更されていない。

台帳の内容も見る。

```sql
SELECT *
FROM raw.attendance_batches
WHERE source_file = 'attendance_day05.csv';
```

### Test E：正常終了済みのバッチを再度実行する

```bash
python src/apply_attendance_batch.py attendance_day05.csv
```

期待する表示：

```text
SKIP: 処理済みのバッチです
```

再び確認用SQLを実行する。件数だけでなくcoreのstatus、台帳のsha256とregistered_atも前回と変わっていないことを確認する。

### 検証結果の記録

| 状態 | raw全体 | raw day05 | 台帳 day05 | core全体 | S001 L002のstatus |
| --- | --- | --- | --- | --- | --- |
| 実行前 | N | 0 | 0 | 5 | present |
| 意図的失敗後 | N | 0 | 0 | 5 | present |
| 正常再実行後 | N+3 | 3 | 1 | 6 | absent |
| 正常終了後の再実行 | N+3 | 3 | 1 | 6 | absent |

上記は予測値。実際の結果を振り返りに記録する。

注意：ROLLBACKしても、IDENTITY列の番号を発行するシーケンスは通常巻き戻らない。そのためimport_idに欠番が発生することがある。今回の冪等性は業務データとバッチ登録状態が対象であり、連番の連続性を保証するものではない。

## 10. 出席時間の確認（学習の成果を業務と結び付ける）

第4章の集計をもう一度実行する。

```sql
SELECT
    s.student_code,
    s.student_name,
    SUM(
        CASE WHEN a.status = 'present'
             THEN ls.duration_minutes
             ELSE 0
        END
    ) AS present_minutes
FROM core.students AS s
LEFT JOIN core.attendance AS a
    ON s.student_code = a.student_code
LEFT JOIN core.lecture_sessions AS ls
    ON a.lecture_code = ls.lecture_code
    AND a.attendance_date = ls.attendance_date
GROUP BY s.student_code, s.student_name
ORDER BY s.student_code;
```

| 状態 | S001 | S002 |
| --- | --- | --- |
| 第4章終了時 | 300分 | 210分 |
| 障害発生後 | 300分 | 210分 |
| 正常再実行後 | 180分 | 300分 |
| 正常終了済みの再実行後 | 180分 | 300分 |

集計結果が再実行で増減しないことまでが重要。これは演習用データの出席時間であり、年間の正式な履修判定ではない。

## 11. 設計の妥当性とトレードオフ

| 設計上の判断 | メリット | 残る課題 |
| --- | --- | --- |
| ファイル大小に関係なく1バッチを1トランザクションにする | 失敗時の扱いが単純 | 大量データではロック時間やトランザクションが長くなる |
| ファイル名を主キーとする | 同じバッチを識別しやすい | 別名の同一ファイルは別バッチになり、同名の改訂を扱えない |
| ハッシュを記録する | 同名ファイルの内容の違いを検出 | ハッシュだけでは内容の正しさや新旧を判定できない |
| 台帳とデータを一括コミットする | 処理済み判定の不整合を減らす | 失敗した操作の履歴は台帳に残らない。別途ログが必要 |
| 最低限の入力検証をPythonで行う | 不正な値を早期に検出する | 表記揺れ・名寄せ・現場の矛盾解消は未対応 |

原則として、新方式を通したデータの登録を前提とする。旧方式との併用や手動DB更新を完全に防ぐものではない。台帳がない旧データと同名のバッチは、このコードではエラーになるため、移行ルールが必要になる。

また、別ファイルとして古い出席記録を取り込めば、現在のcoreを上書きしてしまう可能性がある。実際の運用ではデータ発生・訂正の順序、ソース側の識別子、監査履歴、承認ルールを設計する必要がある。台帳のファイル名は業務上の出席キーではない。

rawとcoreに対する今回の保証は、同じPostgreSQL内の一括処理に限定される。外部APIなどの副作用まで取り消せるわけではない。

### 製造業への応用

設備の稼働実績CSVや工程実績の取り込みでも、途中で障害が発生した場合の再実行が重要になる。二重計上によって稼働時間や生産数、原価の集計が変わると、意思決定を誤らせる可能性がある。

そこで「出荷実績1行は何を表すか」「どのIDでバッチを特定するか」「過去の訂正はどう扱うか」といった業務上の定義が必要になる。

## 12. 想起問題（資料を閉じて回答する）

1. トランザクションと冪等性の違いを説明する。
2. SQLAlchemyのengine.begin()とengine.connect()の違いは何か。
3. df.to_sqlにengineではなくconnを渡している理由は何か。
4. 台帳をrawやcoreとは別に先にCOMMITすると、障害発生後に何が起きるか。
5. 同じCSVを何度実行してもcoreだけでなくrawも増えなくなった理由を説明する。
6. 今回の仕組みではどの段階でデータの妥当性を確認しているか。未解決の問題は何か。

## 13. 振り返りと次の章

`docs/reflections/REFLECTION_05.md` に簡潔に記録する。

- 実行前の予測と実際の結果
- 失敗時に戻ったデータ、戻らない可能性のあるもの
- トランザクション・冪等性・品質の違い
- 採用したバッチ識別ルールとその限界
- 次回取り組みたい課題

第6章では、これまで空だったstaging層を利用し、型の変換、表記揺れ、辞書による名寄せなどの処理を扱う。第7章ではデータ品質の検証をテストに発展させ、CIでの実行も検討する。

## 参考

- PostgreSQL 17公式：Transactions — https://www.postgresql.org/docs/17/tutorial-transactions.html
- PostgreSQL 17公式：INSERT — https://www.postgresql.org/docs/17/sql-insert.html
- SQLAlchemy 2.0公式：Working with Transactions and the DBAPI — https://docs.sqlalchemy.org/en/20/tutorial/dbapi_transactions.html
- pandas公式：DataFrame.to_sql — https://pandas.pydata.org/pandas-docs/version/2.2/reference/api/pandas.DataFrame.to_sql.html
