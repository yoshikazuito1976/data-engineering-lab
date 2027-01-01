# TIPS_NOTEBOOK｜JupyterLabとNotebookの実践活用

データ基盤のPythonコードを理解するための補足教材。第6章の `clean_attendance.py` のトレースを題材に、Notebookを学習・データ検証・開発補助に活用する。

対象：WSL2上のPython仮想環境とJupyterLab 4系を想定する。画面のメニューや拡張機能の対応状況はバージョンによって異なる。

## 1. JupyterLabの位置づけ

JupyterLabは、ブラウザ上で利用できる対話型の計算・分析環境である。Pythonのコードを部分的に実行し、途中のデータやグラフ、考察を一つのドキュメントにまとめられる。

Python専用のエディタではなく、対応するカーネルを追加すればRやJuliaなども利用できる。

| ツール・形式 | 役割 |
| --- | --- |
| Jupyter Notebook | Notebookを操作するインターフェース。Notebook形式の呼称としても使われる |
| JupyterLab | Notebook、エディタ、ターミナルなどを統合するWebベースの作業環境 |
| Jupyter Server | ブラウザとカーネルをつなぎ、ファイルやセッションを管理するサーバー |
| IPython / ipykernel | Pythonの対話的な実行機能 / JupyterのPython実行バックエンド |
| .ipynb | コード、Markdown、実行結果、メタデータを格納するJSON形式のファイル |
| JupyterHub | 複数利用者に個別のJupyter環境を提供するための仕組み |

### なぜデータエンジニアリングで使うのか

- CSVやExcelの構造、欠損値、重複、表記揺れを調査する。
- SQLの抽出結果をDataFrameとして確認する。
- データ変換を細かい段階に分けて試す。
- データ品質に関する業務ルールを検証する。
- 処理の意図と実行結果を他の人に説明する。

Notebookは単なるプログラム実行環境ではない。コードとデータ、検証結果、考察をひとまとまりにできる点が強みである。

一方、本番の定期実行はNotebookに依存させず、原則としてスクリプトとテストに落とし込む。

## 2. VS Code・Vimとの使い分け

| 観点 | JupyterLab | VS Code | Vim |
| --- | --- | --- | --- |
| 主な用途 | データ探索・計算・検証 | 幅広いソフトウェア開発 | 軽量なテキスト編集 |
| Notebook | 中心機能 | Jupyter拡張で対応 | プラグイン等で補助 |
| Pythonスクリプト | 編集・実行・デバッグ | 編集・実行・デバッグ | 編集、外部コマンド等で実行 |
| ターミナル | 標準 | 標準 | シェルとの連携 |
| Git | CLIまたは拡張 | 統合機能が充実 | CLIまたはプラグイン |
| コード補完・診断 | 標準補完＋LSP拡張など | 言語拡張で充実 | プラグインで拡張 |
| リモート作業 | サーバー上のLabへブラウザで接続 | Remote SSH等 | SSH先で直接起動 |

JupyterLabはVS Codeの完全な代替ではないが、データ探索に必要な作業を一つの画面で扱える。一般的なアプリ開発とは得意分野が異なり、科学計算・研究・データ分析で広く活用されている。

本プロジェクトではVimでコードを実装し、JupyterLabで動きをトレースする方法も有効である。

## 3. JupyterLabの基本画面

| 機能 | 活用方法 |
| --- | --- |
| Launcher | Notebook、Terminal、Console、テキストファイルを新規作成 |
| File Browser | ディレクトリやファイルの操作 |
| Notebook | コードセルとMarkdownセルを組み合わせる |
| Terminal | Git、Docker Compose、psql等のCLI操作 |
| Text Editor | .py、.sql、.md、.yaml等の編集 |
| Code Console | 対話的なコードの実行 |
| Running Terminals and Kernels | 動作中のカーネルやターミナルの確認・終了 |
| Table of Contents | 長いNotebookの見出しから移動 |
| Debugger | ブレークポイント、変数、ステップ実行（対応カーネルが必要） |
| Command Palette | 操作を検索して実行 |
| Workspace | タブの配置など作業画面の状態を管理 |

タブをドラッグすると画面を分割できる。左に `src/clean_attendance.py`、右にNotebook、下にTerminalを配置すると、コードの読み合わせに便利。

## 4. JupyterLabサーバーとカーネル

JupyterLabそのものを起動するPython環境と、Notebookのコードを実行するPython環境は別々にできる。

今回、最初にNotebookで確認したPythonは以下だった。

