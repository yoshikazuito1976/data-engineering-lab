# 第2章｜Pythonによるデータベース連携

## 1. 今回の目的

PythonとPostgreSQLを接続し、CSVから読み込んだデータをデータベースに格納・抽出する。
単にコードを動かすのではなく、接続経路、ライブラリの役割、データの入出力を説明できるようにする。

**学習時間の目安：90〜120分**

- 前提：第1章のPostgreSQL環境（WSL2 / Docker Compose）が動作している。
- Python 3.10、pandasの基礎、SQLの基礎は習得済みとする。
- 今回の必須範囲は、接続・CSV取込・SELECT・再投入の観察。
- 本格的なキー設計、UPSERT、トランザクションの障害復旧、名寄せは第3章以降で扱う。

## 2. トレース前の問い

資料を読み進める前に、次の問いに自分の知識で答えてみる。

1. PythonはPostgreSQLのデータファイルを直接書き換えるのか。それとも別の仕組みで処理するのか。
2. WSL2上のPythonからPostgreSQLへ接続するとき、ポート15432と5432のどちらを利用するのか。
3. pandasだけで任意のデータベースと通信できるのか。
4. 同一のCSVファイルを2回取り込んだ場合、何が起こるか。

回答は後から検証する。最初から正解を求めない。

## 3. データベース接続の仕組み

```text
WSL2（ホスト）
  Python
     |
  pandas / SQLAlchemy
     |
  psycopg（PostgreSQLドライバー）
     |
  TCP/IP 127.0.0.1:15432
     |
  Dockerによるポートマッピング
     |
  PostgreSQLコンテナ :5432
     |
  etl_lab データベース
     +-- raw
     +-- staging
     +-- core
     +-- mart
```

第1章では、コンテナ内のpsqlでPostgreSQLに接続した。
今回はコンテナ外のWSL2上でPythonを実行するため、ホスト側に公開した15432番ポートを経由する。

| 構成要素 | 役割 |
| --- | --- |
| pandas | CSVの読み込み、DataFrameの操作、SQLデータの入出力 |
| SQLAlchemy | DB接続、SQLの実行、接続・トランザクションの管理 |
| psycopg | PostgreSQLとの通信を担当するPython用ドライバー |
| python-dotenv | .envファイルから設定値を読み込む |
| PostgreSQL | SQLの解釈・実行、データの格納、制約の適用 |

SQLAlchemyを使わず、psycopgだけで直接SQLを実行することもできる。
今回は、pandasとの連携や今後のETL実装を考慮してSQLAlchemyを採用する。
抽象化によって扱いやすくなる一方で、接続やトランザクションの挙動を理解する必要がある。

### 接続情報

| 項目 | 値 |
| --- | --- |
| Host | 127.0.0.1 |
| Port | 15432（WSL2側） |
| PostgreSQL内部のPort | 5432 |
| Database | etl_lab |
| User | etl_user |
| Password | ローカルの.envに保存 |

注意：別のComposeコンテナから接続する構成なら、通常はサービス名 db と5432番を使う。今回はPythonをWSL2側で実行する。

## 4. Pythonの仮想環境

Pythonの依存ライブラリをプロジェクト単位で分離するためにvenvを利用する。

```bash
cd ~/data-engineering-lab
python3 -m venv .venv
source .venv/bin/activate
python -m pip --version
```

venvが作成できない場合は、Ubuntuでpython3-venvが導入されているか確認する。未導入の場合は、必要に応じて次を実行する。

```bash
sudo apt install python3-venv
```

プロジェクトルートにrequirements.txtを作成する。

```text
pandas>=2.2,<3
SQLAlchemy>=2.0,<3
psycopg[binary]>=3.2,<4
python-dotenv>=1,<2
```

Python 3.10を維持するため、今回はpandasの2系を利用する。上記は互換性を意識したバージョン範囲であり、完全に同じ依存関係を保証する固定バージョンではない。

```bash
python -m pip install -r requirements.txt
python -m pip check
```

仮想環境の確認：

```bash
which python
python -c "import pandas, sqlalchemy, psycopg, dotenv; print('Import OK')"
```

**トレース問題：** Dockerとvenvは、それぞれ何を分離しているのか。なぜ今回Pythonをコンテナに入れず、WSL2上のvenvで動かすのか。

## 5. 接続処理を読む

