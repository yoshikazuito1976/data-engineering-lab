# Data Engineering Tips 02｜Docker・PostgreSQL・Python・pandas

第1章・第2章で実践した操作の早見表。
対象環境：WSL2 / Ubuntu 22.04 / Docker Compose / PostgreSQL 17 / Python 3.10

## 0. 全体構成

```text
WSL2
  Python (.venv)
     └─ pandas / SQLAlchemy / psycopg
              │ TCP/IP 127.0.0.1:15432
              ↓
  Docker Compose
     └─ PostgreSQLコンテナ db:5432
              └─ etl_lab
                   ├─ raw
                   ├─ staging
                   ├─ core
                   └─ mart
```

Pythonの実行環境とPostgreSQLの実行環境は別々である。
PythonからDBを利用するには、PostgreSQLが稼働し、接続可能でなければならない。

## 1. Docker Composeの起動・停止

プロジェクトルートで実行する。

```bash
cd ~/data-engineering-lab

docker compose config --quiet
docker compose up -d --wait
docker compose ps
```

| コマンド | 用途 |
| --- | --- |
| docker compose config --quiet | Compose設定の検証（内容を表示しない） |
| docker compose up -d --wait | コンテナを作成・起動し、正常状態を待つ |
| docker compose ps | 稼働状況の確認 |
| docker compose ps -a | 停止中のコンテナも確認 |
| docker compose logs db | PostgreSQLのログを確認 |
| docker compose stop db | dbコンテナを停止 |
| docker compose start db | 停止中のdbコンテナを起動 |
| docker compose down | コンテナとComposeネットワークを削除（原則Named Volumeは維持） |

注意：docker compose down -v はNamed Volumeも削除するため、DBデータが失われる。
通常の停止や再作成では利用しない。

healthcheckがhealthyになれば稼働確認ができる。ただし、アプリケーションでの実際の認証やSQL実行の確認とは別である。

## 2. PostgreSQLを直接操作する（psql）

### 2.1 対話モード

```bash
docker compose exec db psql -U etl_user -d etl_lab
```

etl_lab=# が表示されたら、SQLを入力できる。

```sql
SELECT version();
SELECT current_database();
SELECT current_user;

SELECT COUNT(*) FROM raw.attendance_import;

SELECT *
FROM raw.attendance_import
ORDER BY import_id;
```

| psqlメタコマンド | 用途 |
| --- | --- |
| \l | データベース一覧 |
| \dn | スキーマ一覧 |
| \dt raw.* | rawスキーマのテーブル一覧 |
| \d raw.attendance_import | 指定テーブルの構造 |
| \pset pager off | 結果表示のページャーを無効にする |
| \q | psqlから退出 |

(END) と表示された場合は q でページャーから抜ける。

### 2.2 ターミナルからSQLを一回実行する

```bash
docker compose exec db psql -U etl_user -d etl_lab \
  -c 'SELECT COUNT(*) FROM raw.attendance_import;'
```

### 2.3 SQLファイルを実行する

プロジェクトルートで実行する。

```bash
docker compose exec -T db psql \
  -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 \
  < sql/001_create_schemas.sql
```

-T は仮想端末を割り当てない指定、< はファイルの内容を標準入力に渡すリダイレクト。
ON_ERROR_STOPはエラー時にpsqlの処理を停止させるが、既に実行された処理を自動で一括ロールバックする指定ではない。

### 2.4 接続方法の違い

| 接続方法 | Host / Port |
| --- | --- |
| docker compose exec db psql（-hなし） | コンテナ内のUnixドメインソケット（通常） |
| ホスト側のPythonまたはpsql | 127.0.0.1:15432 |
| 別のComposeコンテナ | 同じネットワークなら db:5432 |

ホスト側にpsqlクライアントがインストールされている場合、Dockerを経由して起動せず、TCP/IPで直接DBへ接続することもできる。

```bash
psql -h 127.0.0.1 -p 15432 -U etl_user -d etl_lab
```

パスワードを求められたらローカルの.envに記載された値を入力する。
コンテナ内からのソケット接続では、今回の設定でパスワード入力が不要だった。TCP/IP接続と認証方式は異なる場合がある。

ここでいう「直接操作」はpsqlによるDB操作であり、WSL2にPostgreSQLサーバーを直接インストールする方式とは区別する。今回はサーバー自体はDockerで動かしている。

### 2.5 時刻の確認

```sql
SHOW timezone;

SELECT
    NOW() AS utc_time,
    NOW() AT TIME ZONE 'Asia/Tokyo' AS jst_time;
```

今回、PostgreSQLのタイムゾーンはEtc/UTC、WSL2はJSTだった。
時計が9時間ずれているのではなく、同一時刻を別々のタイムゾーンで表示している。

## 3. SQLAlchemyによるDB接続処理の共通化

### 3.1 依存ライブラリ

```text
pandas       : データ加工とDataFrameの入出力
SQLAlchemy   : 接続・SQL実行・トランザクションの管理
psycopg      : PostgreSQL用ドライバー
python-dotenv: .envの設定値の読み込み
```

```bash
cd ~/data-engineering-lab
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### 3.2 共通接続モジュール（src/db.py）

```python
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine

ROOT = Path(__file__).resolve().parents[1]


