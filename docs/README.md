# Data Engineering Lab

データエンジニアリングの実践学習用リポジトリ。
PostgreSQL、Python、SQL、ETL、データ品質管理を段階的に学習する。

## Environment

- WSL2 / Ubuntu 22.04
- Docker / Docker Compose
- PostgreSQL 17
- Python 3.10

## Why Docker and Docker Compose?

### 技術選定の背景

PostgreSQLをWSL2に直接インストールする方法もあるが、
本プロジェクトでは、環境の再現性、移植性、保守性を重視し、
DockerとDocker Composeを採用する。

### DockerとDocker Composeの役割

- Docker：アプリケーションの実行環境をコンテナとして分離する。
- Docker Compose：コンテナ、ネットワーク、Volumeなどの構成を
  YAMLファイルで定義し、一元管理する。

### メリット

- ホストOSへの依存を軽減できる。
- PostgreSQLのバージョンを指定できる。
- 構成ファイルをGitで管理できる。
- 他の開発者が同様の環境を再現できる。
- コンテナとデータのライフサイクルを分離できる。
- Neo4jなどのサービスを段階的に追加できる。
- VPSなどへの環境移行が容易になる。

### デメリット

- Docker自体の学習コストが発生する。
- コンテナ、ネットワーク、Volumeの管理が必要になる。
- CPUやメモリなどのリソース消費が増える場合がある。
- PostgreSQLのインストールやOSレベルでの設定が
  抽象化されるため、内部構造を理解しにくい場合がある。
- Volumeによる永続化とは別にバックアップ対策が必要になる。

### 採用理由

本プロジェクトではデータベースの操作だけでなく、
データ基盤の構築・運用・保守を含めた実践的なスキルの獲得を
目的とするため、Docker Composeを採用した。

## Setup

環境変数を設定する。

```bash
cp .env.example .env
chmod 600 .env
```

.env内のサンプルパスワードを変更してから起動する。

```bash
docker compose up -d --wait
```

## Database Connection

```bash
docker compose exec db psql -U etl_user -d etl_lab
```

## Schema Initialization

```bash
docker compose exec -T db psql \
  -U etl_user -d etl_lab \
  -v ON_ERROR_STOP=1 \
  < sql/001_create_schemas.sql
```

## Data Architecture

| Schema | Description |
|---|---|
| raw | 元データ |
| staging | データ整形・名寄せ |
| core | 統合データ・マスタ |
| mart | 分析・BI向けデータ |

## Learning Log

- [Lesson 01: 環境構築](todos/TODO_01.md)
- [Lesson 02: PythonとDB連携](lessons/LESSON_02.md)
- [Lesson 03: データモデリング](lessons/LESSON_03.md)
- [Lesson 03: 振り返り](reflections/REFLECTION_03.md)

## Data Policy

本リポジトリでは完全に架空のデータのみを使用する。
個人情報、実業務データ、認証情報は公開しない。