src/db.py に接続処理を定義する例。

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

### コードを一行ずつ追う

- Path：ファイルの位置を基準にプロジェクトルートを特定する。
- dotenv_values：.envから設定を辞書として読み込む。
- required：必要な設定値が欠けていないか確認する。
- URL.create：接続先を構造化して指定する。パスワードを手作業でURLに連結しなくてよい。
- create_engine：接続管理用のEngineを作成する。通常、実際のDB接続は必要になったときに確立される。

認証情報をコードに直接書かない。パスワードや接続URL全体は出力・コミットしない。学習用DBのetl_userは初期構築時の管理ユーザーであり、本番運用では用途に応じた最小権限のユーザーを用意する。

### トレース課題

実行前に、次の結果を予測する。

- make_engine()を呼ぶだけで、接続先が正しいか確認できるのか。
- ポートを5432に変更すると、目的のDBに接続できるか。
- .envが存在しない場合、どの部分でエラーになるか。

## 6. 接続確認プログラム

src/check_db.py を作成するための見本。

```python
from sqlalchemy import text
from db import make_engine

engine = make_engine()

try:
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT
                current_database() AS database_name,
                current_user AS user_name
        """))
        print(dict(result.mappings().one()))
finally:
    engine.dispose()
```

プロジェクトルートで実行する。

```bash
docker compose up -d --wait
python src/check_db.py
```

期待される結果：

```text
{'database_name': 'etl_lab', 'user_name': 'etl_user'}
```

ここまでで、PythonからTCP/IP経由で目的のPostgreSQLに接続できることを確認できる。

## 7. CSVからraw層へのデータ取り込み

今回は、完全に架空の出席データ4件を取り込む。実際の学校の帳票や命名規則は使用しない。

data/fixtures/attendance_day02.csv を作成する（学習用サンプルとしてGit管理する）。

```csv
student_code,lecture_code,attendance_date,status
S001,L001,2027-01-05,present
S002,L001,2027-01-05,absent
S001,L002,2027-01-05,present
S002,L002,2027-01-05,present
```

```bash
mkdir -p data/fixtures data/raw
cp data/fixtures/attendance_day02.csv data/raw/attendance_day02.csv
```

fixturesは再現用の架空データ、rawディレクトリはローカルの入力ファイル領域として使い分ける。

### データベース側の格納先

sql/003_create_attendance_import.sql に、次の学習用DDLを記述する。

```sql
CREATE TABLE IF NOT EXISTS raw.attendance_import (
    import_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_code TEXT NOT NULL,
    lecture_code TEXT NOT NULL,
    attendance_date TEXT NOT NULL,
    status TEXT NOT NULL,
    source_file TEXT NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

```bash
docker compose exec -T db psql -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 < sql/003_create_attendance_import.sql
```

raw層のため、まず文字列として受け入れる。日付の型変換、コードの統一、業務上のキーや制約は後の章で行う。
import_idは取り込み行を識別するキーであり、出席記録の業務上の識別子とは異なる。
今回は元CSVも保持するが、実務の完全なRawアーカイブや取得履歴管理を実現するものではない。

### pandasでCSVを読む（既習事項）

```python
import pandas as pd

df = pd.read_csv(
    "data/raw/attendance_day02.csv",
    dtype="string",
    keep_default_na=False,
)
print(df)
print(df.dtypes)
```

**予測：** 4行・4列となるか。日付も文字列になっているか。欠損と空文字はどう扱われるか。

### DataFrameからPostgreSQLへ書き込む

以下のコード断片を読み、src/load_attendance.py を自分で作る。
実装に必要なimport、パス、Engineの生成、例外時の後処理は前の見本を参考にする。

```python
df["source_file"] = path.name

with engine.begin() as conn:
    df.to_sql(
        name="attendance_import",
        schema="raw",
        con=conn,
        if_exists="append",
        index=False,
    )
