# TIPS_WSL2｜WSL2を起点とした開発環境の構築と運用

Windows PC上のUbuntuを開発環境として利用し、Git、Python、Docker、PostgreSQL、JupyterLabを組み合わせるための共通Tips。

対象は主にWindows 11上のWSL2。Windowsのバージョン・エディション、PCの機種、仮想化設定、管理ポリシー、ネットワーク等によって手順や可否が変わる。本資料は標準的な構成を示すもので、すべての端末での動作を保証するものではない。

2027年1月時点の学習記録。導入時は末尾の公式ドキュメントで対応バージョンや最新手順を確認する。

## 1. なぜWSL2を開発の起点にするのか

WSL（Windows Subsystem for Linux）は、Windows上でLinux環境を利用する仕組みである。WSL2では軽量な仮想マシン上で実際のLinuxカーネルが動作する。Ubuntuなどのディストリビューションのユーザー空間を利用でき、Linux用の開発ツールとの互換性が高い。

Windowsは普段の業務・ブラウザ・Office・エディタの画面に利用し、Linuxは開発や検証に利用する。

- Linuxコマンド、シェル、Git、SSHの知識を日常の開発に活用できる。
- Linux向けのツールチェーンを用いて、クラウドやLinuxサーバーに近い条件で動作確認ができる。
- Pythonの依存関係とDockerコンテナをプロジェクトごとに管理できる。
- WindowsとLinuxの両方のツールを一台のPCで利用できる。

一方、WSL2は独立した本番サーバーではない。Windowsの再起動・スリープ・更新、ネットワーク構成、WSL固有の仕様等の影響を受ける。クラウドや通常のLinux VMと完全に同じ環境ではない。

### 開発環境の全体像

```mermaid
flowchart TD
    A[物理PC: CPU・RAM・SSD] --> B[BIOS/UEFI: ハードウェア仮想化]
    B --> C[Windows: Hypervisor・Virtual Machine Platform]
    C --> D[WSL2: Linuxカーネル]
    D --> E[Ubuntu: 開発用Linux環境]
    E --> F[Git・Vim・シェル]
    E --> G[Python仮想環境]
    G --> H[Notebook・ETL・pytest]
    E --> I[Docker CLI]
    I --> J[Docker Engine: WSL内またはDesktopのバックエンド]
    J --> K[PostgreSQLコンテナ・Volume]
```

VS CodeやJupyterLabの画面はWindowsから利用できる。PythonとDockerの実行場所は、設定した環境を確認すること。

## 2. WSL1・WSL2・Hyper-V・通常のVMの違い

| 項目 | 主な特徴 |
| --- | --- |
| WSL1 | Linuxのシステムコールを変換する方式。実際のLinuxカーネルを起動しない |
| WSL2 | 管理された軽量VMとLinuxカーネルを利用する方式 |
| Hyper-V | Windowsのハイパーバイザー基盤と、VMを構築・管理する機能 |
| VirtualBox / VMware | 独自の仮想マシン製品。バージョンや設定によりMicrosoftのハイパーバイザーとの共存条件が異なる |
| クラウド上のLinux VM | Windows PCとは別の環境にあるLinuxサーバー |
| Docker | コンテナを利用する仕組み。通常のLinuxコンテナはホストのLinuxカーネルを共有する |
| Pythonのvenv | Pythonの実行環境とパッケージを分離する仕組み。VMやコンテナではない |

### Hyper-Vの取り扱い

「Hyper-Vの全機能をインストールすること」と「Hyper-V系の仮想化基盤を利用すること」は同じではない。

WSL2はHyper-V技術の一部であるVirtual Machine Platform（仮想マシン プラットフォーム）を利用する。Windows Homeでも利用でき、WSL2のためだけにHyper-Vマネージャー等を含む完全なHyper-Vの機能を有効にする必要はない。

一方、通常のLinux VMを自分で作成・管理するHyper-Vの機能は、Windowsのエディションとハードウェア要件に依存する。

