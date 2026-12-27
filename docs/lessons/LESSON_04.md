# 第4章｜データ更新処理とUPSERT

## 1. 今回の目的

第3章では、raw層の12件から業務上の出席記録4件をcore層に登録した。しかし、初回登録用のINSERTを再実行すると、主キー違反が発生する。

今回はPostgreSQLの `INSERT ... ON CONFLICT` を使って、未登録のデータは追加し、登録済みのデータは必要に応じて更新する。

**学習時間の目安：90〜120分**

| 到達段階 | 達成基準 |
| --- | --- |
| 最低 | INSERT・UPDATE・UPSERTの違いを説明できる。 |
| 標準 | 新規追加、訂正、同じデータの再投入を検証できる。 |
| 発展 | 古いデータの再投入や矛盾した入力による問題を説明できる。 |

既存のraw・coreテーブルを利用し、全て架空データで学習する。トランザクション・冪等性の詳細は第5章で扱う。

以下、bashのコマンドはWSL2のプロジェクトルートで実行し、SQLはpsql内で実行する。psqlを離れるときは `\q`、再接続は第3節のコマンドを使う。

## 2. 実行前の問い

1. 同じ業務キーのデータを再投入すると、なぜ通常のINSERTは失敗するのか。
2. 欠席が出席に訂正された場合、INSERTとUPDATEのどちらが必要か。
3. 同じ業務キー・同じstatusの場合も、更新する必要があるか。
4. 取り込み日時が新しいデータは、必ず業務上も新しいのか。

## 3. 前回の状態を確認する

```bash
cd ~/data-engineering-lab
docker compose up -d --wait
docker compose exec db psql -U etl_user -d etl_lab
```

psqlで確認する。

```sql
SELECT * FROM core.attendance
ORDER BY student_code, attendance_date, lecture_code;

SELECT COUNT(*) FROM raw.attendance_import;
```

第3章終了時点の出席データは次の4件。rawは12件だった。

| student_code | lecture_code | attendance_date | status |
| --- | --- | --- | --- |
| S001 | L001 | 2027-01-05 | present |
| S001 | L002 | 2027-01-05 | present |
| S002 | L001 | 2027-01-05 | absent |
| S002 | L002 | 2027-01-05 | present |

まだ登録されていない場合は、第3章のDDL・初回登録を完了する。すでに状態が異なる場合は無理に削除・初期化せず、現在のデータを確認してから進む。

### 第3章の残り：JOINと出席時間

`lecture_code` と `attendance_date` の両方で授業実施回に結合する。

```sql
SELECT s.student_code,
       SUM(CASE WHEN a.status = 'present'
                THEN ls.duration_minutes ELSE 0 END) AS present_minutes
FROM core.students AS s
LEFT JOIN core.attendance AS a
    ON s.student_code = a.student_code
LEFT JOIN core.lecture_sessions AS ls
    ON a.lecture_code = ls.lecture_code
   AND a.attendance_date = ls.attendance_date
GROUP BY s.student_code
ORDER BY s.student_code;
```

期待値：S001は210分、S002は120分。第4章の更新後にも同じSQLで比較する。

## 4. INSERT・UPDATE・UPSERTの違い

| 操作 | 未登録のキー | 登録済みのキー |
| --- | --- | --- |
| INSERT | 新規登録 | 主キー違反 |
| UPDATE | 対象がなければ0件 | 更新 |
| INSERT ... ON CONFLICT DO NOTHING | 新規登録 | 変更しない |
| INSERT ... ON CONFLICT DO UPDATE | 新規登録 | 指定した値で更新 |

UPSERTはINSERTとUPDATEを組み合わせた操作。PostgreSQLでは衝突対象として主キーなどの一意性を保証する制約・索引を指定できる。

今回の衝突対象は第3章で定義した複合主キー。

```sql
ON CONFLICT (student_code, lecture_code, attendance_date)
```

### 通常のINSERTの限界を再確認する

psql内で重複登録を試し、ROLLBACKで終了する。

```sql
BEGIN;
INSERT INTO core.attendance
    (student_code, lecture_code, attendance_date, status)
VALUES ('S002', 'L001', DATE '2027-01-05', 'present');
ROLLBACK;
```

新しいstatusが正しい訂正値だとしても、同一の業務キーがすでに存在するため主キー違反になる。

## 5. 第4章の入力データを用意する

次のファイルをプロジェクトルートから作成する。

```text
data/fixtures/attendance_day04.csv
```

```csv
student_code,lecture_code,attendance_date,status
S001,L001,2027-01-05,present
S002,L001,2027-01-05,present
S001,L001,2027-01-06,present
```

| 行 | 意味 |
| --- | --- |
| 1 | 変更なし |
| 2 | 欠席から出席への訂正 |
| 3 | 翌日の新規出席 |

