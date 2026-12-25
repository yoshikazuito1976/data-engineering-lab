# data-engineering-lab
# Data Engineering Lab

データエンジニアリングの実践学習用リポジトリ。
PostgreSQL、Python、SQL、ETL、データ品質管理を段階的に学習する。

## Environment

- WSL2 / Ubuntu 22.04
- Docker / Docker Compose
- PostgreSQL 17
- Python 3.10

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

- [Day 01: PostgreSQL Environment Setup](docs/todos/TODO_01.md)

## Data Policy

本リポジトリでは完全に架空のデータのみを使用する。
個人情報、実業務データ、認証情報は公開しない。
