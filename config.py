"""
設定管理モジュール
"""
import os
from dotenv import load_dotenv
from pydantic import BaseModel, field_validator

load_dotenv()


class Config(BaseModel):
    # Hyperliquid接続設定
    wallet_address: str
    private_key: str
    network: str = "testnet"  # "mainnet" or "testnet"

    # 取引設定
    max_position_usd: float = 200.0
    max_total_exposure_usd: float = 800.0
    min_funding_rate: float = 0.0001  # 年率換算前: 8時間あたり0.01%
    leverage: int = 3
    max_open_positions: int = 4

    # リスク管理
    stop_loss_pct: float = 0.05
    max_drawdown_pct: float = 0.15

    # ループ設定
    check_interval_seconds: int = 60  # ファンディングレートチェック間隔
    position_check_interval: int = 30  # ポジション確認間隔

    @field_validator("network")
    @classmethod
    def validate_network(cls, v: str) -> str:
        if v not in ("mainnet", "testnet"):
            raise ValueError("network must be 'mainnet' or 'testnet'")
        return v

    @field_validator("leverage")
    @classmethod
    def validate_leverage(cls, v: int) -> int:
        if not 1 <= v <= 10:
            raise ValueError("leverage must be between 1 and 10")
        return v


def load_config() -> Config:
    wallet_address = os.getenv("HL_WALLET_ADDRESS", "")
    private_key = os.getenv("HL_PRIVATE_KEY", "")

    if not wallet_address or not private_key:
        raise ValueError(
            ".envファイルにHL_WALLET_ADDRESSとHL_PRIVATE_KEYを設定してください。"
        )

    return Config(
        wallet_address=wallet_address,
        private_key=private_key,
        network=os.getenv("HL_NETWORK", "testnet"),
        max_position_usd=float(os.getenv("MAX_POSITION_USD", "200")),
        max_total_exposure_usd=float(os.getenv("MAX_TOTAL_EXPOSURE_USD", "800")),
        min_funding_rate=float(os.getenv("MIN_FUNDING_RATE", "0.0001")),
        leverage=int(os.getenv("LEVERAGE", "3")),
        max_open_positions=int(os.getenv("MAX_OPEN_POSITIONS", "4")),
        stop_loss_pct=float(os.getenv("STOP_LOSS_PCT", "0.05")),
        max_drawdown_pct=float(os.getenv("MAX_DRAWDOWN_PCT", "0.15")),
    )
