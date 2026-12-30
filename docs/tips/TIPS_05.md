# TIPS_05｜PostgreSQLのトランザクション分離レベル

第5章「トランザクションと冪等性」の補足。

複数の利用者やETL処理が同時にデータベースへアクセスするとき、あるトランザクションから別のトランザクションの変更がどのように見えるかを制御するのが分離レベル（Isolation Level）である。

ACIDの **I（Isolation：独立性）** に該当する。

## 1. 4つの分離レベル

SQL標準で定義される分離レベルは4種類。まず、どのような読み取りの問題が起こるかを整理する。

| 現象 | 意味 |
| --- | --- |
| Dirty Read（ダーティリード） | 別のトランザクションがまだCOMMITしていない変更を読み取る。 |
| Non-repeatable Read（非反復可能読み取り／ファジーリード） | 同一トランザクション内で同じ行を読み直すと値が異なる。 |
| Phantom Read（ファントムリード） | 同じ検索条件で再取得すると、他の処理によって該当する行の集合が変わっている。 |
| Serialization Anomaly（直列化異常） | 並行処理した結果が、各トランザクションを何らかの順番で1つずつ実行した場合の結果と一致しない。 |

### SQL標準とPostgreSQLの違い

| 分離レベル | ダーティリード | 非反復可能読み取り | ファントムリード | 直列化異常 |
| --- | --- | --- | --- | --- |
| READ UNCOMMITTED | 標準では許容・PGでは防止 | 起こりうる | 起こりうる | 起こりうる |
| READ COMMITTED | 防止 | 起こりうる | 起こりうる | 起こりうる |
| REPEATABLE READ | 防止 | 防止 | 標準では許容・PGでは防止 | 起こりうる |
| SERIALIZABLE | 防止 | 防止 | 防止 | 防止 |

PostgreSQL 17では **READ COMMITTEDがデフォルト**。

PostgreSQLのREAD UNCOMMITTEDはREAD COMMITTEDと同じ動作をする。また、REPEATABLE READはSQL標準が要求する最低限の保証より強く、ファントムリードも防ぐ。したがって、PostgreSQLでは4つの名前に対して実質3種類の分離動作を提供する。

## 2. MVCCとスナップショット

PostgreSQLはMVCC（Multi-Version Concurrency Control：多版型同時実行制御）により、行の複数の版を管理する。

更新によって行の新しい版を作り、各トランザクションは自分に許された版を参照する。これにより、通常のSELECTは別の接続による未確定UPDATEの終了を待たずに、確定済みの版を読み取れる場合が多い。

| 分離レベル | 通常のSELECTが参照するスナップショット |
| --- | --- |
| READ COMMITTED | SQL文の開始時点ごとに取得する。 |
| REPEATABLE READ | トランザクション内の最初の通常のSQL文で取得し、その後は同じスナップショットを利用する。 |
| SERIALIZABLE | REPEATABLE READ相当の読み取りに加え、直列化できない競合を検出する。 |

いずれも自分自身のトランザクションによる変更は見える。

分離レベルが高いからといって、すべての処理が物理的に一列に並ぶわけではない。SERIALIZABLEでも並行実行できるが、結果の整合性を保証できない場合には処理が失敗する。

## 3. 分離レベルを確認・設定する

psqlに接続する。

```bash
cd ~/data-engineering-lab
docker compose up -d --wait
docker compose exec db psql -U etl_user -d etl_lab
```

現在とデフォルトの分離レベルを確認する。

```sql
SHOW transaction_isolation;
SHOW default_transaction_isolation;
```

期待する表示（設定を変更していなければ）：

```text
 read committed
```

特定のトランザクションだけ分離レベルを変更する場合：

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ;

SHOW transaction_isolation;

ROLLBACK;
```

または：

```sql
BEGIN;
SET TRANSACTION ISOLATION LEVEL SERIALIZABLE;
-- ここから通常のSELECTやUPDATEを実行する
ROLLBACK;
```

SET TRANSACTIONによる分離レベルの指定は、データを読み書きする最初のSQL文より前に行う。上記のような指定なら、トランザクション終了後はセッションのデフォルトに戻る。

## 4. 実験の準備：psqlを2つ開く

想定時間：30〜45分（1・2・3の理解、実験A・Bを必須とする。C・Dは発展）。

WSL2のターミナルを2つ開き、それぞれ同じPostgreSQLに接続する。以下ではセッションA、セッションBと呼ぶ。

```bash
cd ~/data-engineering-lab
docker compose exec db psql -U etl_user -d etl_lab
```

両方で実行する。

```sql
SELECT pg_backend_pid();
```

異なるPIDが表示されれば、別の接続である。

セッションAだけで、実験専用のスキーマと架空の部品在庫テーブルを準備する。通常のpsql自動コミット状態で実行する。既存のraw、staging、core、martには手を加えない。

```sql
CREATE SCHEMA isolation_lab_05;

