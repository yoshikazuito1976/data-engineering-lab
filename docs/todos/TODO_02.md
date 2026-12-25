# 第2章 TODO｜Pythonによるデータベース連携

## Goal / 到達目標

PythonからPostgreSQLに接続し、架空CSVをraw層へ取り込み、SQLとpandasで抽出できるようにする。
処理を実行する前に結果を予測し、再投入時の問題を理解する。

- 想定時間：90〜120分
- 学習資料：[LESSON_02.md](../lessons/LESSON_02.md)
- 使用するデータは完全に架空のものに限る。

## TODO

### 1. 理解・予測

- [ ] 学習資料を読み、接続経路を自分の言葉で説明する。
- [ ] pandas・SQLAlchemy・psycopgの役割を説明する。
- [ ] ホスト側15432番とコンテナ内5432番の違いを整理する。
- [ ] 資料冒頭の4つの問いに、実行前の予測を記録する。

### 2. Python仮想環境

- [ ] WSL2のプロジェクトルートで.venvを作成・有効化する。
- [ ] requirements.txtを作成する。
- [ ] ライブラリをインストールし、pip checkとimportで確認する。
- [ ] .venvが.gitignoreで除外されていることを確認する。

### 3. PostgreSQLへの接続

- [ ] src/db.pyに接続処理を実装する。
- [ ] ローカルの.envからDB設定を読み込む。
- [ ] src/check_db.pyを作成する。
- [ ] 接続先DBとユーザーをSQLで確認する。
- [ ] コードにパスワードを直接記載していないことを確認する。

### 4. 架空CSVと格納テーブル

- [ ] data/fixtures/attendance_day02.csvを作成する。
- [ ] 学習用CSVをdata/rawにコピーする。
- [ ] sql/003_create_attendance_import.sqlを作成・実行する。
- [ ] 事前に定義したraw.attendance_importの列・型を確認する。
- [ ] pandasでCSVを読み、行数・列・データ型を確認する。

### 5. データの取り込み・抽出

- [ ] src/load_attendance.pyを自力で実装する。
- [ ] pandasのto_sqlで4件を追加し、SELECTで確認する。
- [ ] SQLによる抽出条件と期待件数を予測する。
- [ ] src/read_attendance.pyで抽出し、psqlでの結果と比較する。

### 6. 再投入の検証

- [ ] 同じCSVを再投入した場合の件数を予測する。
- [ ] 再投入し、COUNT(*)で実際の件数を調べる。
- [ ] import_idが異なる重複レコードを観察する。
- [ ] なぜ第3章以降でキー設計・UPSERT・冪等性が必要になるか説明する。
- [ ] （発展）GROUP BYとHAVINGで業務上の重複候補を抽出する。

### 7. 振り返り・GitHubへの記録

- [ ] 資料を閉じて想起問題に回答する。
- [ ] docs/reflections/REFLECTION_02.mdに予測・結果・課題を記録する。
- [ ] READMEに第2章のリンクと実行手順を追記する。
- [ ] .env、.venv、data/rawの入力ファイル、ログなどが公開対象に含まれないことを確認する。
- [ ] 完成したコード、SQL、requirements.txt、架空fixtures、資料・振り返りをコミット・Pushする。

## Definition of Done

- Pythonからetl_labに接続できる。
- 空の学習用テーブルへの初回取り込みで4件が登録される。
- SQLとpandasで抽出結果を確認できる。
- 再投入による重複の仕組みを自分の言葉で説明できる。
- 他者が構成と架空データから演習を再現できる。
- 認証情報や実業務データを公開していない。

## 次章

第3章：データモデリングとキー設計（データの粒度、主キー、複合キー、外部キー、マスタ）。