以前のVirtualBoxやVMware、Androidエミュレーター等では、Hyper-V系の機能と競合することがある。近年の対応製品では共存できる場合もあるが、機能や性能への影響を含め製品ごとの対応状況を確認する。

- 既存VMがある場合は、変更前にその用途と設定を確認する。
- WSL2を動かすために無条件で既存のVM製品をアンインストールしない。
- Hyper-VやVBS（仮想化ベースのセキュリティ）、メモリ整合性を無条件に無効化しない。
- すでにWindowsをVM内で動かしている場合、入れ子の仮想化（nested virtualization）が必要になることがある。外側のホスト管理者の対応が必要であり、ゲスト内から解決できるとは限らない。

## 3. 導入前の端末確認とサポート範囲

### 3.1 Windows側で確認する項目

| 確認項目 | 確認方法・留意点 |
| --- | --- |
| Windowsのバージョン・エディション | `winver`、設定のシステム情報 |
| PCの製造元・型番 | `msinfo32` |
| CPU・アーキテクチャ | タスクマネージャー、システム情報（x64 / ARM64等） |
| 仮想化の有効状態 | タスクマネージャー → パフォーマンス → CPU → 仮想化 |
| メモリ・ディスク空き容量 | タスクマネージャー、ストレージ設定 |
| 管理権限と管理ポリシー | 端末の所有者・学校・組織の管理者へ確認 |
| 既存の仮想環境 | Hyper-V、VirtualBox、VMware、Docker Desktop等 |
| Windows Update・セキュリティ | サポート対象のOSと更新状況 |
| ネットワーク | 学内Wi-Fi、VPN、プロキシ、証明書、レジストリへのアクセス制限 |

メモリ16GB以上、SSDの十分な空き容量を一つの実用上の目安とする。これは必須要件ではなく、Docker、DB、ブラウザ、エディタを同時に動かす授業での余裕を考慮した推奨例である。8GB端末等では実行するサービス数を減らす。ARM64端末ではコンテナイメージやバイナリが対象アーキテクチャに対応しているか確認する。

### 3.2 BIOS/UEFIに関する注意

WSL2にはCPUのハードウェア仮想化が必要である。機種によってIntel VT-x（Intel Virtualization Technology）、AMD-V（SVM Mode）等の名称で設定されている。有効になっている場合は操作不要。

無効な場合は、PCメーカーの対象機種向け公式手順を確認する。Windows 11では設定の「システム → 回復 → PCの起動をカスタマイズする」等からUEFI設定へ移行できる場合があるが、実際の項目名やアクセス方法は機種ごとに異なる。

**BIOS/UEFIの変更は一般的なLinuxの環境構築とは別の作業である。**

- 設定画面、項目名、操作方法は製造元・機種・ファームウェアのバージョンに依存する。
- 管理パスワードやポリシーによって操作できない場合がある。制限を回避しない。
- 誤った変更はOSの起動不良等につながる可能性がある。
- 構成変更によりBitLocker / デバイスの暗号化が回復キーを求める場合がある。変更前に端末所有者・管理者が正規の回復手段を確認する。回復キーや管理パスワードを授業の共有資料、チャット、GitHub等に掲載しない。
- Secure Boot、TPM、ストレージモード、ブート順など、仮想化の有効化に関係しない項目は変更しない。
- ファームウェア更新、初期化、暗号化の解除等を授業の標準作業には含めない。

> 本教材でのサポートは、標準的なWindows・WSL2・Ubuntu環境の確認、導入手順の案内およびエラーの切り分けを基本とする。BIOS/UEFIの個別操作、端末の管理制限解除、暗号化の復旧、ファームウェアの変更等については、機種固有の事情や端末の安全性・管理責任が関係するため、授業内での対応には限界がある。必要に応じて端末の所有者、PCメーカーまたは学校の情報システム担当者へ相談する。