CREATE TABLE isolation_lab_05.inventory (
    item_code TEXT PRIMARY KEY,
    quantity INTEGER NOT NULL CHECK (quantity >= 0)
);

INSERT INTO isolation_lab_05.inventory
VALUES ('P001', 100);
```

すでに同名のスキーマが存在する場合は、前回の演習用か確認してから進める。確認せず削除・上書きしない。

各実験では、記載した順番にAとBを切り替え、実行前に結果を予測する。結果が違ったときは、どちらのセッションでCOMMITしたか、分離レベルが設定されているかを確認する。

## 5. 実験A｜READ COMMITTED

問い：未確定の変更は見えないとして、別の接続がCOMMITした後も同じ値を読み続けるだろうか。

**手順1：セッションA**

```sql
BEGIN ISOLATION LEVEL READ COMMITTED;

SELECT * FROM isolation_lab_05.inventory
ORDER BY item_code;
```

100個の部品P001が1行表示される。

**手順2：セッションB**

```sql
BEGIN;

UPDATE isolation_lab_05.inventory
SET quantity = 80
WHERE item_code = 'P001';

INSERT INTO isolation_lab_05.inventory
VALUES ('P002', 50);

-- ここではまだCOMMITしない
```

**手順3：セッションA**

```sql
SELECT * FROM isolation_lab_05.inventory
ORDER BY item_code;
```

P001の値は100のまま、P002も表示されない。未確定の変更が見えないため、ダーティリードは起きていない。

**手順4：セッションB**

```sql
COMMIT;
```

**手順5：セッションA**

```sql
SELECT * FROM isolation_lab_05.inventory
ORDER BY item_code;

COMMIT;
```

期待する結果：

| item_code | quantity |
| --- | ---: |
| P001 | 80 |
| P002 | 50 |

同一トランザクションにもかかわらずP001の値が変化した（非反復可能読み取り）。さらに同じSELECTの対象行が増えた（ファントムリード）。

READ COMMITTEDではSQL文ごとにスナップショットを取得するためである。

## 6. 実験B｜REPEATABLE READ

問い：実験Aと同じ変更を行った場合、セッションAからは何が見えるだろうか。

**初期状態への復元：セッションB**

実験AのA・Bがともに終了していることを確認してから実行する。

```sql
BEGIN;
DELETE FROM isolation_lab_05.inventory
WHERE item_code = 'P002';
UPDATE isolation_lab_05.inventory
SET quantity = 100
WHERE item_code = 'P001';
COMMIT;
```

**手順1：セッションA**

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ;

SELECT * FROM isolation_lab_05.inventory
ORDER BY item_code;
```

**手順2：セッションB**

```sql
BEGIN;

UPDATE isolation_lab_05.inventory
SET quantity = 80
WHERE item_code = 'P001';

INSERT INTO isolation_lab_05.inventory
VALUES ('P002', 50);

COMMIT;
```

**手順3：セッションA**

```sql
SELECT * FROM isolation_lab_05.inventory
ORDER BY item_code;

COMMIT;

SELECT * FROM isolation_lab_05.inventory
ORDER BY item_code;
```

期待する結果：

| セッションAの操作 | P001の数量 | P002 |
| --- | ---: | --- |
| 最初のSELECT | 100 | 見えない |
| BのCOMMIT後、AのCOMMIT前 | 100 | 見えない |
| AのCOMMIT後の新しいSELECT | 80 | 50 |

REPEATABLE READでは、別のトランザクションがCOMMITしても参照中のスナップショットは変わらない。PostgreSQLではファントムリードも起きない。

注意：REPEATABLE READで別の処理が更新した行を自分が更新しようとした場合、直列化失敗（SQLSTATE 40001）が発生することがある。単に古い値で更新できるという意味ではない。

