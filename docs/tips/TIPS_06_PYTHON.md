# TIPS_06_PYTHON｜データ基盤のPythonコードを読む

第2〜6章の src/ 配下のPythonコードを理解するための補足教材。

コードが100行以上になってくると、一行ずつ読む前に「何を担当するファイルか」「どこから実行されるか」「データがどう変わるか」を整理すると読みやすくなる。

目的はコードの暗記ではなく、処理をトレースし、実行結果を予測し、自分で検証できるようになること。

## 1. ファイルごとの責務

| ファイル | 主な役割 |
| --- | --- |
| src/db.py | .envを読み、SQLAlchemyのEngineを生成する。 |
| src/load_attendance.py | CSVを読み、rawへ追記する（第2章）。 |
| src/read_attendance.py | SQLの結果をDataFrameとして読む（第2章）。 |
| src/apply_attendance_batch.py | 台帳管理、厳格な入力検証、rawとcoreの一括更新（第5章）。 |
| src/clean_attendance.py | DataFrameを整形し、採用・重複・拒否を判定する（第6章）。 |
| src/apply_attendance_batch_v2.py | raw、staging、coreをつなぐ新版のパイプライン（第6章）。 |

第6章では新版を利用するが、過去のコードは学習記録として残している。同じファイルを旧版と新版の両方から取り込まない。

## 2. プログラムが実行される順序

実行コマンド：

```bash
cd ~/data-engineering-lab
source .venv/bin/activate
python src/apply_attendance_batch_v2.py attendance_day06.csv
```

```mermaid
flowchart TD
    A[CLIからPythonを起動] --> B[import・定数・関数定義]
    B --> C[main]
    C --> D[引数取得]
    D --> E[read_input]
    E --> F[CSVのDataFrame・SHA-256]
    F --> G[make_engine]
    G --> H[apply_batch]
    H --> I[台帳・rawへの登録]
    I --> J[raw・マスターを読み込む]
    J --> K[clean_rows]
    K --> L[stagingへ登録]
    L --> M[coreへUPSERT]
    M --> N[COMMIT・結果表示]
    N --> O[engine.dispose]
```

上図は未処理の正常なバッチの流れ。同一バッチの再実行時は、台帳の確認でSKIPとなり、rawやstagingの書き込みには進まない。

### importと関数定義

```python
from db import make_engine
from apply_attendance_batch import CLAIM_SQL, COLUMNS, ROOT
from clean_attendance import clean_rows
```

v2は第5章の定数・SQLと、第6章の変換関数を再利用している。import時には対象モジュールのトップレベルのコードが実行される。

```python
if __name__ == "__main__":
    main()
```

この記述があると、ファイルをCLIから直接実行した場合にだけmain()が呼ばれる。別ファイルからimportする場合、関数定義や定数の読み込みは行われるが、main()は実行されない。

注意：第2章のload_attendance.py、read_attendance.pyはトップレベルでDB操作を実行する構成である。関数ライブラリのように不用意にimportしない。今後はmain()や関数に整理する余地がある。

## 3. db.py：接続を共通化する

### PathとROOT

```python
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
```

db.pyが /home/aisyu/data-engineering-lab/src/db.py にあるとき、ROOTは /home/aisyu/data-engineering-lab になる。

- __file__：現在のPythonファイルのパス。
- resolve()：絶対パスに解決する。
- parents[0]：ファイルの親ディレクトリ（src）。
- parents[1]：さらにその親（リポジトリルート）。

カレントディレクトリに依存しにくい構成になる。

```python
config = dotenv_values(ROOT / ".env")
```

.envからキーと値の対応を読み込む。Python上では辞書に近い形で扱える。

```python
required = ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
if not all(config.get(key) for key in required):
    raise RuntimeError("Database configuration is missing")
```

all()は、すべての要素が真と評価されればTrueを返す。ここでは必要な設定値が存在し、空でないことを確認している。

これは接続情報が正しいことを保証するチェックではなく、設定の欠落を検出するチェックである。認証情報そのものはprintしたりGitHubに公開したりしない。

### SQLAlchemyの階層

| オブジェクト | 役割 |
| --- | --- |
| Engine | 接続設定と接続プールを管理する。 |
| Connection | SQLを実行するために確保した接続。 |
| Transaction | 複数のDB操作を一括で確定・取消する作業単位。 |
| Result | SQL実行結果にアクセスするオブジェクト。 |

create_engine()でEngineを作成した時点で、必ずしもDBへの接続が成立しているとは限らない。通常はconnect()やbegin()などで実際の接続を取得する。

今回の接続経路：

```text
Python → SQLAlchemy → psycopg → 127.0.0.1:15432
       → Dockerのポート転送 → PostgreSQL:5432
```

## 4. main()：CLI引数と処理の入り口