仮想化を有効化するための権限がない、端末が要件を満たさない、または復旧手段を確認できない場合は作業を中断する。本人の責任という形で無理に進めない。

## 4. Windows側でWSL2を準備する

### 4.1 既存環境の確認

PowerShell（管理者権限は確認コマンドに応じて使用）：

```powershell
wsl --version
wsl --status
wsl --list --verbose
```

古いWSLでは一部のオプションが利用できないことがある。Windowsのバージョンと公式手順を確認する。

出力例：

```text
  NAME            STATE           VERSION
* Ubuntu-22.04    Running         2
```

VERSIONの2がWSL2である。Ubuntuの22.04や24.04などのリリース番号とは別。

すでに対象のUbuntuがWSL2で動作している場合、再インストールは不要。

### 4.2 新規インストール

新規端末の場合は管理者PowerShellから、利用可能なディストリビューションを確認する。

```powershell
wsl --list --online
```

現行の標準的なWindows環境では、以下で必要なWindows機能とUbuntuを導入できる。授業でUbuntuのリリースを統一する場合は、一覧に存在する名前を明示する。

```powershell
# 例：一覧にUbuntu-22.04が存在し、授業で指定されている場合
wsl --install -d Ubuntu-22.04
```

既存の演習ではUbuntu 22.04.5 LTSを使用している。これは現在のプロジェクトとの互換性を意識した例であり、新規講座の採用バージョンはサポート期間やライブラリとの互換性を確認して決定する。

必要に応じてWindowsを再起動し、Ubuntuを起動してLinuxユーザー名・パスワードを作成する。

```powershell
wsl --list --verbose
wsl -d Ubuntu-22.04
```

WSL1の既存環境をWSL2へ変換する場合は、データをバックアップし、実際のディストリビューション名を確認した上で `wsl --set-version Ubuntu-22.04 2` を検討する。正常な環境を無条件に変換しない。

### 4.3 WSL2が起動しない場合

管理者PowerShellで、機能の状態を確認する（以下は読み取り操作）。

```powershell
Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform
Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Windows-Subsystem-Linux
bcdedit /enum '{current}'
```

一般的にはVirtualMachinePlatform等の必要機能と仮想化の有効化を確認する。新しいWSLの配布形態等によって必要な構成が異なる場合があるため、Microsoftの導入・トラブルシュート手順に従う。

`0x80370102` 等が出る場合は、仮想化の無効化、Windows機能の未有効化、ハイパーバイザーの起動設定、既存の仮想化製品や入れ子の仮想化などが確認対象になる。一つの原因に決めつけない。

Windows機能やブート設定を変更する場合は管理者の確認と再起動が必要になることがある。組織管理端末で、許可なく `bcdedit /set` やWindows機能の無効化を実行しない。

## 5. Ubuntuの初期設定

ここからはUbuntuのターミナルで実行する。

### 現在地・ユーザー・OSの確認

```bash
whoami
pwd
cat /etc/os-release
uname -r
uname -m
df -h
free -h
nproc
```

`cat /etc/os-release` はUbuntuのリリース、`uname -r` はLinuxカーネルを確認する。WindowsやWSLそのもののバージョン確認とは区別する。

### 基本ツールの準備

新規環境の例：

```bash
sudo apt update
sudo apt upgrade
sudo apt install -y git curl ca-certificates unzip tree vim \
  build-essential python3 python3-venv python3-pip
```

既存環境の更新は変更内容と互換性を確認して行う。Ubuntuのリリースアップグレードを演習の途中で無計画に行わない。プロキシ等の制限がある場合は組織の正規設定を利用し、TLS証明書の検証を無効にしない。

### systemd（サービス管理）

```bash
ps -p 1 -o comm=
systemctl status
```

systemdが動いていない場合で、WSL内のDocker EngineやLinuxサービス管理の学習に必要な場合は、対応するWSL・Ubuntuであることを確認し、既存の `/etc/wsl.conf` を保全した上で以下の設定を追加・統合する。