def make_engine():
    config = dotenv_values(ROOT / ".env")

    required = (
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DB",
    )
    if not all(config.get(key) for key in required):
        raise RuntimeError("Database configuration is missing")

    url = URL.create(
        drivername="postgresql+psycopg",
        username=config["POSTGRES_USER"],
        password=config["POSTGRES_PASSWORD"],
        host="127.0.0.1",
        port=15432,
        database=config["POSTGRES_DB"],
    )
    return create_engine(url)
```

- URL.create：接続情報を個別に指定する。パスワードの手動連結を避けられる。
- create_engine：SQLAlchemyのEngineを生成する。通常、DB接続はconnectなどで実際に必要になった時点で確立される。
- .env：ユーザー名、パスワード、DB名を管理する。GitHubには登録しない。

### 3.3 接続確認

```python
from sqlalchemy import text
from db import make_engine

engine = make_engine()
try:
    with engine.connect() as conn:
        result = conn.execute(text("SELECT current_database(), current_user"))
        print(result.one())
finally:
    engine.dispose()
```

## 4. pandasでデータを読み込む・書き込む

### 4.1 CSV → DataFrame

```python
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "data" / "fixtures" / "attendance_day02.csv"

if not path.is_file():
    raise FileNotFoundError(f"CSV not found: {path}")

df = pd.read_csv(
    path,
    dtype="string",
    keep_default_na=False,
)
df["source_file"] = path.name

print(df)
print(df.shape)
print(df.dtypes)
```

Pathオブジェクトにはname属性があり、ファイル名を取得できる。str型にはname属性はない。
スクリプトの位置から絶対パスを組み立てることで、実行時のカレントディレクトリに依存しなくなる。
上記のパスはsrc/内のスクリプトで使うことを前提とする。
今回は公開可能な架空fixturesを参照している。実運用の入力ファイルはGit管理外のdata/rawなどに置く。

### 4.2 DataFrame → PostgreSQL（src/load_attendance.pyの要点）

事前にsql/003_create_attendance_import.sqlを実行して、raw.attendance_importを作成しておく。

```python
from db import make_engine

# df は前の例で作ったDataFrame
engine = make_engine()

try:
    with engine.begin() as conn:
        df.to_sql(
            name="attendance_import",
            schema="raw",
            con=conn,
            if_exists="append",
            index=False,
        )
finally:
    engine.dispose()
```

| 引数 | 意味 |
| --- | --- |
| name | テーブル名 |
| schema | スキーマ名 |
| con | データベース接続 |
| if_exists="append" | データを追加する |
| index=False | DataFrameのインデックスを列として保存しない |

with engine.begin() は正常終了時にCOMMIT、例外発生時にROLLBACKする。
ただしappendは再投入時の重複を防がない。replaceは既存テーブルを削除・再作成するため、通常の取り込みには使わない。appendも対象テーブルが存在しなければ作成できるため、DDLを先に適用し、格納先を確認する。

### 4.3 PostgreSQL → DataFrame（src/read_attendance.py）

```python
import pandas as pd
from sqlalchemy import text
from db import make_engine

engine = make_engine()

sql = text("""
    SELECT *
    FROM raw.attendance_import
    WHERE status = :status
    ORDER BY import_id;
""")

try:
    with engine.connect() as conn:
        df = pd.read_sql_query(
            sql,
            con=conn,
            params={"status": "present"},
        )
    print(df.to_string(index=False))
    print(f"取得件数: {len(df)}")
finally:
    engine.dispose()
```

- text() と params：SQLと値を分離する（パラメータバインド）。
- engine.connect()：接続を取得する。SELECTなどに使える。書き込みを行う場合は明示的なcommit等が必要となる。今回の書き込みにはengine.begin()を利用した。
- read_sql_query()：SQLの実行結果をDataFrameとして取得する。
- finally：例外が発生しても後処理を実行する。
- engine.dispose()：接続プールを解放する。

## 5. 今回の検証結果

### 5.1 同一CSVの再投入

4行の架空CSVを3回appendした結果、12行となった。
presentを抽出すると9行だった。

```sql
SELECT student_code, lecture_code, attendance_date, COUNT(*)
FROM raw.attendance_import
GROUP BY student_code, lecture_code, attendance_date
HAVING COUNT(*) >= 2;
```

結果は4組、それぞれ3件。import_idが異なっていても、業務上の識別情報が同じレコードが存在する。
raw層の取り込み履歴とcore層の業務上の一意性は区別する。再実行時の重複防止は次章以降の課題。

### 5.2 障害の切り分け

| 観測されたエラー | 原因・確認事項 |
| --- | --- |
| FileNotFoundError | 実行場所、相対パス、ファイルの存在 |
| AttributeError: 'str' object has no attribute 'name' | strとPathオブジェクトの違い |
| KeyboardInterrupt | Ctrl+Cで処理を中断。今回、一時的にpsycopgのimport中に中断した |
| OperationalError / Connection refused | DBの稼働状態、接続先のホスト、ポートなどを確認 |

実験：dbを停止するとPythonから接続できなくなり、再起動後には9件を取得できた。

```bash
docker compose stop db
python src/read_attendance.py

# 復旧
docker compose up -d --wait
python src/read_attendance.py
```

上記はプロジェクトルートから実行する。停止中の接続エラーは意図した結果。

## 6. 想起用チェック

- Dockerとvenvは何を分離するのか。
- psqlのソケット接続とホスト側からのTCP/IP接続の違いは何か。
- create_engine()とconnect()は何が違うか。
- pandasのread_csv()、to_sql()、read_sql_query()のデータの向きはどう違うか。
- begin()によるトランザクション管理だけで再投入の重複を防げるか。