```text
/opt/miniforge3/bin/python3.10
3.10.13 | packaged by conda-forge
```

一方、CLIで演習していたPythonはプロジェクトの `.venv` にある。

```text
/home/aisyu/data-engineering-lab/.venv/bin/python
```

同じPython 3.10系でも、利用できるモジュールやライブラリのバージョンは環境ごとに異なる。

```mermaid
flowchart TD
    A[ブラウザのJupyterLab] --> B[Jupyter Server]
    B --> C[Notebook A: Miniforgeのカーネル]
    B --> D[Notebook B: プロジェクトのvenvのカーネル]
    D --> E[pandas・SQLAlchemy・psycopg]
    E -. 接続処理を行う場合 .-> F[Docker内のPostgreSQL]
```

通常のローカルカーネル構成では、これらのカーネルはJupyter Serverが稼働するホストから起動される。図は同じWSL環境で運用する場合の例であり、ブラウザがWindows上にあってもコードはWSL側で実行される。

カーネルは実行中の変数、関数、import済みモジュール等の状態を保持する。Notebookファイルを保存することと、カーネルのメモリを保存することは別。

## 5. プロジェクト専用カーネルを登録する

JupyterLabがすでにMiniforge等で稼働しているなら、プロジェクト側にJupyterLabを重複インストールする必要はない。プロジェクト側にはカーネルを用意する。

```bash
cd ~/data-engineering-lab
source .venv/bin/activate

which python
python -m pip install ipykernel

python -m ipykernel install --user \
  --name data-engineering-lab \
  --display-name "Python (Data Engineering Lab)"
```

- `--user`：現在のOSユーザー用のカーネル情報として登録する。
- `--name`：内部的なカーネル識別名。
- `--display-name`：JupyterLabで表示される名前。

登録済みカーネルを確認する。

```bash
jupyter kernelspec list
```

今回の出力：

```text
Available kernels:
  python3                 /home/aisyu/data-engineering-lab/.venv/share/jupyter/kernels/python3
  data-engineering-lab    /home/aisyu/.local/share/jupyter/kernels/data-engineering-lab
```

実体を確認する。

```bash
cat ~/.local/share/jupyter/kernels/data-engineering-lab/kernel.json
```

`argv` の先頭が起動するPythonのパスである。登録情報には環境への参照が入っているだけで、Pythonやライブラリ一式がコピーされるわけではない。

なお、CLIから見えるカーネル一覧と、別のPython環境で起動しているJupyter Serverから見える一覧が常に一致するとは限らない。同じOSユーザーで動作していれば、通常 `--user` で登録したものを利用できる。

### Notebookからカーネルを選択する

1. Notebookを開く。
2. 右上のカーネル名、または Kernel → Change Kernel を選択する。
3. Python (Data Engineering Lab) を選ぶ。
4. 以下のセルを実行する。

```python
import sys
from pathlib import Path

print(sys.executable)
print(sys.version)
print(Path.cwd())
```

Pythonのパスが `.venv/bin/python` になっていれば成功。

### 不要になったカーネル登録を削除する

```bash
jupyter kernelspec uninstall data-engineering-lab
```

これはカーネルの登録を削除する操作であり、仮想環境そのものは削除しない。仮想環境を移動・再作成した場合は登録先のパスを確認し、必要に応じて再登録する。

## 6. JupyterLabの起動と環境の確認

JupyterLabが入っている環境から、作業対象のリポジトリを開く。

```bash
cd ~/data-engineering-lab
command -v jupyter
jupyter lab --version
jupyter lab
```

未導入の場合、JupyterLabもプロジェクト内で管理する方針なら `.venv` を有効化して `python -m pip install jupyterlab` とする方法もある。

MiniforgeのJupyterLabを使い続ける場合は、既存の起動方法を使う。JupyterLab内蔵のTerminalは通常サーバー側のシェルを開くため、選択したNotebookカーネルと同じ仮想環境になっているとは限らない。

```bash
# Terminalで確認
which python
which jupyter
python -m pip --version
```

```python
# Notebookで確認
import sys
import pandas as pd

print(sys.executable)
print(pd.__version__)
```

Notebookから追加ライブラリを入れる必要がある場合は、IPythonの `%pip` を利用できる。

```python
%pip show pandas
# 必要な場合のみ: %pip install pandas
```

`!pip` はシェル側のpipを呼ぶ可能性があるため、環境の混同に注意する。インストール後は必要に応じてカーネルを再起動し、新しい依存関係はプロジェクトの依存管理ファイルにも反映する。