```ini
[boot]
systemd=true
```

Ubuntuを閉じる前に実行中の処理を保存・停止し、PowerShellから `wsl --shutdown` を実行して再起動する。この操作はUbuntuだけでなく、稼働中のすべてのWSLディストリビューション・WSL2 VMを停止するため、Docker Desktop等にも影響し得る。

## 6. ファイルの配置とエディタ

Linuxで実行するプロジェクトは、原則Linux側に置く。

```text
推奨例：/home/<linux-user>/data-engineering-lab
Windows側：C:\Users\<windows-user>\...
WSLからWindowsへ：/mnt/c/Users/<windows-user>/...
```

大量の小さなファイルを読み書きするGit、Python、ビルドツール等は、WindowsファイルシステムをまたぐよりLinux側に配置した方が効率的なことが多い。NTFSとLinuxファイルシステムでは大文字小文字、実行権限、シンボリックリンク等にも違いがある。

WindowsからLinux側のファイルを閲覧するには：

```bash
# Ubuntu側で現在の位置をWindows Explorerで開く
explorer.exe .
```

WindowsのエクスプローラーのUNCパス（ディストリビューション名は実機に合わせる）：

```text
\\wsl.localhost\Ubuntu-22.04\home\<linux-user>
```

仮想ディスク（ext4.vhdx）やWSL内部の保存ファイルをWindowsから直接編集しない。

### エディタの選択

- Vim：Ubuntuのシェル内で直接編集する。
- VS Code：Windows側に本体とWSL拡張を導入し、Ubuntu側のプロジェクトで `code .` を実行する。WSL接続先表示とターミナルを確認する。
- JupyterLab：WSL側のサーバーを起動し、Windowsのブラウザで操作する。カーネルはプロジェクトのPythonを指定する。

Windows版PythonとLinux版Python、Windows側GitとWSL側Gitを混在させない。CRLF/LF等の改行差も意識する。必要ならプロジェクトの `.gitattributes` でシェルスクリプト等の改行を統一する。

## 7. Gitとプロジェクト環境

新しく取得する場合のみ（すでにclone済みなら `cd` だけでよい）：

```bash
cd ~
git clone https://github.com/yoshikazuito1976/data-engineering-lab.git
cd data-engineering-lab
git status -sb
git remote -v
```

Gitの認証には適切な認証方法を設定する。アクセストークンやSSH秘密鍵をソースコード、Notebook、公開リポジトリに保存しない。

GitHubで共有するのはコード・スキーマ・設定例・架空データ・ドキュメントである。稼働中のデータベースやPC全体をバックアップする仕組みではない。

## 8. Python仮想環境

複数のPython環境が存在しても、プロジェクトごとに使用するPythonを明確にする。

新規プロジェクト環境の例：

```bash
cd ~/data-engineering-lab
python3 -m venv .venv
source .venv/bin/activate

which python
python --version
python -m pip --version
```

既存の `.venv` がある場合は作り直さず、有効化するだけでよい。

もしリポジトリに指定のrequirementsファイル等があれば、その手順を優先する。以下は必要なパッケージを用意する例。

```bash
python -m pip install pandas sqlalchemy "psycopg[binary]" python-dotenv pytest ipykernel
```

Notebookのカーネルを登録する。

```bash
python -m ipykernel install --user \
  --name data-engineering-lab \
  --display-name "Python (Data Engineering Lab)"
```

JupyterLabそのものをMiniforgeで起動していても、Notebookのカーネルに `.venv` を指定できる。詳しくは TIPS_NOTEBOOK.md を参照。

`.venv` は実行環境であり、そのディレクトリをGitに保存する必要はない。依存関係の定義（requirements等）とPythonのバージョンを記録し、別端末で再構築できるようにする。システムのPythonへ `sudo pip install` しない。

## 9. Dockerの導入方法を選択する

WSL2でDockerを利用する主な方法は2つある。

