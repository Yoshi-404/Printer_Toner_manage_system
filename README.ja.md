# Printer Toner Management System

[English](README.md) | [Português](README.pt-BR.md) | **日本語**

![トナー管理システム ダッシュボード](docs/screenshots/dashboard.png)

ネットワークプリンターの自動監視、SNMP（Printer MIB RFC 3805 およびベンダー独自 OID）によるサプライ残量・印刷枚数カウンターの取得、トナー在庫管理、消費予測を行う法人向けシステムです。

Python と Django で開発されており、一元的な可視化、事前アラート、交換履歴の追跡を必要とする IT 部門向けに設計されています。

---

## 主な機能

- **マルチバージョン SNMP 監視:** SNMPv1、SNMPv2c、SNMPv3（SHA/AES/DES による認証・暗号化）に対応しています。
- **認証情報の暗号化保存:** SNMP コミュニティ名およびパスワードは Fernet（AES-128 対称暗号、派生キーまたはカスタムキー）で暗号化してデータベースに保存します。
- **デフォルトで安全な設定:** 本番環境では `DEBUG=0`、`SECRET_KEY` の指定、明示的な `ALLOWED_HOSTS` の設定が必須です。
- **リアルタイムダッシュボード:** 登録済みプリンターの一覧、色別の残量パーセンテージ、異常・オフライン機器の即時判別が可能です。
- **TV モードパネル（NOC）:** `/tv/` に専用のダークテーマ・全画面（スクロール不要）レイアウトを備え、`/tv/dados/` から 30 秒ごとに JSON で自動更新します。
- **交換の自動検知:** トナー残量の急増を検知し、登録済み在庫から自動的に引き落としを行います。
- **残日数予測:** 過去 30 日間の実消費履歴をもとに、各カートリッジの残り使用可能日数を算出します。
- **定期自動収集:** Docker のデーモンサービスまたはサーバーの cron による定期実行に対応しています。
- **テストと CI:** SNMP クエリをモック化した単体・統合テスト一式を備え、GitHub Actions で複数の Python バージョンで実行されます。

---

## アーキテクチャと技術スタック

- **言語:** Python 3.10+
- **Web フレームワーク:** Django 5.x
- **WSGI サーバー:** Gunicorn
- **ネットワーク通信:** Net-SNMP (`snmpwalk`)
- **暗号化:** Cryptography (Fernet)
- **コンテナ化:** Docker / Docker Compose
- **テスト・CI:** Django Test Suite、GitHub Actions

### 収集およびパネル更新フロー

```mermaid
flowchart LR
    A["coletor_daemon.py / cron"] -->|snmpwalk v1/v2c/v3| B["ネットワークプリンター"]
    B -->|残量・カウンター| C["データベース (Django ORM)"]
    C -->|初回描画| D["GET /tv/"]
    C -->|30秒ごとのポーリング| E["GET /tv/dados/ (JSON)"]
    D --> F["TV モードパネル (NOC)"]
    E -->|リロードなしで更新| F
```

### アプリケーションルート一覧

| ルート | 説明 |
| :--- | :--- |
| `/` | 部署フィルター・危険機絞り込み・手動収集を備えたメインパネル |
| `/tv/` | 全画面・スクロール不要の TV モードパネル（NOC） |
| `/tv/dados/` | TV モードが 30 秒ごとに取得する JSON エンドポイント |
| `/impressora/<id>/` | プリンター詳細、取得履歴、交換記録 |
| `/estoque/` | トナー型番ごとの在庫管理と在庫不足アラート |
| `/coletar/` | バックグラウンドでの SNMP 手動収集トリガー |

---

## TV モードパネル（NOC）

`/tv/` は、オフィス内のテレビや IT 監視モニターで手動操作なしに常時表示するための画面です。

- **上部ヘッダー:** 稼働中プリンター総数、危険台数、オフライン台数、時計、全画面切替ボタンを表示します。
- **左カラム（要注意）:** オフライン・危険・警告状態のプリンターのみを優先順（`offline` -> `critical` -> `warning`）に表示し、正常を下回るサプライと推定残日数のみを抜き出して表示します。
- **右カラム（モザイク）:** 稼働中の全プリンターをコンパクトなグリッドで表示し、プリンター名、部署名、最低残量パーセンテージ（応答なしの場合は `OFF`）を確認できます。
- **フッター:** 在庫不足のトナー型番、最終収集時刻、画面の最終同期時刻を表示します。

### ステータス判定ルール

`L = TONER_LIMITE_ALERTA`（デフォルト値 `15`）とした場合の判定基準です。

| ステータス | 条件 | TV モードでの表示 |
| :--- | :--- | :--- |
| `off` | `online == False` | 左カラムで強調表示、モザイクでは `OFF` と表示 |
| `crit` | `online == True` かつ最低残量 `<= L` | 左カラムで強調表示、モザイクでは赤色で表示 |
| `warn` | `online == True` かつ `L < 最低残量 <= 2 * L` | 左カラムに表示、モザイクでは黄色で表示 |
| `ok` | `online == True` かつ最低残量 `> 2 * L` | モザイクのみに落ち着いた色調で表示 |
| `nd` | サプライ取得データなし | モザイクで `n/d` と表示 |

---

## セットアップ手順

### 方法 1: Docker Compose を使用（推奨）

Web アプリケーションと定期収集サービスを独立したコンテナで起動し、データベースを専用ボリュームに永続化します。

1. **リポジトリをクローン:**
   ```bash
   git clone https://github.com/Yoshi-404/Printer_Toner_manage_system.git
   cd Printer_Toner_manage_system
   ```

