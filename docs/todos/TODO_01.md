# 第1回 TODO｜PostgreSQL実践環境の構築

## Goal / 到達目標

WSL2上に、Docker Composeを使ったPostgreSQLの学習環境を構築する。
環境を再起動してもデータが保持され、構成をGitHubから再現できる状態を目指す。

- 想定時間：60〜90分
- 環境：WSL2 / Ubuntu 22.04 / Docker / Docker Compose
- 使用データ：完全に架空のデータのみ

## TODO

### 1. GitHubとローカル環境の準備

- [ ] リポジトリ `data-engineering-lab` とローカル環境を接続する。
- [ ] ディレクトリ構成を作成する。
- [ ] `.gitignore` を設定する（`.env`、実データ、仮想環境、ログなどを除外）。
- [ ] `.env.example` に必要な環境変数名とサンプル値を記載する。
- [ ] 本物のパスワード、個人情報、勤務先の帳票・資料、面談で知った非公開情報が含まれていないことを確認する。

### 2. PostgreSQLの構築

- [ ] `compose.yaml` を作成する。
- [ ] PostgreSQL 17の公式イメージを使用する。
- [ ] データベース名を `etl_lab`、ユーザー名を `etl_user` とする。
- [ ] パスワードはローカルの `.env` で管理する。
- [ ] 接続先を `127.0.0.1:15432` とする（コンテナ内は5432）。
- [ ] Named Volumeでデータを永続化する。
- [ ] Healthcheckを設定する。
- [ ] `docker compose up -d --wait` で起動する。
- [ ] `docker compose ps` で正常稼働を確認する。

### 3. データ基盤の論理構成（スキーマ設計）

- [ ] `psql` を使ってPostgreSQLへ接続する。
- [ ] `SELECT version();` で接続先を確認する。
- [ ] 以下の4スキーマを作成するSQLを `sql/001_create_schemas.sql` に保存する。
- [ ] SQLファイルを実行し、4スキーマが存在することを確認する。
- [ ] SQLを再実行してもエラーにならないようにする。

| スキーマ | 役割 |
| --- | --- |
| raw | 取得した元データ、取り込み記録 |
| staging | データ整形、型変換、名寄せ |
| core | 統合済みデータ、マスタ、業務レコード |
| mart | 集計・分析・BI向けのデータ提供 |

### 4. 永続化・再現性の確認

- [ ] `raw` スキーマに学習用のテストテーブルを作成する。
- [ ] 完全に架空のテストレコードを1件以上登録する。
- [ ] `docker compose down` で停止し、再度 `docker compose up -d --wait` で起動する。
- [ ] テストテーブルとレコードが保持されていることをSELECTで確認する。
- [ ] 実行した手順をREADMEに記録する。

> 注意：この演習では `docker compose down -v` を実行しない。Volumeも削除され、保存データが失われるため。

### 5. 成果物のGitHubへの登録

- [ ] `git status`、`git ls-files`、`git log --all -- .env` で公開対象と履歴を確認する。
- [ ] `.env` が追跡対象・履歴に含まれていないことを確認する。
- [ ] 構成ファイル、SQL、README、学習記録をコミットする。
- [ ] GitHubへPushする。
- [ ] リポジトリ上で構成ファイルとREADMEを確認する。
- [ ] 第1回のTodoを完了にする。

## 実行コマンド（参考）

```bash
docker compose up -d --wait
docker compose ps
docker compose exec db psql -U etl_user -d etl_lab
```

psql内での確認：

```sql
SELECT version();
\dn
\dt raw.*
```

SQLファイルの実行例（WSL2側のシェルから）：

```bash
docker compose exec -T db psql -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 < sql/001_create_schemas.sql
```

## Definition of Done / 完了条件

- PostgreSQLのコンテナがhealthyで起動している。
- psqlで接続でき、4つのスキーマが確認できる。
- スキーマ作成SQLを安全に再実行できる。
- コンテナの再作成後も、登録済みのテストデータが保持されている。
- GitHub上の構成とREADMEから環境を再現できる。
- 機密情報や実データをコミットしていない。

## 振り返り

資料を見ずに、以下を自分の言葉で説明する。

- なぜコンテナとデータ保存領域を分けるのか。
- スキーマとテーブルの違いは何か。
- なぜ raw / staging / core / mart に分けるのか。
- なぜ `.env` と `.env.example` を分けるのか。
- 今回うまくいかなかった点と、その解決方法は何か。

## 次回予告

第2回：PythonからPostgreSQLへ接続し、架空CSVの取り込みとSQLによる抽出を実践する。