## 7. Notebookの基本操作

- Codeセル：Python等のコードを実行する。
- Markdownセル：見出し、説明、表、数式等を記録する。
- 実行番号：セルが実行された順序を表す。画面上の並び順とは限らない。

よく使う操作（標準設定の例）：

| キー | 操作 |
| --- | --- |
| Shift + Enter | セルを実行して次のセルへ移動 |
| Ctrl + Enter | セルを実行してその場にとどまる |
| Esc | コマンドモードへ |
| Enter | 編集モードへ |
| A / B | コマンドモードで上 / 下にセルを追加 |
| M / Y | コマンドモードでMarkdown / Codeへ変更 |
| D, D | コマンドモードでセルを削除 |
| Ctrl + S | 保存 |

### カーネルの操作

| 操作 | 意味 |
| --- | --- |
| Interrupt Kernel | 実行中の処理に中断を要求する |
| Restart Kernel | Pythonプロセスを再起動し、変数等を初期化する |
| Restart Kernel and Run All Cells | 初期状態から上から順に全セルを実行する |
| Shut Down Kernel | カーネルを終了する |

タブを閉じるだけではカーネルが残る場合がある。不要なカーネルはRunningパネルで終了する。

### 実行順の罠

```python
x = 10
```

```python
x += 1
print(x)
```

2番目のセルを何度も実行すると値が増える。Notebook内の状態が保持されているためである。

他の人が最初から実行しても同じ結果になるように、共有前には安全性を確認した上で再起動と全セル実行を行う。ただし、DB更新や外部API呼び出しを含むNotebookでは、全セルを無条件に再実行しない。

## 8. 第6章のNotebookでコードをトレースする

`notebooks/attendance_day06_trace.ipynb` を利用する。

既存の `src/clean_attendance.py` の関数をimportし、CSVと架空のマスター情報から変換結果を確認する。データベースに接続しないため、Dockerを停止したままでも実行可能。

```python
# Notebookの最初のセルでROOTとimport先を確認する
import sys
import clean_attendance

print(sys.executable)
print(clean_attendance.__file__)
```

データ処理の観点：

```python
raw.head()
raw.info()
stage["decision"].value_counts()
stage[stage["decision"] == "rejected"]
```

期待する分類：

| decision | 件数 |
| --- | ---: |
| ready | 3 |
| duplicate | 1 |
| rejected | 7 |
| 合計 | 11 |

元コードをVimなどで修正した後は、Notebook上のimport済みモジュールが古いままになっている可能性がある。確実に確認するにはカーネルを再起動する。

Notebookの試行錯誤を本番コードへ反映したら、pytest等で自動検証できる形にする。

## 9. 拡張機能（Extensions）

JupyterLabには拡張機能の仕組みがある。JupyterLab 4系では拡張マネージャーから利用可能な拡張を検索できるほか、多くの事前ビルド済み拡張はPythonパッケージとして導入できる。

拡張マネージャーは左側のサイドバーから利用する。組織の管理ポリシーやバージョンによって利用可能な機能は異なる。

```bash
# JupyterLabが起動する環境で実行
jupyter labextension list
jupyter server extension list
```

おすすめの候補：

| 拡張・関連パッケージ | 機能 | 本プロジェクトでの用途 |
| --- | --- | --- |
| jupyterlab-git | Git操作のGUI | 変更確認、コミット等 |
| jupyterlab-lsp + python-lsp-server | 言語サーバー連携 | 高度な補完、定義移動、コード診断 |
| jupytext | Notebookとテキスト形式の連携 | Git差分の見やすさ、Vimでの編集 |
| ipywidgets | スライダーや選択欄等をNotebookに表示 | 集計条件の変更、データ可視化の試作 |
| jupyterlab_widgets | JupyterLab側のウィジェット表示機能 | カーネルとLabを分離した場合に利用 |

### 拡張機能をインストールする場所

重要なのは、どの環境にインストールするかである。

- Git、LSP、Jupytext：JupyterLab / Jupyter Serverを動かす環境に導入する。
- pandas、SQLAlchemy、psycopg：Notebookを実行するカーネルの環境に導入する。
- ipywidgets：分離構成ではカーネル側に `ipywidgets`、Lab側に `jupyterlab_widgets` を導入する。

例えばMiniforgeのbase環境でLabを動かす場合、次は導入候補である（必要なものだけ選ぶ）。

