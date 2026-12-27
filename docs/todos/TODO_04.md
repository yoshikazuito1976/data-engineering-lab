# 第4章 TODO｜データ更新処理とUPSERT

## Goal / 到達目標

既存の業務キーに基づいて新規データを登録し、訂正データを反映するUPSERTを実装する。同じ処理を繰り返してもcore層の件数・値が変わらないことを確認する。

- 想定時間：90〜120分
- 学習資料：[LESSON_04.md](../lessons/LESSON_04.md)
- データは完全に架空のものを使用する。
- raw層の取得履歴は削除しない。

## TODO

### 1. 理解・予測

- [ ] 第3章のcore.attendanceが4件であることを確認する。
- [ ] INSERT・UPDATE・UPSERTの違いを説明する。
- [ ] 資料冒頭の4つの問いに回答する。
- [ ] 第3章の出席時間集計を実行し、S001が210分、S002が120分になることを確認する。

### 2. 新しいデータの取り込み

- [ ] data/fixtures/attendance_day04.csvを作成する。
- [ ] src/load_attendance.pyをファイル名の引数指定に対応させる。
- [ ] 第4章のCSVをraw層へ登録する。
- [ ] 3件の入力とキーごとのstatusの矛盾がないことを確認する。
- [ ] sql/006_prepare_day04_master.sqlで新しい授業実施回を登録し、90分であることを確認する。

### 3. UPSERTの比較・実装

- [ ] 通常のINSERTで重複エラーが発生することを確認する。
- [ ] ON CONFLICT DO NOTHINGを試し、訂正が反映されないことを確認する。
- [ ] 比較実験をROLLBACKし、core.attendanceが4件のままであることを確認する。
- [ ] sql/007_upsert_attendance.sqlを作成する。
- [ ] ON CONFLICT、EXCLUDED、IS DISTINCT FROM、RETURNINGの役割を説明する。
- [ ] UPSERTを実行し、新規1件・訂正1件・変更なし1件を検証する。

### 4. 更新後・再実行の検証

- [ ] core.attendanceが5件となり、S002の欠席が出席に訂正されたことを確認する。
- [ ] 出席時間の再集計でS001が300分、S002が210分になることを確認する。
- [ ] 同じUPSERTを再実行し、更新対象0件・core5件のままであることを確認する。
- [ ] 古い入力の再投入で訂正が上書きされる危険性を説明する。
- [ ] （任意）同じCSVをrawへ再投入し、事前検証後のUPSERTでcoreが増えないことを確認する。

### 5. 振り返り・GitHubへの記録

- [ ] 資料を閉じて想起問題に回答する。
- [ ] docs/reflections/REFLECTION_04.mdに学び・実行結果・気づき・課題を簡潔に記録する。
- [ ] docs/README.mdに第4章のリンクを追記する。
- [ ] git statusで差分と認証情報・実業務データの非公開を確認する。
- [ ] 学習資料、TODO、架空CSV、Python、SQL、振り返りをコミット・Pushする。

## Definition of Done

- 新規追加と既存データの訂正が実際に成功する。
- 同じUPSERTの再実行でcoreの状態が変わらない。
- raw層の履歴が保持される。
- 単純なUPSERTの限界と更新順序・業務ルールの重要性を説明できる。

## 次章

第5章：トランザクションと冪等性
