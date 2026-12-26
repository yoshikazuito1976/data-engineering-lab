# 第3章｜データモデリングとキー設計

## 1. 今回の目的

第2章で取り込んだ出席データを題材に、現実世界の業務をリレーショナルデータベースで表現する。
ER図を作成し、主キー・外部キー・複合キーによってデータの整合性を守る仕組みを実装する。

**学習時間の目安：90〜120分**

- 前提：第1・2章のPostgreSQL環境と `raw.attendance_import` が存在する。
- 今回の核：**1行が何を表し、何によって一意に識別されるか**。
- 使用するデータは完全に架空のものに限る。
- UPSERTは第4章、冪等性・トランザクションの詳細は第5章、名寄せや不正値の処理は第6・7章で扱う。

| 到達段階 | 達成の証拠 |
| --- | --- |
| 最低 | 3テーブルの役割・粒度を説明でき、DDLを適用して構造を確認できる。 |
| 標準 | ER図を描き、PK・FK・CHECK制約で不正なデータを拒否できることを検証できる。 |
| 発展 | 前提条件が変わったときにキー設計を見直し、その理由を説明できる。 |

## 2. まずは考える（実行前の問い）

資料のDDLやER図を見る前に、次の問いに回答を記録する。

1. `import_id` がすべて異なっているのに、出席データはなぜ重複していると判断できるのか。
2. 学生コードだけを出席テーブルの主キーにすると何が起こるか。
3. 同じ授業コードの授業が別日に行われた場合、授業コードだけで実施回を特定できるか。
4. 存在しない学生の出席を登録できると、どのような問題が起こるか。
5. 同じ授業の出席記録が訂正されたとき、元データと最新状態はどう管理すべきか。

第2章では、同じ4行のCSVを3回投入した結果、12行が保存され、各業務上の組み合わせが3回出現した。

## 3. 概念設計・論理設計・物理設計

データモデリングは、現実世界の事実や関係を情報システムで扱える構造にする作業である。

| 段階 | 主な問い | 今回の例 |
| --- | --- | --- |
| 概念設計 | 何を管理し、どんな関係があるか | 学生、授業実施回、出席記録 |
| 論理設計 | どんな属性とキーを持つか | 学生と実施回の組み合わせで出席を識別する |
| 物理設計 | DBMS上でどう実装・格納するか | PostgreSQLの型、制約、スキーマ、索引 |

ER図は概念設計・論理設計で利用できる。今回は属性とキーを含む論理ER図を扱い、それをPostgreSQLのDDLに落とし込む。

**注意：** 設計は図から始めるのではなく、業務上のルールから始める。実装しやすさだけで現場の事実を決めてはいけない。

## 4. データの粒度（Grain）

粒度とは、テーブルの1行が表す事実の単位。

第2章のraw層と今回のcore層では、同じ出席データでも記録の目的が違う。

| テーブル | 1行が表すもの | 役割 |
| --- | --- | --- |
| raw.attendance_import | CSVから取り込まれた1行 | 取り込み履歴 |
| core.students | 学生1名 | 学生マスター |
| core.lecture_sessions | 1回の授業実施 | 授業実施回 |
| core.attendance | 1名の学生の1回の授業に対する出欠 | 業務上の出席実績 |

raw層のキーである `import_id` は取り込み行の識別子であり、業務上の出席記録の識別子ではない。

### 今回の業務ルール（演習上の仮定）

- 学生コードは学生ごとに一意であり、再利用されないとする。
- 授業コードと実施日の組み合わせは1回の授業を一意に表す。
- 同じ授業コード・同じ日付に複数回授業が行われることはないとする。
- 1名の学生・1回の実施回について、最新の出欠は最大1件。
- 出欠の値は present または absent の2種類。
- 授業時間は実施回ごとに分単位の正の整数とする。

実際の学校や製造業でこれらの仮定が成立するとは限らない。特に同一授業コードを1日に複数回使用する運用では、時限や別の実施回IDが必要になる。履修登録・遅刻・公欠などのルールは今回は範囲外。記録がないことも欠席と同一視しない。

## 5. キーの種類と制約

| 用語 | 意味 | 今回の例 |
| --- | --- | --- |
| 主キー（PK） | 行を一意に識別する。重複とNULLを許さない | students.student_code |
| 複合キー | 複数の列の組み合わせによるキー | lecture_code + attendance_date |
| 外部キー（FK） | 参照先のキーと対応する値を要求する | attendanceから学生・授業実施回への参照 |
| UNIQUE | 別の候補キーなどの重複を防ぐ | 実施回IDを別途設ける場合の授業コード＋実施日 |
| NOT NULL | 値が存在することを要求する | status |
| CHECK | 値に関する条件を要求する | statusがpresent/absent、時間が正数 |

### 自然キーと代理キー

