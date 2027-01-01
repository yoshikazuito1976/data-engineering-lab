# TIPS_06｜psql操作・名寄せ・データ品質の調査

第6章「データクレンジングと名寄せ」の補足。

今回は、PostgreSQLの操作、文字列の正規化、SQLによる品質調査を整理する。既存データを変更せず、確認用SQLで実践できる。

## 1. psqlのメタコマンドとSQL

リポジトリのルートで接続する。

```bash
cd ~/data-engineering-lab
docker compose exec db psql -U etl_user -d etl_lab
```

| コマンド | 用途 |
| --- | --- |
| \l | データベース一覧 |
| \dn | スキーマ一覧 |
| \dt core.* | coreのテーブル一覧 |
| \dt staging.* | stagingのテーブル一覧 |
| \dt *.* | 全スキーマのテーブル一覧（システムテーブルを含む） |
| \d raw.attendance_import | テーブルの構造・制約・索引を確認 |
| \dv mart.* | martのビュー一覧 |
| \df | 関数一覧 |
| \di core.* | インデックス一覧 |
| \? | psqlコマンドのヘルプ |
| \h SELECT | SQL構文のヘルプ |
| \q | psqlを終了する |

メタコマンドはpsqlが解釈する命令であり、SQLそのものではない。通常は行末で実行され、セミコロンは不要。SQLAlchemyにこれらをSQL文として渡せるわけではない。

複数のメタコマンドとSQLを一括貼り付けして意図しない引数として解釈された場合は、メタコマンドとSQLを分けて実行する。

### 表示が見づらいとき

```sql
\t off
\x auto
\pset null '(NULL)'
\pset pager off
```

- \t off：列名などを表示する（tuples-onlyを解除）。
- \x auto：結果の横幅に応じて縦方向の表示を使う。
- \pset null：NULLを空文字と見分けられるようにする。
- \pset pager off：結果をページャーに渡さず、そのまま表示する。

元に戻す場合は `\x off`、`\pset null ''`、`\pset pager on` を実行する。

SQLを途中まで入力し、続行プロンプト（etl_lab-#）になった場合は、Ctrl+Cまたは `\r`（クエリバッファをクリア）で入力を取り消せる。

## 2. スキーマとsearch_path

PostgreSQLでは、データベース内に複数のスキーマがあり、その中にテーブルやビューなどが存在する。

```text
etl_lab
├── raw
│   ├── attendance_import
│   └── attendance_batches
├── staging
│   └── attendance_clean
├── core
│   ├── students
│   ├── lecture_sessions
│   └── attendance
└── mart
```

```sql
SHOW search_path;
```

通常の初期設定は `"$user", public`。スキーマ名を省略した場合、search_pathの順番にオブジェクトを探す。

したがって、coreやrawにテーブルが存在していても、search_pathに含まれていなければ `\dt` だけでは見つからないことがある。

### 正しい指定

```sql
\dt raw.*
\d core.attendance
```

```sql
SELECT * FROM raw.attendance_import;
SELECT * FROM staging.attendance_clean;
```

`SELECT * FROM raw.*;` は無効。スキーマ名そのものをFROM句に指定して全テーブルを検索することはできない。各テーブルは異なる列構造を持つ可能性がある。

一時的に検索先を変更することもできる。

```sql
SET search_path TO core, public;

SELECT * FROM attendance;

RESET search_path;
```

この演習では層ごとの責務を明示するため、SQLにスキーマ名を付ける方針を維持する。同名テーブルの取り違えや、意図しないスキーマへの作成も防ぎやすい。

## 3. NULLと空文字・文字列の違い

第6章ではrawの空欄を空文字として保持し、stagingでは欠損値をNULLとした。

| 値 | 意味 |
| --- | --- |
| NULL | 値がない・不明である |
| '' | 長さ0の文字列 |
| 'NULL' | NULLという4文字の文字列 |