```python
parser = argparse.ArgumentParser()
parser.add_argument("filename")
parser.add_argument("--fail", action="store_true")
args = parser.parse_args()
```

次の実行なら、

```bash
python src/apply_attendance_batch_v2.py attendance_day06.csv --fail
```

| 変数 | 値 |
| --- | --- |
| args.filename | "attendance_day06.csv" |
| args.fail | True |

--failを指定しなければargs.failはFalseになる。

```python
df, digest = read_input(args.filename)
engine = make_engine()
try:
    print(apply_batch(engine, df, args.filename, digest, args.fail))
finally:
    engine.dispose()
```

read_input()は2つの値を返し、dfとdigestへアンパックしている。

try/finallyは例外を握りつぶす仕組みではない。正常終了しても例外が発生しても、finallyの処理が実行される。engine.dispose()は接続プールを解放するための処理であり、ロールバックの代わりではない。

## 5. read_input()：CSVとハッシュ

新版では次の処理をしている。

```python
payload = (ROOT / "data" / "fixtures" / filename).read_bytes()
digest = hashlib.sha256(payload).hexdigest()

rows = list(csv.reader(
    StringIO(payload.decode("utf-8-sig"), newline=""),
    strict=True,
))
```

| 変数 | Pythonの型 | 内容 |
| --- | --- | --- |
| filename | str | 入力ファイル名 |
| payload | bytes | ファイルのバイト列 |
| digest | str | SHA-256の16進表記（64文字） |
| rows | list[list[str]] | ヘッダーと明細行 |
| df | pandas.DataFrame | ヘッダーを列名にした明細データ |

ハッシュ計算に用いたバイト列をそのままデコードして読む。改行やBOMを含め、元のバイト列が異なればハッシュも通常異なる。

utf-8-sigは先頭のUTF-8 BOMを取り除ける。csv.readerは引用符などのCSV構造を扱う。strict=Trueは不正なCSV構文を検出する設定だが、各行のカラム数や業務上の正しさまで保証しない。

### スライスとジェネレーター式

```python
if any(len(row) != len(COLUMNS) for row in rows[1:]):
    raise ValueError("CSV内の列数が不正です")

return pd.DataFrame(rows[1:], columns=COLUMNS), digest
```

rows[0]はヘッダー、rows[1:]はヘッダーを除く明細。any()は1件でも条件を満たす行があればTrueになる。

第5章は入力値を厳格にチェックし、不正値があればファイル全体を拒否した。第6章ではファイル構造のチェックと行単位の品質判定を分け、空欄や不正日付もrawに保存する設計に変更した。

## 6. apply_batch()：台帳とトランザクション

```python
params = {
    "source_file": filename,
    "sha256": digest,
    "row_count": len(df),
}
```

SQLに渡す名前付きパラメータの辞書。SQL文字列に値を直接連結せず、次のようにバインドする。

```python
claimed = conn.execute(
    text(CLAIM_SQL), params
).scalar_one_or_none()
```

CLAIM_SQLは第5章で定義したINSERT文で、ON CONFLICT DO NOTHINGとRETURNINGを使う。

- 新規バッチ：RETURNINGでファイル名が返る。
- 台帳に存在：INSERTされず、結果は0行になりNoneが返る。
- 処理済みで同じハッシュ：SKIPする。
- 処理済みで異なるハッシュ：例外を発生させる。

同名のraw行が台帳なしで存在する場合も停止する。旧方式と新方式を混在させないための安全策である。

### SQLAlchemyの結果取得メソッド

| メソッド | 使い方 |
| --- | --- |
| scalar_one() | 厳密に1行の結果から先頭列の値を返す。0行・複数行では例外。 |
| scalar_one_or_none() | 0行ならNone、1行なら先頭列。複数行では例外。 |
| scalars() | 各行の先頭列の値を順に取り出すための結果オブジェクト。 |
| fetchall() | 残りの結果行をすべて取得する。 |

例：SELECT EXISTS(...)は通常1行の真偽値を返すのでscalar_one()で取得する。

### withによるコンテキスト管理

```python
with engine.begin() as conn:
    # 台帳へ登録
    # rawへ登録
    # stagingへ登録
    # coreへUPSERT

    if fail:
        raise RuntimeError("意図的な障害: COMMIT直前")
```

正常にwithブロックを抜けるとCOMMIT、例外が外へ伝わればROLLBACKされる。

returnでブロックを抜けても正常終了としてコンテキスト管理が行われる。したがってSKIPのreturnも、withの管理を無視して終了するわけではない。

pandasのto_sqlにも同一のconnを渡すことが重要。別々の接続で確定されてしまった処理は、このトランザクションの対象にならない。

## 7. DataFrameとSQLをつなぐ

### 書き込み

