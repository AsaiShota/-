"""
Hyperliquid APIクライアント
"""
import eth_account
from eth_account.signers.local import LocalAccount
from hyperliquid.exchange import Exchange
from hyperliquid.info import Info
from loguru import logger
from typing import Any

from config import Config


class HyperliquidClient:
    """Hyperliquid取引所とのインターフェース"""

    def __init__(self, config: Config) -> None:
        self.config = config
        base_url = (
            "https://api.hyperliquid.xyz"
            if config.network == "mainnet"
            else "https://api.hyperliquid-testnet.xyz"
        )

        self.account: LocalAccount = eth_account.Account.from_key(config.private_key)
        self.info = Info(base_url=base_url, skip_ws=True)
        self.exchange = Exchange(
            wallet=self.account,
            base_url=base_url,
        )
        logger.info(
            f"Hyperliquidクライアント初期化完了 | ネットワーク: {config.network} | "
            f"ウォレット: {self.account.address}"
        )

    def get_all_mids(self) -> dict[str, float]:
        """全銘柄の中値価格を取得"""
        mids = self.info.all_mids()
        return {coin: float(price) for coin, price in mids.items()}

    def get_funding_rates(self) -> list[dict[str, Any]]:
        """全銘柄のファンディングレートを取得"""
        meta_and_asset_ctxs = self.info.meta_and_asset_ctxs()
        universe = meta_and_asset_ctxs[0]["universe"]
        asset_ctxs = meta_and_asset_ctxs[1]

        results = []
        for i, asset_info in enumerate(universe):
            if i >= len(asset_ctxs):
                break
            ctx = asset_ctxs[i]
            funding_rate = float(ctx.get("funding", 0))
            open_interest = float(ctx.get("openInterest", 0))
            mark_price = float(ctx.get("markPx", 0))

            results.append(
                {
                    "coin": asset_info["name"],
                    "funding_rate": funding_rate,  # 1時間あたりの割合
                    "funding_rate_annual": funding_rate * 24 * 365,  # 年率換算 (1時間×24×365)
                    "open_interest": open_interest,
                    "mark_price": mark_price,
                }
            )

        return sorted(results, key=lambda x: abs(x["funding_rate"]), reverse=True)

    def get_user_state(self) -> dict[str, Any]:
        """アカウント状態を取得"""
        return self.info.user_state(self.config.wallet_address)

    def get_open_positions(self) -> list[dict[str, Any]]:
        """オープンポジションを取得"""
        state = self.get_user_state()
        positions = []

        for pos in state.get("assetPositions", []):
            position = pos.get("position", {})
            szi = float(position.get("szi", 0))
            if szi != 0:
                positions.append(
                    {
                        "coin": position.get("coin", ""),
                        "size": szi,
                        "side": "long" if szi > 0 else "short",
                        "entry_price": float(position.get("entryPx", 0)),
                        "unrealized_pnl": float(position.get("unrealizedPnl", 0)),
                        "leverage": position.get("leverage", {}),
                        "liquidation_px": position.get("liquidationPx"),
                    }
                )

        return positions

    def get_account_value(self) -> float:
        """口座残高(USD)を取得"""
        state = self.get_user_state()
        return float(state.get("marginSummary", {}).get("accountValue", 0))

    def place_market_order(
        self,
        coin: str,
        is_buy: bool,
        size: float,
        reduce_only: bool = False,
    ) -> dict[str, Any]:
        """成行注文を発注"""
        side_str = "BUY" if is_buy else "SELL"
        logger.info(
            f"成行注文: {side_str} {size} {coin} | reduce_only={reduce_only}"
        )
        result = self.exchange.market_open(
            coin=coin,
            is_buy=is_buy,
            sz=size,
            px=None,
            slippage=0.01,
            cloid=None,
        ) if not reduce_only else self.exchange.market_close(
            coin=coin,
            sz=size,
            px=None,
            slippage=0.01,
            cloid=None,
        )
        return result

    def set_leverage(self, coin: str, leverage: int, is_cross: bool = True) -> dict[str, Any]:
        """レバレッジを設定"""
        result = self.exchange.update_leverage(
            leverage=leverage,
            coin=coin,
            is_cross=is_cross,
        )
        logger.info(f"レバレッジ設定: {coin} {leverage}x {'クロス' if is_cross else 'アイソレート'}")
        return result
