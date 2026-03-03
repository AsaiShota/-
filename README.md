# Hyperliquid ファンディングレート裁定ボット

Hyperliquidのパーペチュアル市場でファンディングレートを利用した裁定取引を自動化するボットです。

## 戦略概要

**ファンディングレート裁定**とは:
- ファンディングレートが高い(正) → ショートポジションを取ることでファンディングを受け取る
- ファンディングレートが低い(負) → ロングポジションを取ることでファンディングを受け取る
- 価格変動リスクはストップロスで管理

### 収益計算例 ($1000で運用)
- ファンディングレート: 0.01%/h (Hyperliquidは1時間ごとに受け取り)
- レバレッジ: 3x
- ポジションサイズ: $200 (最大ポジション設定)
- 1日の収益: 0.01% × 24回 × $200 × 3倍 = **$1.44/日**
- 年率換算: 約**263% APY** (ただし価格リスクあり)

## セットアップ

### 前提条件
- Python 3.11+
- Hyperliquidアカウントと資金

### インストール

```bash
pip install -r requirements.txt
```

### 設定

```bash
cp .env.example .env
# .envファイルを編集してAPIキーを設定
```

`.env`ファイルの設定:

```env
HL_WALLET_ADDRESS=0xYourWalletAddressHere
HL_PRIVATE_KEY=0xYourPrivateKeyHere
HL_NETWORK=testnet  # 本番はmainnet
```

### テストネットでの確認

まずテストネットで動作確認することを強く推奨します:

```bash
# ファンディングレートのスキャンのみ (APIキー不要ではない)
python main.py --scan-only

# ドライラン (注文は出さない)
python main.py --dry-run
```

### 本番運用

```bash
# 本番運用 (.envでHL_NETWORK=mainnetに設定)
python main.py
```

## リスク管理

| パラメータ | デフォルト値 | 説明 |
|-----------|------------|------|
| MAX_POSITION_USD | 200 | 1ポジションの最大サイズ (USD) |
| MAX_TOTAL_EXPOSURE_USD | 800 | 全ポジションの最大合計サイズ |
| LEVERAGE | 3 | レバレッジ倍率 |
| STOP_LOSS_PCT | 5% | ストップロス (エントリーから) |
| MAX_DRAWDOWN_PCT | 15% | 最大ドローダウン (超過時全決済) |
| MIN_FUNDING_RATE | 0.01%/8h | 取引対象の最小ファンディングレート |

## プロジェクト構成

```
├── main.py               # エントリーポイント・CLIインターフェース
├── config.py             # 設定管理
├── hyperliquid_client.py # Hyperliquid APIクライアント
├── strategy.py           # ファンディングレート裁定戦略
├── requirements.txt      # 依存パッケージ
├── .env.example          # 設定ファイルのテンプレート
└── logs/                 # ログファイル (自動作成)
```

## 重要な注意事項

> **警告**: 暗号資産取引は高リスクです。元本を失う可能性があります。
> 本ソフトウェアは教育目的で提供されており、投資助言ではありません。
> 必ずテストネットで十分にテストしてから本番環境で使用してください。

- 秘密鍵は絶対に公開しないでください
- `.env`ファイルをGitにコミットしないでください
- 最初は少額でテストすることを推奨します