- **自然キー（業務キー）**：業務上意味のある識別子。例：student_code。
- **代理キー（サロゲートキー）**：システムが付与する識別子。例：import_id、session_id。

代理キーを主キーに採用しても、業務上の重複を防ぎたい場合は、業務キーに別途UNIQUE等が必要になる。

### トレース課題

次の組み合わせについて、出席テーブルの主キーとして適切か判断する。

| 候補 | 問題はないか？ |
| --- | --- |
| student_code | 同じ学生が複数授業に出席する場合 |
| lecture_code | 複数学生が同じ授業に出席する場合 |
| student_code + lecture_code | 同じ授業コードが別日に再利用される場合 |
| student_code + lecture_code + attendance_date | 今回の業務ルールのもとでは？ |
| import_id | 同じ業務上の出席データを再投入する場合 |

## 6. ER図を描く

まず、紙やMarkdownで自力で3つのエンティティと関係を描いてみる。
その後、次の参考例と比較し、違いがあれば理由を説明する。

`docs/design/ERD_03.md` を作成し、自分のER図と業務ルールを記録する。
GitHub上のMarkdownではMermaidのコードブロックでER図を表示できる。

### 論理ER図（参考設計）

```mermaid
erDiagram
    STUDENTS ||--o{ ATTENDANCE : records
    LECTURE_SESSIONS ||--o{ ATTENDANCE : has

    STUDENTS {
        string student_code PK
        string student_name
    }
    LECTURE_SESSIONS {
        string lecture_code PK
        date attendance_date PK
        int duration_minutes
    }
    ATTENDANCE {
        string student_code PK,FK
        string lecture_code PK,FK
        date attendance_date PK,FK
        string status
    }
```

- `||`：必ず1件。
- `o{`：0件以上。
- 学生1名には0件以上の出席記録がある。
- 授業実施回1件には0件以上の出席記録がある。
- 学生と授業実施回は多対多の関係。出席テーブルが両者を結びつける。
- attendanceの3列は一つの複合主キー。lecture_codeとattendance_dateは一つの複合外部キーでもある。

ER図の関係だけでは「すべての履修者に出席記録を作る」ことまでは保証できない。実務では履修データも必要になる。

## 7. PostgreSQLでテーブルを実装する

### 7.1 現状を確認する

プロジェクトルートで実行する。

```bash
cd ~/data-engineering-lab
docker compose up -d --wait
docker compose exec db psql -U etl_user -d etl_lab
```

psql内で次を実行。

```sql
SELECT current_database(), current_user;
SELECT COUNT(*) FROM raw.attendance_import;

SELECT student_code, lecture_code, attendance_date,
       COUNT(*) AS import_count,
       COUNT(DISTINCT status) AS status_count
FROM raw.attendance_import
WHERE source_file = 'attendance_day02.csv'
GROUP BY student_code, lecture_code, attendance_date
ORDER BY student_code, lecture_code, attendance_date;
```

第2章の状態のままなら4組・各3行・status_countは各1となる。再投入回数によって件数は変わるので、手元の実際の結果を記録する。
続いて資料を読み、DDLの実行前にどんな不正データが拒否されるか予測する。

### 7.2 DDLを作成する

psqlを `\q` で終了し、`sql/004_create_core_tables.sql` を自分で作成する。
以下は参考実装。DDLを写すだけでなく、なぜそれぞれの制約が必要か説明できるようにする。

```sql
CREATE TABLE IF NOT EXISTS core.students (
    student_code TEXT PRIMARY KEY,
    student_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS core.lecture_sessions (
    lecture_code TEXT NOT NULL,
    attendance_date DATE NOT NULL,
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
    PRIMARY KEY (lecture_code, attendance_date)
);

CREATE TABLE IF NOT EXISTS core.attendance (
    student_code TEXT NOT NULL,
    lecture_code TEXT NOT NULL,
    attendance_date DATE NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('present', 'absent')),
    PRIMARY KEY (student_code, lecture_code, attendance_date),
    FOREIGN KEY (student_code)
        REFERENCES core.students (student_code),
    FOREIGN KEY (lecture_code, attendance_date)
        REFERENCES core.lecture_sessions (lecture_code, attendance_date)
);
```

物理実装上のポイント：

- raw層の日付はTEXTだが、core層ではDATEとして利用する。
- 複合外部キーは列単独ではなく、**組み合わせ全体**を参照する。
- PostgreSQLは主キー・UNIQUE制約を支える一意索引を自動作成するが、外部キーの参照元の索引は自動作成されない。性能設計は後で検討する。
- IF NOT EXISTSは既存テーブルの定義を更新・検証する機能ではない。

```bash
docker compose exec -T db psql -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 --single-transaction -f - \
  < sql/004_create_core_tables.sql
```

### 7.3 実際の構造を確認する