### 業務上の取り決め

- day04のファイルは、day02より後に正規の担当者から出された更新データであると仮定する。
- ファイルを更新差分として扱い、ここに存在しない既存の出席記録は削除しない。
- 同じ業務キーに異なるstatusが含まれるファイルは、そのまま取り込んで更新しない。
- 演習ではファイル名が取得単位を識別し、同じファイル名の内容は変わらないと仮定する。

実務では、ファイル名だけでは版や更新順序を保証できない。訂正日時、取得元、バッチID、版番号などが必要になる。

### raw層へ登録する

第2章の `src/load_attendance.py` はファイル名を固定している。毎回コードを書き換える代わりに、引数でファイル名を指定できるようにしてみよう。

既存のimportに次を追加する。

```python
import sys
```

ファイルパスを指定している箇所を変更する。

```python
filename = sys.argv[1] if len(sys.argv) > 1 else "attendance_day02.csv"
path = ROOT / "data" / "fixtures" / filename
```

読み込み時に文字列として保持する場合：

```python
df = pd.read_csv(path, dtype="string", keep_default_na=False)
```

既存コードのsource_fileの追加、engine.begin()、to_sqlのappendはそのまま使う。

```bash
source .venv/bin/activate
python src/load_attendance.py attendance_day04.csv
```

```sql
SELECT import_id, student_code, lecture_code,
       attendance_date, status, source_file, loaded_at
FROM raw.attendance_import
WHERE source_file = 'attendance_day04.csv'
ORDER BY import_id;
```

初回は3件、raw全体は第3章の12件に加えて15件となる。

### 更新前に入力を検証する

```sql
SELECT student_code, lecture_code,
       attendance_date::DATE AS session_date,
       COUNT(*) AS import_count,
       COUNT(DISTINCT status) AS status_count
FROM raw.attendance_import
WHERE source_file = 'attendance_day04.csv'
GROUP BY student_code, lecture_code, attendance_date::DATE
ORDER BY student_code, session_date, lecture_code;
```

3組でstatus_countがそれぞれ1、各statusが想定値であることを確認する。0件、矛盾、意図しない値、日付の変換エラーがある場合は進まず確認する。

この確認は今回の手作業による事前検証であり、SQLファイル自体に自動検証を実装したものではない。

## 6. 新しい授業実施回を登録する

第3章では別日の授業追加をROLLBACKしているため、1月6日の授業実施回を用意する必要がある。

今回も授業実施回の情報は別の正規マスターに由来する設定とし、架空の値90分を用意する。

`sql/006_prepare_day04_master.sql` を作成する。

```sql
INSERT INTO core.lecture_sessions
    (lecture_code, attendance_date, duration_minutes)
VALUES ('L001', DATE '2027-01-06', 90)
ON CONFLICT (lecture_code, attendance_date)
DO NOTHING;
```

プロジェクトルートから実行する。

```bash
docker compose exec -T db psql -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 --single-transaction -f - \
  < sql/006_prepare_day04_master.sql
```

```sql
SELECT * FROM core.lecture_sessions
WHERE lecture_code = 'L001' AND attendance_date = DATE '2027-01-06';
```

期待値：1行、duration_minutesは90。DO NOTHINGは既存マスターの値が一致することを保証しないため、実行結果を確認する。異なる値の場合は業務ルールを確認してから進む。

## 7. DO NOTHINGとDO UPDATEを比較する

### 7.1 DO NOTHING（ロールバックする比較実験）

以下をpsqlで実行する前に、登録件数とS002のstatusを予測する。

```sql
BEGIN;

INSERT INTO core.attendance
    (student_code, lecture_code, attendance_date, status)
SELECT DISTINCT student_code, lecture_code,
       attendance_date::DATE, status
FROM raw.attendance_import
WHERE source_file = 'attendance_day04.csv'
ON CONFLICT (student_code, lecture_code, attendance_date)
DO NOTHING;

SELECT * FROM core.attendance
ORDER BY student_code, attendance_date, lecture_code;

ROLLBACK;
```

期待値：新規1件だけが登録され、一時的に5件になる。しかし、S002の1月5日L001の欠席は訂正されない。ROLLBACK後は4件に戻る。

DO NOTHINGは重複を無視することはできるが、訂正データを反映することはできない。

### 7.2 DO UPDATE（UPSERT）

`sql/007_upsert_attendance.sql` を作成する。自分で構文を考えたうえで、次の参考例と比較する。

```sql
INSERT INTO core.attendance AS a
    (student_code, lecture_code, attendance_date, status)
SELECT DISTINCT
    student_code,
    lecture_code,
    attendance_date::DATE,
    status
FROM raw.attendance_import
WHERE source_file = 'attendance_day04.csv'
ON CONFLICT (student_code, lecture_code, attendance_date)
DO UPDATE SET
    status = EXCLUDED.status
WHERE a.status IS DISTINCT FROM EXCLUDED.status
RETURNING student_code, lecture_code, attendance_date, status;
```