```

| 引数・処理 | 意味 |
| --- | --- |
| schema | 書き込み先のスキーマ |
| name | テーブル名 |
| con | SQLAlchemyの接続 |
| if_exists="append" | 既存テーブルに行を追加する |
| index=False | DataFrameのインデックスをDBの列として書き込まない |
| engine.begin() | トランザクションを開始し、正常終了でcommit、例外でrollback |

事前にDDLを適用したことを確認する。to_sqlはappendでも対象テーブルが存在しない場合にテーブルを作成できるため、DDLによる設計を省略しない。
replaceは既存テーブルを削除して再作成するため、学習基盤の通常の取り込みには使わない。

## 8. データを抽出する

まずpsqlから確認する。

```bash
docker compose exec db psql -U etl_user -d etl_lab \
  -c 'SELECT * FROM raw.attendance_import ORDER BY import_id;'
```

Pythonから抽出する見本（src/read_attendance.pyの参考）。

```python
import pandas as pd
from sqlalchemy import text

from db import make_engine

engine = make_engine()
try:
    with engine.connect() as conn:
        df = pd.read_sql_query(
            text("""
                SELECT student_code, lecture_code, attendance_date, status
                FROM raw.attendance_import
                WHERE status = :status
                ORDER BY import_id
            """),
            conn,
            params={"status": "present"},
        )
        print(df)
finally:
    engine.dispose()
```

SQL文字列と値を分離するパラメータバインドを使っている。文字列連結でWHERE条件を組み立てる方法とは異なる。

**実行前の問い：** 初回取り込み後、presentの抽出結果は何件になるか。PythonのDataFrameとpsqlの取得結果が一致するか。

## 9. 意図的な再投入テスト

今回の取り込みはappendであり、再実行時の重複防止はまだ実装していない。

1. 空の学習用テーブルに初回投入し、行数を確認する。
2. 同じCSVをもう一度投入する前に、行数と重複件数を予測する。
3. 再投入し、COUNT(*)とGROUP BYで予測を検証する。
4. 見つけた問題と、なぜimport_idだけでは業務上の重複を防げないのかを記録する。

```sql
SELECT COUNT(*) FROM raw.attendance_import;
```

発展：student_code・lecture_code・attendance_dateの組み合わせごとに行数を調べ、2行以上ある組み合わせを抽出するSQLを自力で作成する。

raw層に重複データを保存すること自体が常に誤りとは限らない。監査目的の履歴保存と、業務上の一意な最新状態を提供するcore層の設計を区別する必要がある。
ここでは、同じバッチを無条件に追加すると行数が増えることを観察する。

リセットが必要なときのみ、対象が学習用のraw.attendance_importであることを確認して次を実行する（テーブルの全データが削除されるため通常は実行不要）。

```sql
TRUNCATE TABLE raw.attendance_import RESTART IDENTITY;
```

他のテーブルやVolumeは削除しない。

## 10. 実装課題・達成基準

### 最低到達

- .venvを作成し、必要なライブラリをインストールできる。
- Pythonから目的のDBへ接続できる。

### 標準到達

- CSVを読み込み、設計済みテーブルへ4行を格納できる。
- SQLとpandasで抽出して、件数を確認できる。
- 2回目の取り込みで何が起こるかを説明できる。

### 発展到達

- 接続障害を切り分け、原因を特定できる。
- 業務上の重複をSQLで発見し、次のキー設計につなげられる。
- 自分のコードと依存関係、実行手順をGitで再現可能にできる。

## 11. 想起・振り返り

資料を閉じて、次の問いに自分の言葉で答える。

1. pandas、SQLAlchemy、psycopgは何を担っているか。
2. 第1章のpsql接続と、今回のPython接続はどう違うか。
3. なぜ.envを使い、requirements.txtをGitで管理するのか。
4. create_engineとconnectは何が異なるか。
5. appendとreplaceの違いは何か。
6. import_idが異なる行でも、業務上は重複と判断できるのはなぜか。
7. 同じ入力を再投入したときにデータが増えないようにするため、どのような設計が必要か。

今回の検証ログをdocs/reflections/REFLECTION_02.mdに記録する。

- 予測
- 実行結果
- 予測と結果の差
- 発生したエラーと原因
- 学んだ技術の採用理由とトレードオフ
- 次章で解決すべき課題

## 参考資料

- pandas：<https://pandas.pydata.org/pandas-docs/version/2.3/reference/api/pandas.DataFrame.to_sql.html>
- SQLAlchemy 2.0：<https://docs.sqlalchemy.org/en/20/core/engines.html>
- Psycopg 3：<https://www.psycopg.org/psycopg3/docs/basic/install.html>
- PostgreSQL 17：<https://www.postgresql.org/docs/17/>