```sql
SELECT
    import_id,
    student_code,
    LENGTH(student_code) AS code_length
FROM raw.attendance_import
WHERE source_file = 'attendance_day06.csv'
  AND BTRIM(student_code) = '';
```

期待：学生コードが空欄の1件。

```sql
SELECT
    s.import_id,
    s.student_code,
    s.reason
FROM staging.attendance_clean AS s
JOIN raw.attendance_import AS r USING (import_id)
WHERE r.source_file = 'attendance_day06.csv'
  AND s.student_code IS NULL;
```

期待：同じ1件。reasonはmissing_code。

NULLの判定には `IS NULL`、`IS NOT NULL` を使う。 `= NULL` では正しく判定できない。

## 4. 文字列の正規化と名寄せ辞書

```python
import unicodedata

values = [" s001 ", "Ｓ００１", "S-002"]

for value in values:
    normalized = unicodedata.normalize("NFKC", value).strip().upper()
    print(repr(value), "=>", repr(normalized))
```

期待する結果：

```text
' s001 ' => 'S001'
'Ｓ００１' => 'S001'
'S-002' => 'S-002'
```

NFKCはUnicodeの互換正規化であり、全角英数字以外にも変換が生じる。たとえば丸数字など、文字の意味を区別する必要があるデータには無条件に適用しない。

文字列の正規形が決まっていても、別のコードが同じ実体を表すかは業務上の判断である。

```python
aliases = {"S-002": "S002"}

code = "S-002"
canonical = aliases.get(code, code)
print(canonical)
```

辞書に存在しないコードは、そのままマスター照合へ進む。未知のコードを似たものに自動で置換しない。

### pandasで辞書を利用する場合

```python
import pandas as pd

codes = pd.Series(["S001", "S-002", "S999"])
aliases = {"S-002": "S002"}

print(codes.map(aliases))
print(codes.replace(aliases))
```

- map：辞書にない値は欠損になる。
- replace：辞書にない値は元の値のまま。

目的に応じて使い分ける。今回のように未知のコードをマスターと照合する場合、元のコードを保持する方式が適している。

名寄せ辞書が大きくなったら、コードに直接書く代わりに対応表として管理することも検討する。データの提供元、別名、正規コード、承認者、有効期間など、実際に必要な項目を業務に合わせて設計する。

## 5. DISTINCTとGROUP BY・COUNT(DISTINCT ...)

行全体の重複を取り除くDISTINCTは、同じ業務キーに異なるstatusが含まれる矛盾を解消できない。

第6章の判定結果をSQLで再調査する。

```sql
WITH batch_rows AS (
    SELECT s.*
    FROM staging.attendance_clean AS s
    JOIN raw.attendance_import AS r USING (import_id)
    WHERE r.source_file = 'attendance_day06.csv'
),
candidates AS (
    -- 第6章では、行単位の検証に合格した候補だけを比較した
    SELECT *
    FROM batch_rows
    WHERE decision IN ('ready', 'duplicate')
       OR reason = 'conflicting_status'
),
key_profile AS (
    SELECT
        student_code,
        lecture_code,
        attendance_date,
        COUNT(*) AS row_count,
        COUNT(DISTINCT status) AS status_count
    FROM candidates
    GROUP BY student_code, lecture_code, attendance_date
)
SELECT *,
    CASE
        WHEN status_count > 1 THEN 'conflict'
        WHEN row_count > 1 THEN 'duplicate'
        ELSE 'unique'
    END AS key_state
FROM key_profile
WHERE row_count > 1
ORDER BY student_code, lecture_code, attendance_date;
```

期待する結果：

| student_code | lecture_code | attendance_date | row_count | status_count | key_state |
| --- | --- | --- | ---: | ---: | --- |
| S001 | L001 | 2027-01-05 | 2 | 2 | conflict |
| S001 | L002 | 2027-01-05 | 2 | 1 | duplicate |

WITH句（CTE）は、SQL文の中に中間的な結果へ名前を付け、処理を段階的に記述できる。