```bash
docker compose exec db psql -U etl_user -d etl_lab
```

psql内：

```text
\dt core.*
\d core.students
\d core.lecture_sessions
\d core.attendance
```

実際の定義とER図を比較する。テーブル作成順はなぜstudents、lecture_sessions、attendanceなのか。

## 8. raw層からcore層へ進む

### 8.1 マスターと出席データ

元CSVには学生名、実施回の授業時間がない。実際の運用なら、その情報を信頼できるマスターから取得する必要がある。
**ここでは演習用に以下の架空のマスター値を明示的に用意する。**

| 学生コード | 学生名 |
| --- | --- |
| S001 | 学生A |
| S002 | 学生B |

| 授業コード | 実施日 | 授業時間（分） |
| --- | --- | ---: |
| L001 | 2027-01-05 | 90 |
| L002 | 2027-01-05 | 120 |

まず、raw層の該当ファイルが登録されているか、4組あるか、値が正しいかを確認する。
0件なら第2章の `python src/load_attendance.py` を仮想環境で実行してから進む。
status_countが2以上なら、訂正・矛盾が混在している可能性がある。勝手にどちらかを選ばず、今回は停止して内容を調べる。

### 8.2 初回データ登録

`sql/005_load_core_sample.sql` を作成する。まず自分でINSERTを組み立て、参考実装と比較する。

```sql
INSERT INTO core.students (student_code, student_name)
VALUES ('S001', '学生A'), ('S002', '学生B');

INSERT INTO core.lecture_sessions
    (lecture_code, attendance_date, duration_minutes)
VALUES
    ('L001', DATE '2027-01-05', 90),
    ('L002', DATE '2027-01-05', 120);

INSERT INTO core.attendance
    (student_code, lecture_code, attendance_date, status)
SELECT DISTINCT
    student_code,
    lecture_code,
    attendance_date::DATE,
    status
FROM raw.attendance_import
WHERE source_file = 'attendance_day02.csv';
```

この例は第2章の既知の架空データだけを対象とする。

- DISTINCTで、完全に同じ業務列の組み合わせを1件にまとめる。
- 日付をDATE型に変換する。
- 一意性・参照整合性・値の妥当性の一部をDB制約で守る。
- 同一キーに異なるstatusがあるとDISTINCTでは消えない。主キー違反になる。
- DISTINCTだけではデータの真正性を証明できない。今回の処理は完全なクレンジングや最新状態選択ではない。
- staging層を経由する本格的なETLは後の章に回す。

実行前にpsqlでcoreの3テーブルが空であることを確認する。

```sql
SELECT COUNT(*) FROM core.students;
SELECT COUNT(*) FROM core.lecture_sessions;
SELECT COUNT(*) FROM core.attendance;
```

すべて0件であることを確認する。このSQLは初回登録専用であり、再実行すると重複キーエラーになる設計。すでに登録済みなら初回登録を繰り返さず、件数の検証に進む。

psqlを終了し、次を実行する。

```bash
docker compose exec -T db psql -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 --single-transaction -f - \
  < sql/005_load_core_sample.sql
```

`-f -` は標準入力からSQLをファイルとして読み込む指定。`--single-transaction` と `ON_ERROR_STOP=1` を組み合わせることで、このファイルのSQLは1つのトランザクションで実行される。途中でエラーがあれば登録全体を確定しない。詳しくは第5章で扱う。

### 8.3 件数を検証する

```sql
SELECT 'raw (day02)' AS layer, COUNT(*) AS row_count
FROM raw.attendance_import
WHERE source_file = 'attendance_day02.csv'
UNION ALL
SELECT 'students', COUNT(*) FROM core.students
UNION ALL
SELECT 'lecture_sessions', COUNT(*) FROM core.lecture_sessions
UNION ALL
SELECT 'attendance', COUNT(*) FROM core.attendance;
```

期待値：第2章の状態ならrawは12件のまま、studentsは2件、lecture_sessionsは2件、attendanceは4件。rawの件数が異なっても既知の4組だけならcoreは4件。

## 9. 制約違反を意図的に起こす

ここでは学習用DB内のcore層だけを操作する。成功・失敗にかかわらずデータを残さないよう、psqlで各テストを個別のBEGINとROLLBACKで囲む。

各テストの前に「成功するか」「どの制約が関係するか」を予測し、実行後にエラーを記録する。

### Test A：同じキーの出席を追加

```sql
BEGIN;
INSERT INTO core.attendance
VALUES ('S001', 'L001', DATE '2027-01-05', 'present');
ROLLBACK;
```

### Test B：存在しない学生を登録

```sql
BEGIN;
INSERT INTO core.attendance
VALUES ('S999', 'L001', DATE '2027-01-05', 'present');
ROLLBACK;
```

### Test C：存在しない授業実施回を登録