| 構文 | 役割 |
| --- | --- |
| AS a | 既存の対象テーブルを参照する別名 |
| ON CONFLICT | 業務キーが衝突した場合の処理を指定 |
| EXCLUDED.status | 今回INSERTしようとした行のstatus |
| a.status | すでに登録されている行のstatus |
| IS DISTINCT FROM | 2つの値が異なるかをNULLも考慮して判定 |
| RETURNING | 実際に挿入・更新した行を返す |

今回のstatusはNOT NULLなので、不等号でも同じ条件を表せる。IS DISTINCT FROMはNULLを含む属性にも応用できる。

WHERE条件を加えることで、同じ状態のデータを不要にUPDATEしないようにする。

事前検証で矛盾がないことを確認してから実行する。

```bash
docker compose exec -T db psql -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 --single-transaction -f - \
  < sql/007_upsert_attendance.sql
```

期待値：新規1件・訂正1件の合計2件がRETURNINGに表示される。コマンドタグは `INSERT 0 2`。RETURNINGの行順は保証されない。

## 8. 実行結果の検証

```sql
SELECT *
FROM core.attendance
ORDER BY student_code, attendance_date, lecture_code;
```

| student_code | lecture_code | attendance_date | status |
| --- | --- | --- | --- |
| S001 | L001 | 2027-01-05 | present |
| S001 | L002 | 2027-01-05 | present |
| S001 | L001 | 2027-01-06 | present |
| S002 | L001 | 2027-01-05 | present |
| S002 | L002 | 2027-01-05 | present |

第3節の出席時間集計SQLも再実行する。

| 学生 | 更新前 | 更新後 |
| --- | ---: | ---: |
| S001 | 210分 | 300分 |
| S002 | 120分 | 210分 |

これで新規登録と訂正が集計結果に正しく反映されるか確認できる。

### 同じSQLをもう一度実行する

```bash
docker compose exec -T db psql -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 --single-transaction -f - \
  < sql/007_upsert_attendance.sql
```

予測してから実行する。

- RETURNINGは0件、コマンドタグはINSERT 0 0。
- core.attendanceは5件のまま。
- 出席時間集計も変化しない。

さらに、任意で同じCSVをraw層へ再投入し、事前検証してからUPSERTを実行してみる。raw層は3件増えるが、今回のcoreの状態は変わらない。

これは同じ入力に対するcore層の状態の冪等性を意識した設計。ただし、rawへの取り込みやパイプライン全体の冪等性はまだ実現していない。

## 9. UPSERTの限界と業務ルール

### 同一キーに異なる値が含まれる場合

DISTINCTは全列が一致する行しかまとめない。1つの業務キーにpresentとabsentが含まれる場合は2行残る。

PostgreSQLのON CONFLICT DO UPDATEには、1文で同じ対象行を複数回変更できないという制約もある。エラーが発生し得るうえ、条件次第では矛盾が解消されたわけでもない。したがって事前に入力を検証し、どの値を採用するかを決める必要がある。

### 古いデータを再投入する場合

day02のデータを同じUPSERTで後から処理した場合、S002の訂正済みの出席が欠席に戻る可能性がある。

今回の実装はday04が正規の更新差分であるという前提に依存しており、更新順序・訂正日時・データの優先順位を自動管理していない。単純なUPSERTは、最新の事実を保証する仕組みではない。

### raw層とcore層の関係

今回の出席UPSERTは既存rawデータをSELECTして行う。rawに対象データがなければ、そこからcoreに新規出席レコードは生成されない。

ただし、coreへの直接書き込みの禁止や取得元IDの保存はしていない。データリネージの仕組みや検証を後の章で考える。

## 10. 想起・振り返り

資料を閉じて答える。

1. INSERT・UPDATE・UPSERTの違いは何か。
2. ON CONFLICTにはなぜ今回3つの列を指定するのか。
3. EXCLUDEDと既存行は何が違うのか。
4. DO NOTHINGでは出欠訂正できないのはなぜか。
5. 同じUPSERTを2回実行してもcoreの状態が変化しないのはなぜか。
6. 古いファイルを再投入すると何が起こり得るか。

`docs/reflections/REFLECTION_04.md` に、実行結果・気づき・今後の課題を簡潔に残す。

次章：第5章「トランザクションと冪等性」。途中でエラーが起きた場合と、バッチ処理を再実行した場合の安全性を学ぶ。

## 参考資料

- PostgreSQL 17 INSERT：<https://www.postgresql.org/docs/17/sql-insert.html>