| 方式 | A：Docker Desktop | B：Ubuntu内のDocker Engine |
| --- | --- | --- |
| daemonの稼働場所 | Desktopの管理するLinuxバックエンド | Ubuntuディストリビューション内 |
| 操作 | WindowsのGUIとWSL側CLI | Linux側CLI・systemd |
| 長所 | Windowsとの統合、GUI管理 | Linuxサーバーに近いサービス運用の学習 |
| 留意点 | インテグレーション設定、利用条件・組織ポリシー | Engineのインストール、権限・サービス管理 |

どちらにもDocker Composeを利用できる。初学者の端末には一つの標準方式を定める。両方式を無計画に混在させると、CLIがどのdaemonに接続しているのか分からなくなる。

### 9.1 すでに動いている環境を確認する

```bash
docker --version
docker compose version
docker context ls
docker context show
docker info
```

`docker --version` が表示されても、daemonへの接続が成功するとは限らない。`docker info` のServer情報、使用中のcontext、DOCKER_HOST等の設定、Desktopの稼働状況を確認する。

本プロジェクトではDocker 27.5.1とCompose 2.32.4で演習を開始した。これらのバージョン情報だけでは、Desktop方式とEngine方式のどちらかは断定できない。すでに利用できている環境では、今回の資料を理由に方式を変更する必要はない。

### 9.2 方式A：Docker Desktop

Windows側でDocker Desktopを導入する場合は組織の利用許可・ライセンス条件・動作要件を確認する。WSL2バックエンドを使用する設定で起動し、対象のUbuntuをWSL Integrationで有効にする。

Dockerの公式手順では、Desktopへ切り替える場合に、WSL内へ直接入れたDocker Engine / CLIとの競合を避けることが案内されている。既存のコンテナ、イメージ、Volumeの所在やデータのバックアップを確認せず、アンインストールや初期化を行わない。

### 9.3 方式B：Ubuntu内のDocker Engine

Ubuntuの対応リリース・アーキテクチャを確認し、Docker公式のaptリポジトリ導入手順に従う（末尾の公式資料）。リポジトリ登録を済ませた場合のパッケージ導入例：

```bash
sudo apt update
sudo apt install docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
```

systemdを利用する構成であれば、次で状態を確認する。

```bash
systemctl status docker
# Engineがインストール済みで停止している場合の起動
sudo systemctl start docker
```

dockerグループは実質的にroot相当の操作を可能にする。権限の問題を解決するためにDockerソケットを誰でも書き込めるようにしたり、管理者の許可なくグループへ利用者を追加したりしない。

### 9.4 動作確認

```bash
docker run --rm hello-world
docker compose version
```

hello-worldは必要に応じてレジストリからイメージを取得する。学内ネットワークが制限されている場合は利用可能な経路を管理者と確認する。

## 10. PostgreSQLを起動して開発する

既存の data-engineering-lab には compose.yaml と .env.example がある。実際の設定ファイルを確認してから起動する。

```bash
cd ~/data-engineering-lab
# .envが存在しない場合のみ、設定例から作成・必要な値を設定する
test -f .env || cp .env.example .env
chmod 600 .env
# 値を設定例のままにせず、実際に使う認証情報に変更する
git check-ignore .env

docker compose config --quiet
docker compose up -d --wait
docker compose ps
```

今回の構成ではPostgreSQL 17を使い、Ubuntu側の15432番ポートをコンテナ内の5432番ポートへマッピングしている。

```mermaid
flowchart LR
    A[UbuntuのPython: 127.0.0.1:15432] --> B[Docker公開ポート]
    B --> C[PostgreSQLコンテナ: 5432]
    C --> D[永続Volume]
    E[Windowsのブラウザ] --> F[WSL上のJupyterLab]
    F --> A
```

この図は今回のプロジェクトのローカル開発を想定したもの。DesktopやWSLのネットワーク設定によって経路は異なる。

```bash
docker compose exec db psql -U etl_user -d etl_lab
```