### 実験AとBの比較

| 時点 | READ COMMITTED | REPEATABLE READ |
| --- | --- | --- |
| Aが最初に読む | P001=100 | P001=100 |
| Bが変更を確定する | P001=80、P002=50 | 同左 |
| Aが読み直す | 80、新規行あり | 100、新規行なし |
| AがCOMMIT後、新たに読む | 80、新規行あり | 80、新規行あり |

## 7. 実験C（発展）｜SERIALIZABLEと直列化異常

現場の例：同じ工程を担当する2名の作業者がいる。業務ルールは「少なくとも1名が担当中の状態を維持すること」。

作業者ごとの主キーやCHECK制約があっても、複数行にまたがる業務ルールはそれだけでは守れないことがある。

**セッションAで準備する（トランザクション終了後）**

```sql
CREATE TABLE isolation_lab_05.workers (
    worker_code TEXT PRIMARY KEY,
    on_duty BOOLEAN NOT NULL
);

INSERT INTO isolation_lab_05.workers VALUES
('W001', TRUE),
('W002', TRUE);
```

以下の順序を試す。実験中のSELECTで2人担当中なら、自分だけ担当を外れてよいという判定を行ったものとする。

| 順序 | セッションA | セッションB |
| --- | --- | --- |
| 1 | BEGIN ISOLATION LEVEL REPEATABLE READ; | |
| 2 | SELECT COUNT(*) FROM isolation_lab_05.workers WHERE on_duty; | |
| 3 | | BEGIN ISOLATION LEVEL REPEATABLE READ; |
| 4 | | SELECT COUNT(*) FROM isolation_lab_05.workers WHERE on_duty; |
| 5 | UPDATE isolation_lab_05.workers SET on_duty = FALSE WHERE worker_code = 'W001'; | |
| 6 | | UPDATE isolation_lab_05.workers SET on_duty = FALSE WHERE worker_code = 'W002'; |
| 7 | COMMIT; | |
| 8 | | COMMIT; |

終了後に確認する。

```sql
SELECT * FROM isolation_lab_05.workers ORDER BY worker_code;
SELECT COUNT(*) FROM isolation_lab_05.workers WHERE on_duty;
```

REPEATABLE READでは両方のトランザクションが2人いると判断して、自分の担当を外すことができてしまう。異なる行を書き換えているため、両方COMMITでき、担当者は0人になる。この直列化異常は「Write Skew」と呼ばれる。

A・Bを終了してから片方のセッションで初期化する。

```sql
UPDATE isolation_lab_05.workers SET on_duty = TRUE;
```

上の手順を、今度は **両方のBEGINをBEGIN ISOLATION LEVEL SERIALIZABLE; に変更して**実行する。

期待する結果：どちらか一方が直列化失敗（SQLSTATE 40001）でエラーになり、両方が正常にCOMMITする状態を防ぐ。エラーの発生箇所はUPDATEまたはCOMMITなどの場合があり、どちらのセッションが失敗するかは固定されない。

エラーになった側はROLLBACKして終了する（COMMIT時にすでに取り消されていれば、ROLLBACKで警告が出ることがある）。担当者数を確認する。今回の手順で一方が正常終了すれば担当者数は1人となる。

実務では失敗したトランザクションを最初から再実行し、現在の担当者数を改めて確認する。以前の判定結果だけを使ってUPDATEを再実行してはいけない。

## 8. 実験D（発展）｜行ロックとSELECT FOR UPDATE

分離レベルとは別に、同じ行を変更しようとする処理を制御する行ロックがある。

例えば、在庫数量を取得し、その値から出庫数を計算して後から更新する処理では、途中で別の処理が在庫を変える可能性がある。

読み取った行をロックする例：

```sql
BEGIN;

SELECT quantity
FROM isolation_lab_05.inventory
WHERE item_code = 'P001'
FOR UPDATE;

-- 在庫を確認してから更新する
UPDATE isolation_lab_05.inventory
SET quantity = quantity - 10
WHERE item_code = 'P001'
  AND quantity >= 10;

COMMIT;
```

別のセッションが同じ行を更新しようとすると、通常は先行トランザクションの終了を待つ。普通のSELECTまで必ず待たされるわけではない。

数量の増減だけなら、上記UPDATEのように現在のquantityを利用し、条件付きで1文の更新を行うことも選択肢になる。アプリケーションでは更新件数0件の場合も処理する必要がある。