```python
df.assign(source_file=filename).to_sql(
    name="attendance_import",
    schema="raw",
    con=conn,
    if_exists="append",
    index=False,
)
```

- assign()：source_file列を追加したDataFrameを返す。
- schema/name：書き込むスキーマ/テーブル。
- con：この処理で利用するSQLAlchemy Connection。
- append：既存テーブルへの追加。
- index=False：DataFrameのインデックスをDBのカラムとして書き込まない。

replaceは既存テーブルを置き換える指定なので、制約付きの本番テーブルには安易に使用しない。

### 読み込みとデータ構造

rawにINSERTしたあと、import_idを含む行をpd.read_sqlで取得する。同じトランザクション・接続なので、自分の未確定の変更を参照できる。

```python
student_codes = set(conn.execute(
    text("SELECT student_code FROM core.students")
).scalars())

session_keys = set(tuple(row) for row in conn.execute(
    text("SELECT lecture_code, attendance_date FROM core.lecture_sessions")
))
```

student_codesは文字列の集合、session_keysは（授業コード、日付）のタプルの集合。

```python
from datetime import date

student_codes = {"S001", "S002"}
session_keys = {
    ("L001", date(2027, 1, 5)),
    ("L002", date(2027, 1, 5)),
    ("L001", date(2027, 1, 6)),
}

print("S999" in student_codes)  # False
print(("L001", date(2027, 1, 6)) in session_keys)  # True
```

setにしておけば、存在確認をin演算子で行える。複合キーはタプルで表現する。

今回は少量のマスターをメモリへ読み込む方式。大量のデータや並行更新がある場合は、SQLによるJOIN・トランザクション分離レベル等を検討する。

## 8. clean_attendance.py：変換ロジックを読む

このファイルではデータベースに接続しない。引数としてDataFrameと照合用の集合を受け取り、新しいDataFrameを返す。

| 関数 | 入力 | 出力 |
| --- | --- | --- |
| normalize | 文字列 | NFKC・前後空白除去後の文字列 |
| normalize_code | 文字列・辞書 | 大文字化・別名変換後のコード |
| parse_date | 日付を表す文字列 | dateオブジェクト、またはNone |
| clean_rows | rawのDataFrameとマスター情報 | staging用のDataFrame |

### 辞書と例外処理

```python
return aliases.get(code, code)
```

辞書にコードがある場合は対応値を取得し、なければ元コードを返す。

```python
status = STATUS_MAP.get(normalize(row.status).lower())
```

こちらはデフォルト値を指定していないため、辞書にないstatusはNoneになる。意図が異なることに注意する。

```python
try:
    parsed = date.fromisoformat(candidate)
except ValueError:
    return None
```

日付として無効ならValueErrorを捕まえ、Noneとする。行単位の不正な日付があっても、バッチ全体を障害終了させないための設計である。

### 1行ずつ処理する

```python
for row in raw.sort_values("import_id").itertuples(index=False):
    # row.student_code、row.lecture_code等を参照する
    ...
```

itertuples()はDataFrameの各行をタプル形式で取り出す。今回のように複数列を組み合わせ、複雑な理由判定を行う場合に読みやすい。大量データではベクトル化やSQLによる処理も検討する。

```python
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
```

if/elifなので最初に該当した理由のみが残る。複数の不備をすべて記録したい場合には、理由をリスト等で管理する設計が必要になる。

```python
record = {
    "student_code": student or None,
    "decision": "rejected" if reason else "ready",
}
```

student or None は、空文字ならNone、そうでなければ元の値を返す。後者は条件式で、reasonが空でなければrejected、Noneならreadyとなる。

### recordsからDataFrameを作る

各行の情報を辞書にまとめてrecordsへappendし、最後にDataFrameへ変換する。

```python
records = [
    {"import_id": 1, "decision": "ready", "reason": None},
    {"import_id": 2, "decision": "rejected", "reason": "invalid_date"},
]
stage = pd.DataFrame(records)
```

rawが11件であれば、判定に通る・通らないにかかわらずstageも11件となる。

## 9. groupby・nunique・loc：重複と矛盾の検出

行単位の検証でreadyになったものを比較する。

```python
candidates = stage.loc[stage["decision"].eq("ready")]

for _, group in candidates.groupby(KEY, sort=False):
    if group["status"].nunique() > 1:
        stage.loc[group.index, "decision"] = "rejected"
        stage.loc[group.index, "reason"] = "conflicting_status"
    elif len(group) > 1:
        duplicates = group.index[1:]
        stage.loc[duplicates, "decision"] = "duplicate"
        stage.loc[duplicates, "reason"] = "duplicate_same_fact"
```