```sql
SELECT version();
SELECT current_database(), current_user;
SHOW timezone;
```

Pythonからは公開ポート（ホスト側15432）を使う。Compose内の別コンテナから接続する場合は通常サービス名（db）とコンテナ側の5432を使用する。psqlをコンテナ内で直接起動する場合は、その公開ポートを経由する必要はない。

### コンテナの停止と永続化

```bash
docker compose stop
docker compose start
docker compose down
```

`stop` は停止、`start` は既存コンテナの再開、`down` は通常コンテナとComposeネットワークを削除する。名前付きVolumeは通常のdownで残る。**down --volumes（-v）やvolume pruneはデータを失う可能性があり、日常の終了コマンドにしない。**

PythonのバッチやNotebookを実行中なら先に終了する。WSL停止時にコンテナが動き続けるとは想定しない。

## 11. Windows・WSL・Dockerのネットワークを理解する

| 通信 | 接続先の考え方 |
| --- | --- |
| Windowsのブラウザ → WSL上のJupyterLab | 通常はlocalhost:8888など。実際の起動URLを確認 |
| UbuntuのPython → DockerのPostgreSQL | 公開ポート127.0.0.1:15432（今回の例） |
| コンテナ → 同じCompose内のDB | サービス名db:5432 |
| WSL → Windows側サービス | NAT構成では通常WindowsホストIPを使用。ミラーモード等では異なる |

WSLの標準的なNATネットワークではWindows・WSLが異なるネットワーク環境に存在する。Windows 11の対応構成ではミラーネットワークも利用可能だが、問題解決のためだけに設定を無条件で切り替えない。

```bash
ip addr
ip route
ss -lntp
docker compose ps
```

接続に失敗した場合、対象サービスが動いているか、待受ポート・接続先アドレスが正しいか、ネットワーク境界・ファイアウォール・VPN・プロキシの影響があるかを順番に確認する。

ローカル学習用のDBは、必要がなければLANへ公開しない。データベースのポートは `127.0.0.1:15432:5432` のように公開範囲を絞る。本番環境や学外からのアクセス方法とは別に設計する。JupyterLabのURLに含まれるトークンも外部へ共有しない。

## 12. WSL2のリソース管理

Docker、Docker Volume、Pythonパッケージ、Notebookの出力等によってディスク使用量は増える。

```bash
free -h
df -h
du -sh ~/.cache .venv 2>/dev/null
docker system df
```

Ubuntu内の空き容量とWindowsの物理ディスクの空き容量は別に確認する。Linux側でファイルを削除しても、Windows側の仮想ディスク容量が直ちに縮まるとは限らない。VHDXの縮小等は公式の対応手順を確認してから行う。

必要であればWindows側の `%UserProfile%\.wslconfig` でWSL2全体のリソース上限を設定できる。

```ini
# 例：16GB以上・十分な論理CPUがあるPCでの調整例
[wsl2]
memory=8GB
processors=4
swap=2GB
```

これは必須設定ではない。ホストのスペックと用途に合わせ、変更前に既存の設定を記録する。反映には全WSL環境の停止・再起動が必要になる。

| ファイル | 適用範囲 |
| --- | --- |
| Windowsの .wslconfig | WSL2 VM全体のメモリ、CPU等 |
| Ubuntuの /etc/wsl.conf | 個別ディストリビューションの起動やsystemd等 |
| プロジェクトの compose.yaml | コンテナ構成 |
| プロジェクトの .env | アプリやComposeの設定値（認証情報等を含む場合がある） |

## 13. バックアップ・再構築

開発環境を「作って終わり」ではなく、別の環境で再現できるようにする。

- Git：コード、SQL、テスト、架空データ、設定例、手順。
- Python依存管理：Pythonとライブラリのバージョン。
- Docker：compose.yaml、利用イメージとバージョン。
- データベース：必要に応じてpg_dump等で論理バックアップ。
- WSL：必要に応じてディストリビューション全体をexport。