ロックを長時間保持すると後続処理が待たされる。複数の行・テーブルを異なる順番でロックするとデッドロックの可能性もある。

## 9. 第5章のPythonコードとの関係

第5章では、以下のようにバッチ台帳、rawへのINSERT、coreへのUPSERTを同一トランザクションで実行する。

```python
with engine.begin() as conn:
    # 台帳 → raw → core の一括更新
    ...
```

これは主に原子性（Atomicity）を利用する設計である。通常、PostgreSQLのデフォルト設定に従ってREAD COMMITTEDで動作する。

必要に応じて、トランザクション開始前に分離レベルを指定できる。SQLAlchemyでは、既存のengineから実行オプション付きengineを取得する方法がある。

```python
from sqlalchemy import text
from db import make_engine

engine = make_engine()

try:
    report_engine = engine.execution_options(
        isolation_level="REPEATABLE READ"
    )

    with report_engine.begin() as conn:
        level = conn.execute(
            text("SHOW transaction_isolation")
        ).scalar_one()
        print(level)
        # 同じスナップショットで複数の集計SQLを実行する
finally:
    engine.dispose()
```

REPEATABLE READやSERIALIZABLEで書き込み処理を行う場合、SQLSTATE 40001等に備える。再試行回数の上限を設けたうえで、失敗したSQLだけでなくトランザクション全体をやり直す設計が必要になる。業務上の不正データなど、再試行しても直らないエラーまで無条件で繰り返してはいけない。

## 10. 実務での使い分け

| 業務 | 選択肢 | 理由・注意点 |
| --- | --- | --- |
| 日次のETL、通常のUPSERT | READ COMMITTED | 主キー、バッチ管理、トランザクションと組み合わせる。実際の競合がある場合は追加検討する。 |
| 複数SQLからなる学生・在庫の集計レポート | REPEATABLE READ | 集計中に別の接続が更新しても、参照する時点をそろえられる。長時間の実行は避ける。 |
| 複数行にまたがる厳密な業務ルール | SERIALIZABLE、または適切なロック等 | 並行処理の判定が矛盾しないよう設計する。競合時は再試行が必要。 |

分離レベルを上げればよいというものではない。どの競合を防ぐ必要があるか、処理時間、同時実行数、再実行設計などを踏まえて選択する。

**特に重要な区別**

- トランザクション：処理途中の不整合を防ぐ。
- 分離レベル：並行トランザクションによる不整合や読み取りの差を制御する。
- 冪等性：同じバッチを再実行しても意図した結果が変わらないようにする。
- データ品質：記録が実際の業務上の事実やルールに合っているかを確認する。

分離レベルだけで、古い出席記録による上書き、実測値そのものの誤り、バッチの二重登録などを自動的に解決することはできない。

## 11. 後片付けと振り返り

A・Bの両方で未終了のトランザクションがあればROLLBACKする。

今回自分で作成した専用スキーマであることを確認してから、片方のセッションだけで実行する。

```sql
DROP TABLE IF EXISTS isolation_lab_05.workers;
DROP TABLE IF EXISTS isolation_lab_05.inventory;
DROP SCHEMA isolation_lab_05;
```

通常の学習用スキーマ・出席データは変更していない。

資料を閉じて、次の問いに自分の言葉で答える。

1. READ COMMITTEDとREPEATABLE READでは、他の接続がCOMMITしたあと何が異なるか。
2. PostgreSQLではREAD UNCOMMITTEDがなぜ実質READ COMMITTEDと同じか。MVCCと関連付けて考える。
3. SERIALIZABLEでもエラー処理・再実行が必要な理由は何か。
4. BIレポートの集計結果を複数SQLで取得する場合、どのように同一時点の整合性を守るか。
5. 第5章の冪等性を実装する処理に対して、分離レベルだけでは解決できない問題は何か。

## 参考

- [PostgreSQL 17公式：Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html)
- [PostgreSQL 17公式：SET TRANSACTION](https://www.postgresql.org/docs/17/sql-set-transaction.html)
- [PostgreSQL 17公式：Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html)
- [SQLAlchemy 2.0公式：Setting Transaction Isolation Levels](https://docs.sqlalchemy.org/en/20/core/connections.html#setting-transaction-isolation-levels-including-dbapi-autocommit)