- batch_rows：今回のファイルの対象行を絞る。
- candidates：比較対象の正常候補を抽出する。
- key_profile：業務キー単位に集計する。
- 最後のSELECT：集計した結果を分類し、必要な行を表示する。

pandasのgroupby・nuniqueとSQLのGROUP BY・COUNT(DISTINCT ...)には、共通する考え方がある。

注意：COUNT(DISTINCT status)はNULLを数えない。今回の候補はstatusが検証済みという前提がある。また、このSQLは保存済みの判定を利用した調査であり、元データから独立して品質を保証するテストではない。

## 6. 品質調査とデータの件数照合

rawからstagingへ漏れなく判定結果が作成されたか確認する。LEFT JOINを使う理由を考えてから実行する。

```sql
SELECT
    COUNT(*) AS raw_count,
    COUNT(s.import_id) AS staged_count,
    COUNT(*) FILTER (
        WHERE s.import_id IS NULL
    ) AS unstaged_count,
    COUNT(*) FILTER (
        WHERE s.decision = 'ready'
    ) AS ready_count,
    COUNT(*) FILTER (
        WHERE s.decision = 'duplicate'
    ) AS duplicate_count,
    COUNT(*) FILTER (
        WHERE s.decision = 'rejected'
    ) AS rejected_count
FROM raw.attendance_import AS r
LEFT JOIN staging.attendance_clean AS s USING (import_id)
WHERE r.source_file = 'attendance_day06.csv';
```

期待：raw11、staging11、未判定0、採用3、重複1、拒否7。

INNER JOINではstagingに対応がないraw行が結果から消えるため、未判定の漏れを検出できない。LEFT JOINならraw側を保持できる。

### CTEで判定結果の割合を算出する

```sql
WITH decision_counts AS (
    SELECT s.decision, COUNT(*) AS row_count
    FROM staging.attendance_clean AS s
    JOIN raw.attendance_import AS r USING (import_id)
    WHERE r.source_file = 'attendance_day06.csv'
    GROUP BY s.decision
),
totals AS (
    SELECT SUM(row_count) AS total
    FROM decision_counts
)
SELECT
    d.decision,
    d.row_count,
    ROUND(100.0 * d.row_count / NULLIF(t.total, 0), 1)
        AS percentage
FROM decision_counts AS d
CROSS JOIN totals AS t
ORDER BY d.decision;
```

| decision | row_count | percentage |
| --- | ---: | ---: |
| duplicate | 1 | 9.1 |
| ready | 3 | 27.3 |
| rejected | 7 | 63.6 |

これはstagingで判定済みの行に占める割合である。先の件数照合で未判定行がないことも確認する。

採用率が低いこと自体が、システム障害を意味するわけではない。ただし、意図しないデータ不備であれば提供元へ確認する必要がある。どの割合で警告や処理停止にするかは、業務要件から決める。

## 7. DMBOKとの関連・想起問題

- データ品質：欠損、矛盾、重複、妥当性の判定。
- マスターデータ管理：辞書と正規コードの対応。
- メタデータ管理：取得元や判定理由を追える構造。
- データガバナンス：辞書の承認、訂正、拒否された行の解消責任。

資料を閉じて答える。

1. なぜ \dt ではテーブルが見つからず、\dt core.* では見つかるのか。
2. NFKCと辞書による名寄せは何が違うか。
3. COUNT(*)とCOUNT(DISTINCT status)で重複と矛盾をどう区別できるか。
4. rawとstagingの件数照合でLEFT JOINが必要な理由は何か。
5. 正常終了したバッチにrejectedが含まれる場合、何を業務側に通知すべきか。

## 参考資料

- [PostgreSQL 17公式：psql](https://www.postgresql.org/docs/17/app-psql.html)
- [PostgreSQL 17公式：Schemas](https://www.postgresql.org/docs/17/ddl-schemas.html)
- [PostgreSQL 17公式：WITH Queries](https://www.postgresql.org/docs/17/queries-with.html)