DBのバックアップ例（Ubuntu側、データを含むため公開リポジトリの外へ保存する）：

```bash
mkdir -p ~/private-backup
chmod 700 ~/private-backup
umask 077
docker compose exec -T db pg_dump -U etl_user -d etl_lab \
  -Fc > ~/private-backup/etl_lab.dump
```

コマンドの正常終了と、バックアップ内容の検証・復元手順を別途確認する。

WSL全体のバックアップ例（PowerShell）：

```powershell
# DBやバッチなどを先に正常停止し、実際のディストリビューション名を確認
wsl --list --verbose
wsl --terminate Ubuntu-22.04
New-Item -ItemType Directory -Force "$env:USERPROFILE\wsl-backup"
wsl --export Ubuntu-22.04 "$env:USERPROFILE\wsl-backup\Ubuntu-22.04.tar"
```

保存先の空き容量とアクセス権を確認する。tarには秘密情報や個人データが含まれる可能性があるので公開しない。Docker DesktopのバックエンドやWindows上にあるデータは、個別Ubuntuのexportだけで完全に保全されるとは限らない。Docker EngineやVolumeの所在を確認し、DBを個別にバックアップする。

`wsl --unregister` はディストリビューション内のデータを削除する破壊的操作であり、トラブル時の最初の対応にしない。

## 14. トラブルシューティングの考え方

下位層から順番に、まず状態を確認する。正常な層まで不用意に変更しない。

| 層 | 症状例 | 確認・対応先 |
| --- | --- | --- |
| 物理PC・BIOS/UEFI | 仮想化が無効、起動不可 | タスクマネージャー、メーカー・管理者 |
| Windows・ハイパーバイザー | WSL2の作成・起動が失敗 | wsl --status、Windows機能、公式トラブルシュート |
| WSL・Ubuntu | ディストリビューションが起動しない | wsl -l -v、OSの状態 |
| ファイル・権限 | Permission denied、ファイルが見つからない | pwd、ls -la、パス、権限 |
| Docker | daemonに接続できない | docker info、context、サービス状態 |
| PostgreSQL | Connection refused | docker compose ps、logs db、ポート |
| Python | ModuleNotFoundError | which python、python -m pip --version |
| Notebook | CLIでは動くがNotebookで失敗 | sys.executable、カーネル選択 |
| データ処理 | 重複、件数の不一致 | CSV、staging、SQL、テスト |

```bash
# 今回のプロジェクトの診断例
cd ~/data-engineering-lab
source .venv/bin/activate
git status -sb
which python
python --version
docker compose ps
docker compose logs --tail=30 db
```

学習者から相談を受けたら、「何をしようとしたか」「どの環境か」「何を実行したか」「実際のエラー」「直前に変更したこと」を共有してもらう。ログや画面の共有前に、認証情報・パス・個人情報のうち公開不要なものを伏せる。

### Windows PowerShellとUbuntuのコマンドを区別する

| Windows側 | Ubuntu側 |
| --- | --- |
| wsl -l -v | cat /etc/os-release |
| wsl --update | sudo apt update |
| wsl --shutdown | docker compose stop |
| Get-WindowsOptionalFeature | systemctl status |
| Windowsのユーザープロファイル | Linuxのホームディレクトリ |

WSLの更新とUbuntu内のパッケージ更新も別の操作。教材内のコマンドは、どちらのターミナルで実行するか意識する。

## 15. 学校での導入・サポート方針

### 標準化できる範囲

- Ubuntuのリリース、Pythonのバージョン、使用するDocker方式を指定する。
- GitHubでコード、compose.yaml、設定例、依存関係、演習手順を共有する。
- 端末の状態を確認するチェックリストを用意する。
- 診断コマンドを学習者自身が実行し、状況を説明できるようにする。

### 個別対応が必要な範囲

Windowsのエディションやバージョン、CPU、BIOS/UEFI、既存VM、管理者権限、セキュリティポリシー、ネットワーク制限、ハードウェア故障等は、教材だけでは解決できない場合がある。