2. **環境変数を設定:**
   ```bash
   cp .env.example .env
   ```
   `.env` を開き、`DJANGO_SECRET_KEY` と `DJANGO_ALLOWED_HOSTS` を設定してください。

3. **サービスを起動:**
   ```bash
   docker compose up -d --build
   ```

4. **管理者ユーザーを作成:**
   ```bash
   docker compose exec web python manage.py createsuperuser
   ```

5. **アプリケーションへアクセス:**
   - 監視ダッシュボード: `http://localhost:8000/`
   - TV モードパネル（NOC）: `http://localhost:8000/tv/`
   - 管理画面: `http://localhost:8000/admin/`

6. **定期収集ログの確認:**
   ```bash
   docker compose logs -f coletor
   ```

---

### 方法 2: 手動セットアップ / 仮想環境

#### OS の前提条件

サーバーに `snmpwalk` コマンドをインストールしてください。
- **Ubuntu/Debian:**
  ```bash
  sudo apt update && sudo apt install -y snmp
  ```
- **Red Hat/CentOS/Fedora:**
  ```bash
  sudo dnf install -y net-snmp-utils
  ```
- **macOS:**
  ```bash
  brew install net-snmp
  ```
- **Windows:** Net-SNMP バイナリをインストールし、`bin` フォルダをシステム環境変数 `PATH` に追加してください。

#### 手順

1. **仮想環境を作成して有効化:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # Windows の場合: venv\Scripts\activate
   ```

2. **依存パッケージをインストール:**
   ```bash
   pip install -r requirements.txt
   ```

3. **環境変数を設定:**
   ```bash
   cp .env.example .env
   ```
   ローカル検証時は `DJANGO_DEBUG=1` を設定するか、`DJANGO_SECRET_KEY` に任意のキーを指定してください。

4. **マイグレーションを実行:**
   ```bash
   python manage.py migrate
   ```

5. **管理者ユーザーを作成:**
   ```bash
   python manage.py createsuperuser
   ```

6. **開発サーバーを起動:**
   ```bash
   python manage.py runserver 0.0.0.0:8000
   ```

---

## サーバーでの自動収集

Docker を使用しない場合は、`cron` に 3 時間ごとの収集タスクを登録してください。

```bash
0 */3 * * * cd /path/to/project && /path/to/project/venv/bin/python manage.py coletar_toner >> /var/log/toner_coleta.log 2>&1
```

ターミナルから随時手動実行することもできます。
```bash
python manage.py coletar_toner
```

---

## デモモード

ネットワーク上に実機がない状態で動作を確認する場合は、デモデータを利用できます。

```bash
# シミュレーション用のプリンターと履歴データを作成
python manage.py popular_demo

# デモモードで起動
TONER_DEMO=1 python manage.py runserver
```

---

## 自動テストの実行

テストスイートでは以下を検証します。
- SNMP 認証情報の暗号化および復号
- SNMPv1 / SNMPv2c / SNMPv3 のパラメータ構築と呼び出し
- Printer MIB の OID パーサーおよび Brother 固有ルール
- 並列収集、エラー処理、接続タイムアウト時の挙動
- 警告レベル判定、残日数推定、在庫自動引き落とし
- TV モードパネル（`/tv/`）の描画、アラート並び順、JSON 応答（`/tv/dados/`）

テストの実行コマンド:
```bash
DJANGO_DEBUG=1 python manage.py test toner --verbosity=2
```

---

## 設定および環境変数（.env）

| 変数 | デフォルト | 説明 |
| :--- | :--- | :--- |
| `DJANGO_DEBUG` | `0` | デバッグモード（本番は `0`、開発は `1`） |
| `DJANGO_SECRET_KEY` | *(本番環境では必須)* | アプリケーション固有の暗号鍵 |
| `DJANGO_ALLOWED_HOSTS` | *(本番環境では必須)* | 許可するドメイン・IP のカンマ区切りリスト |
| `DJANGO_DB_PATH` | `db.sqlite3` | SQLite ファイルパス（または Docker ボリューム） |
| `TONER_DEMO` | `0` | `1` の場合、ネットワーク問い合わせを行わず擬似データを生成 |
| `TONER_LIMITE_ALERTA` | `15` | 危険レベルとアラート通知を発生させる残量しきい値（%） |
| `TONER_SALTO_TROCA` | `30` | 自動交換記録とみなす残量上昇幅（%） |
| `SNMP_ENCRYPTION_KEY` | *(SECRET_KEY から派生)* | SNMP 認証情報用の 32 バイト base64 Fernet キー |
| `COLETA_INTERVALO_SEGUNDOS` | `10800` | Docker デーモンの収集間隔（10800 秒 = 3 時間） |

---

## GitHub リポジトリ設定

GitHub に公開する際の推奨設定です。

1. **Description と Topics:**
   - リポジトリのトップページ右上にある **About** 横の歯車アイコンをクリックします。
   - **Description:** `Corporate Django system for monitoring and managing printer toner levels via SNMP with Docker and SNMPv3 support.`
   - **Topics:** `django`, `python`, `snmp`, `snmpv3`, `printer-management`, `toner-monitoring`, `docker`, `devops`
2. **ライセンス:** ルートディレクトリに MIT ライセンスの `LICENSE` ファイルが含まれています。
3. **Continuous Integration:** `.github/workflows/django.yml` により、`main` ブランチへの push および pull request ごとにテストが自動実行されます。

---

## ライセンス

MIT ライセンスの下で公開されています。詳細は [LICENSE](LICENSE) を参照してください。