```sql
BEGIN;
INSERT INTO core.attendance
VALUES ('S001', 'L001', DATE '2027-01-06', 'present');
ROLLBACK;
```

### Test D：許可していない出欠値を登録

既存の行をUPDATEすることで、主キーの重複と切り離してCHECK制約を検証する。

```sql
BEGIN;
UPDATE core.attendance
SET status = 'unknown'
WHERE student_code = 'S001' AND lecture_code = 'L001'
  AND attendance_date = DATE '2027-01-05';
ROLLBACK;
```

### Test E：別日の実施回を登録（正常系）

```sql
BEGIN;
INSERT INTO core.lecture_sessions
VALUES ('L001', DATE '2027-01-06', 90);
INSERT INTO core.attendance
VALUES ('S001', 'L001', DATE '2027-01-06', 'present');

SELECT * FROM core.attendance WHERE student_code = 'S001'
ORDER BY attendance_date, lecture_code;
ROLLBACK;
```

| テスト | 期待される結果 |
| --- | --- |
| A | PK違反（SQLSTATE 23505） |
| B・C | FK違反（23503） |
| D | CHECK違反（23514） |
| E | 成功。ROLLBACK後は元の4件に戻る |

PostgreSQLではトランザクション中にエラーが起きると、そのトランザクションは中断状態になる。次のテストを始める前にROLLBACKする。

### 発展：同日に同一授業コードの授業が2回あるとどうなるか

いまのキーでは区別できない。時限や一意な実施回IDを使うなど、別の設計をER図に描いてみる。実際のテーブル変更は必須ではない。

## 10. JOINで意味のある情報を取得する

次の問いをSQLで表現する。

> 各学生が出席した授業時間は何分か。

まず自分でJOINと集計を書き、参考例と比較する。

```sql
SELECT s.student_code, s.student_name,
       SUM(
           CASE WHEN a.status = 'present'
                THEN ls.duration_minutes ELSE 0 END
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

期待値：

| student_code | student_name | present_minutes |
| --- | --- | ---: |
| S001 | 学生A | 210 |
| S002 | 学生B | 120 |

JOIN条件で日付を省略すると、同じ授業コードが別日に存在した場合に重複結合する危険がある。

今回の集計は、この演習データ内での記録済みの出席時間にすぎない。年間の履修時間や卒業要件の充足判定には、履修登録、科目別の要件、年度、判定ルール、未記録データの扱い等が別途必要となる。

## 11. 製造業への転用（発展）

教育業界の出席実績と製造業の生産・検査実績は業務内容が異なるが、データモデリングの考え方は共通する。

| 教育データ | 製造業での類似する考え方 |
| --- | --- |
| 学生マスター | 品目・設備・作業者などのマスター |
| 授業実施回 | 工程実行や作業指示 |
| 出席実績 | 生産・検査実績 |
| 出席時間の集計 | 稼働時間や生産数量の集計 |

例：ある品目の構成部品を表すBOM（部品表）。

```mermaid
erDiagram
    ITEMS ||--o{ BOM_LINES : parent
    ITEMS ||--o{ BOM_LINES : component

    ITEMS {
        string item_code PK
        string item_name
    }
    BOM_LINES {
        string parent_item_code PK,FK
        string component_item_code PK,FK
        int quantity
    }
```

これは親品目・子品目の組み合わせが一意で、設計変更や複数明細がないと仮定した単純な例。

- 親子に同じ品目が複数の行として登場する場合、何をキーにするべきか。
- 設計変更で部品構成が変わる場合、版や有効期間をどう管理するべきか。
- 親子の参照先が同じ品目マスターであっても、役割が異なるのはなぜか。

BOMの階層展開を行う再帰CTEやグラフDBとの比較は今後の発展題材とする。

## 12. 想起・振り返り

資料を閉じて回答する。

1. データの粒度とは何か。
2. rawのimport_idとcoreの業務キーはどう異なるか。
3. 主キーと外部キーの役割は何か。
4. 複合主キーを選んだ理由は何か。
5. UNIQUEと代理キーはどのような関係があるか。
6. DISTINCTだけで再実行時の重複を防げるか。
7. JOINの条件がキーの一部だけになったら、何が起こり得るか。
8. この設計が成立しなくなる業務上の条件は何か。

`docs/reflections/REFLECTION_03.md` に以下を記録する。

- 実行前の回答と予測
- ER図の設計方針・仮定
- 実際の件数、制約違反のエラー、JOIN結果
- 予測と結果の差
- 製造業に応用できる考え方
- 次章で解決する問題

次章：第4章「データ更新処理とUPSERT」。
同じデータを再投入した場合や、欠席が出席へ訂正された場合に、業務上の一意性を維持しながら更新する方法を学ぶ。

## 参考資料

- PostgreSQL 17 psql：<https://www.postgresql.org/docs/17/app-psql.html>