教員がすべての機種を把握し、個人端末のファームウェア変更や復旧まで担うことは現実的ではない。サポート不能と判断する基準や相談先を事前に示し、学習機会を確保する。

### WSL2が利用できない場合の代替案

- 学校で用意した動作確認済みPCを利用する。
- 許可されたリモートLinuxサーバーへSSHまたはVS Code Remote SSHで接続する。
- 学校が提供するクラウド実習環境（例：AWS Academy等）を利用する。
- DBを必要としないPythonのデータ整形等は、許可された別環境で学習し、その後統合環境で検証する。

別のローカルVM製品も物理PCの仮想化要件に依存する場合があるため、BIOS/UEFIの制限を必ず回避できる代替手段ではない。クラウドには利用料金・権限・運用期限等の条件があるため、学校が提供する環境のルールを守る。

## 16. 学習環境の自己確認チェックリスト

- [ ] 自分のPCのOS・機種・CPU・仮想化の状態を説明できる。
- [ ] WSL2とHyper-Vの関係を説明できる。
- [ ] BIOS/UEFIの変更には個別の確認とサポート限界があることを理解している。
- [ ] WindowsとUbuntuのターミナルを区別できる。
- [ ] UbuntuのリリースとWSLのバージョンを確認できる。
- [ ] GitリポジトリがLinux側にある。
- [ ] Python仮想環境とNotebookカーネルが一致している。
- [ ] Dockerのdaemonがどの環境で動いているか確認できる。
- [ ] PostgreSQLを起動・停止し、接続先を説明できる。
- [ ] .envや実データをGitに登録しない。
- [ ] バックアップと環境再構築の違いを理解している。
- [ ] 問題が起きた層を切り分け、相談先を判断できる。

WSL2を起点に環境構築を学ぶ意義は、単にコマンドを実行できるようになることではない。どの層で何が動いているのか、障害が発生した際にどこを調べるべきか、どこまで自分が変更してよいかを理解することにある。

## 参考資料（公式）

- [Microsoft：WSLのインストール](https://learn.microsoft.com/ja-jp/windows/wsl/install)
- [Microsoft：WSL FAQ（WSL2とHyper-V）](https://learn.microsoft.com/en-us/windows/wsl/wsl2-faq)
- [Microsoft：WSLの基本的なコマンド](https://learn.microsoft.com/ja-jp/windows/wsl/basic-commands)
- [Microsoft：WSLのトラブルシューティング](https://learn.microsoft.com/ja-jp/windows/wsl/troubleshooting)
- [Microsoft Support：Windowsで仮想化を有効にする](https://support.microsoft.com/ja-jp/windows/experience/enable-virtualization-on-windows)
- [Microsoft：BitLocker FAQ](https://learn.microsoft.com/en-us/windows/security/operating-system-security/data-protection/bitlocker/faq)
- [Microsoft：WSLの詳細設定](https://learn.microsoft.com/ja-jp/windows/wsl/wsl-config)
- [Microsoft：WSLのsystemd](https://learn.microsoft.com/en-us/windows/wsl/systemd)
- [Microsoft：ファイルシステム間での作業](https://learn.microsoft.com/en-gb/windows/wsl/filesystems)
- [Microsoft：WSLのネットワーク](https://learn.microsoft.com/en-us/windows/wsl/networking)
- [VS Code：Developing in WSL](https://code.visualstudio.com/docs/remote/wsl)
- [Docker：DesktopのWSL2バックエンド](https://docs.docker.com/desktop/features/wsl/)
- [Docker：UbuntuへのDocker Engine導入](https://docs.docker.com/engine/install/ubuntu/)
- [Docker：Compose Pluginのインストール](https://docs.docker.com/compose/install/linux/)
- [Docker：Linuxインストール後の権限設定](https://docs.docker.com/engine/install/linux-postinstall/)