- eq("ready")：各行がreadyかどうかを表す真偽値のSeries。
- loc[条件]：条件に合う行を抽出する。
- groupby(KEY)：学生・授業・日付が同じ行をグループ化する。
- for _, group：groupbyの各キーとDataFrameを受け取る。キーそのものはこの処理では使わないので_としている。
- nunique()：異なるstatusの数を数える。
- group.index：元のDataFrameの行ラベル。
- group.index[1:]：最初を除いた重複行のラベル。
- stage.loc[行ラベル, 列名]：元のstageに対して判定結果を書き込む。

この処理で、同じ内容の重複は1件を採用し、出欠の矛盾はグループ全体を保留する。

### DBへ書き込まずに確認する

次の小さな演習でgroupbyの結果を予測してから実行する。

```python
import pandas as pd

df = pd.DataFrame({
    "student_code": ["S001", "S001", "S002", "S002"],
    "status": ["present", "absent", "present", "present"],
})

for key, group in df.groupby("student_code"):
    print(key, len(group), group["status"].nunique())
```

期待値：

```text
S001 2 2
S002 2 1
```

これは概念確認のために学生コードだけでグルーピングした簡略例。実際の出席データは学生・授業・日付の複合キーを用いる。

## 10. 第6章の変換を単体でトレースする

リポジトリルートで実行する。既存のスクリプトやDBは更新しない。

```bash
source .venv/bin/activate
PYTHONPATH=src python - <<'PY'
from datetime import date
from pathlib import Path
import pandas as pd

from clean_attendance import clean_rows

raw = pd.read_csv(
    Path("data/fixtures/attendance_day06.csv"),
    dtype="string",
    keep_default_na=False,
)
raw.insert(0, "import_id", range(1, len(raw) + 1))

student_codes = {"S001", "S002"}
session_keys = {
    ("L001", date(2027, 1, 5)),
    ("L002", date(2027, 1, 5)),
    ("L001", date(2027, 1, 6)),
}

stage = clean_rows(raw, student_codes, session_keys)

print(stage.to_string(index=False))
print(stage["decision"].value_counts())
PY
```

PYTHONPATH=srcは、今回のPython実行に限ってsrcをimportの検索対象に追加する。

この例では実DBのimport_idやマスターを取得せず、テスト用にそれらを用意している。本番に登録しない。期待値はready3件、duplicate1件、rejected7件。

### トレース課題

一度に11件を追う必要はない。まずは1行目だけを次の順に追う。

| 処理 | 予測する値 |
| --- | --- |
| raw.student_code | " s001 " |
| normalize_code後 | "S001" |
| parse_date後 | date(2027, 1, 5) |
| STATUS_MAPによる変換後 | "present" |
| マスター照合 | 存在する |
| 行単位の判定 | ready |
| 同じキーの2行目と比較後 | 1行目ready、2行目duplicate |

その後、8・9行目の矛盾でreadyからrejectedに変わる流れを追う。

## 11. coreへの反映と実行結果の意味

v2のUPSERT_SQLは、rawとstagingをimport_idでJOINし、対象ファイルのreadyだけをcoreへ反映する。

```python
changed = conn.execute(text(UPSERT_SQL), params).fetchall()
counts = stage["decision"].value_counts()
```

| 値 | 今回の期待値 |
| --- | ---: |
| len(raw) | 11 |
| len(stage) | 11 |
| counts.get("ready", 0) | 3 |
| counts.get("duplicate", 0) | 1 |
| counts.get("rejected", 0) | 7 |
| len(changed) | 2 |

readyが3件、変更が2件である理由：1件は既存のcoreと同じ内容であり、IS DISTINCT FROM付きUPSERTが変更を行わないため。

最後に、counts.get("ready", 0)は分類が1件もない場合でも0を返す。ログ出力が成立しやすくなる。

## 12. 今後のコードの改善点

- ファイル・CSV構造エラー、業務上の拒否、DB例外を区別する。
- 辞書・品質ルールを承認管理できるテーブルや設定へ移す。
- 最初の理由だけでなく、必要に応じて複数の問題を記録する。
- 同一バッチ内だけでなく、別バッチ間の新旧・訂正順序も検討する。
- printによる記録からloggingへ発展させる。
- ロジックを小さい関数に分割し、pytestで自動的に検証する。

長いコードを短くすること自体が目的ではない。責務を分け、入力・出力と例外時の動作を明確にし、変更しても検証できる状態にすることが目的である。

## 13. 想起問題

1. CLIから直接実行した場合とimportした場合では、main()の呼び出しはどう異なるか。
2. Engine、Connection、Transactionの違いは何か。
3. read_input()が返す2つの値は何か。
4. なぜ全スキーマへの書き込みで同じconnを使用するのか。
5. setとtupleはどのような目的で使われているか。
6. groupby、nunique、locが重複と矛盾の検出にどう関わるか。
7. clean_rows()をDB接続から独立させるメリットは何か。

次の第7章では、最後の問いをpytestによる単体テストとCIにつなげる。