```bash
conda install -n base -c conda-forge jupyterlab-git
conda install -n base -c conda-forge jupyterlab-lsp python-lsp-server
conda install -n base -c conda-forge jupytext
conda install -n base -c conda-forge jupyterlab_widgets
```

プロジェクト側でウィジェットを使用する場合：

```bash
cd ~/data-engineering-lab
source .venv/bin/activate
python -m pip install ipywidgets
```

LSPは言語サーバーから補完や診断を受ける仕組み。カーネルと異なる環境で言語サーバーを実行すると、参照ライブラリや解析結果に差が生じることがある。その場合はLSP側の設定も確認する。

インストール前に、JupyterLabとPythonの対応バージョン、ライセンス、配布元を確認する。拡張はサーバーやブラウザ等でコードを実行できるため、信頼できるものに限定する。不要な拡張を大量に入れない。

導入後は必要に応じてJupyterLabサーバーを再起動し、ブラウザを再読み込みする。

## 10. GitでのNotebook管理と再現性

.ipynbにはコードだけでなくセルの実行結果やメタデータも保存される。同じコードでも実行の有無で差分が大きくなることがある。

公開リポジトリに登録する前に：

- 架空データだけを使っていることを確認する。
- 出力に学生の実データ、パスワード、接続文字列、トークン等が含まれないようにする。
- 必要に応じてセルの出力をクリアする。
- `.ipynb_checkpoints/` や `.venv/` はGit管理から外す。
- 必要なPythonパッケージと実行手順を記録する。
- Notebookに特定のPCの絶対パスを埋め込まず、リポジトリルートからのパスを組み立てる。

Jupytextを使う場合、Notebookの内容をPythonテキスト形式等とペアにして管理できる。テキスト形式はレビューしやすいが、出力を含むNotebookとは保持する情報が一部異なることに注意する。

リモートのJupyterLabを利用する場合は、認証やアクセス制限を適切に行う。トークンを公開したり、安易に認証を無効化して外部へ公開したりしない。

## 11. 本プロジェクトにおける役割

| ディレクトリ | 役割 |
| --- | --- |
| notebooks/ | データ探索・コードトレース・考察・仮説検証 |
| src/ | 再利用できる処理・実際のバッチプログラム |
| tests/ | 期待する結果の自動検証 |
| sql/ | テーブル設計・データ操作・ビュー作成 |
| docs/ | 設計・学習記録・判断理由 |

```mermaid
flowchart LR
    A[Notebookで調査・試行] --> B[srcで実装]
    B --> C[pytestで検証]
    C --> D[Gitで変更管理]
    D --> E[CIで自動テスト]
    E --> A
```

Notebookは実装を学ぶだけでなく、どのようなデータをどのルールで処理すべきかを考える道具である。そこで得た知見をスクリプト、テスト、設計資料に残す。

## 12. 実践チェック

- [ ] JupyterLabとカーネルの違いを説明できる。
- [ ] Miniforgeとプロジェクトの.venvの違いを確認できる。
- [ ] 専用カーネルを登録し、Notebookから選択できる。
- [ ] sys.executableで実体を確認できる。
- [ ] 第6章のNotebookをDBなしで実行できる。
- [ ] 変換前後のDataFrameと不採用理由を説明できる。
- [ ] カーネル再起動による状態の初期化を確認できる。
- [ ] 拡張機能をどちらの環境に導入すべきか判断できる。
- [ ] Gitへ登録する前にNotebookの内容と出力を確認できる。

## 参考資料

- [JupyterLab公式ドキュメント：画面構成](https://jupyterlab.readthedocs.io/en/stable/user/interface.html)
- [JupyterLab公式ドキュメント：拡張機能](https://jupyterlab.readthedocs.io/en/stable/user/extensions.html)
- [JupyterLab公式ドキュメント：デバッガー](https://jupyterlab.readthedocs.io/en/stable/user/debugger.html)
- [IPython公式：異なるPython環境のカーネル登録](https://ipython.readthedocs.io/en/stable/install/kernel_install.html)
- [JupyterLab Git](https://github.com/jupyterlab/jupyterlab-git)
- [JupyterLab LSP：インストール](https://jupyterlab-lsp.readthedocs.io/en/latest/Installation.html)
- [Jupytext：インストール](https://jupytext.readthedocs.io/en/latest/install.html)
- [Jupyter Widgets：インストール](https://ipywidgets.readthedocs.io/en/latest/user_install.html)
