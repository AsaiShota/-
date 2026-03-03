"""
ファンディングレート裁定戦略

戦略の概要:
- Hyperliquidのファンディングレートは1時間ごとに支払われる (他取引所の8時間とは異なる)
- APIが返す funding フィールドは「時間あたり」のレート
- ファンディングレートが高い(正): ロング保有者がショート保有者に支払う
  → ショートポジションを持つことでファンディングを受け取れる
- ファンディングレートが低い(負): ショート保有者がロング保有者に支払う
  → ロングポジションを持つことでファンディングを受け取れる

リスク管理:
- ストップロスで価格変動リスクを制限
- 最大ドローダウン超過時は全ポジション決済
- ポジションサイズを資金に対して制限
"""
from dataclasses import dataclass
from loguru import logger
from typing import Any

from config import Config
from hyperliquid_client import HyperliquidClient


@dataclass
class TradeSignal:
    """取引シグナル"""
    coin: str
    side: str  # "long" or "short"
    funding_rate: float
    funding_rate_annual: float
    mark_price: float
    reason: str


@dataclass
class PositionResult:
    """ポジション操作の結果"""
    success: bool
    coin: str
    action: str
    message: str


class FundingRateArbitrageStrategy:
    """ファンディングレート裁定戦略"""

    def __init__(self, client: HyperliquidClient, config: Config) -> None:
        self.client = client
        self.config = config
        self.initial_account_value: float | None = None

    def scan_opportunities(self) -> list[TradeSignal]:
        """裁定機会をスキャン"""
        funding_rates = self.client.get_funding_rates()
        signals: list[TradeSignal] = []

        for fr in funding_rates:
            rate = fr["funding_rate"]
            abs_rate = abs(rate)

            # 最小閾値を超えるファンディングレートのみ対象
            if abs_rate < self.config.min_funding_rate:
                continue

            # 価格が0の銘柄はスキップ
            if fr["mark_price"] <= 0:
                continue

            # ファンディングレートが正: ショートが有利
            if rate > 0:
                signals.append(
                    TradeSignal(
                        coin=fr["coin"],
                        side="short",
                        funding_rate=rate,
                        funding_rate_annual=fr["funding_rate_annual"],
                        mark_price=fr["mark_price"],
                        reason=f"高ファンディングレート {rate*100:.4f}%/h (年率{fr['funding_rate_annual']*100:.1f}%)",
                    )
                )
            # ファンディングレートが負: ロングが有利
            else:
                signals.append(
                    TradeSignal(
                        coin=fr["coin"],
                        side="long",
                        funding_rate=rate,
                        funding_rate_annual=fr["funding_rate_annual"],
                        mark_price=fr["mark_price"],
                        reason=f"低ファンディングレート {rate*100:.4f}%/h (年率{fr['funding_rate_annual']*100:.1f}%)",
                    )
                )

        return signals

    def calculate_position_size(self, mark_price: float) -> float:
        """ポジションサイズを計算 (コイン数)"""
        account_value = self.client.get_account_value()
        max_notional = min(
            self.config.max_position_usd,
            account_value * self.config.leverage,
        )
        size = max_notional / mark_price
        # 小数点以下4桁に丸める
        return round(size, 4)

    def open_position(self, signal: TradeSignal) -> PositionResult:
        """ポジションを開く"""
        try:
            # レバレッジ設定
            self.client.set_leverage(signal.coin, self.config.leverage)

            # ポジションサイズ計算
            size = self.calculate_position_size(signal.mark_price)
            if size <= 0:
                return PositionResult(
                    success=False,
                    coin=signal.coin,
                    action="open",
                    message="ポジションサイズが0以下です",
                )

            is_buy = signal.side == "long"
            result = self.client.place_market_order(
                coin=signal.coin,
                is_buy=is_buy,
                size=size,
            )

            logger.info(
                f"ポジションオープン: {signal.side.upper()} {size} {signal.coin} @ {signal.mark_price} | {signal.reason}"
            )
            return PositionResult(
                success=True,
                coin=signal.coin,
                action="open",
                message=f"{signal.side} {size} {signal.coin} | {signal.reason}",
            )

        except Exception as e:
            logger.error(f"ポジションオープン失敗 {signal.coin}: {e}")
            return PositionResult(
                success=False,
                coin=signal.coin,
                action="open",
                message=str(e),
            )

    def close_position(self, position: dict[str, Any], reason: str) -> PositionResult:
        """ポジションを閉じる"""
        try:
            coin = position["coin"]
            size = abs(position["size"])
            is_buy = position["side"] == "short"  # ショートを閉じるにはBUY

            result = self.client.place_market_order(
                coin=coin,
                is_buy=is_buy,
                size=size,
                reduce_only=True,
            )

            logger.info(
                f"ポジションクローズ: {coin} | 理由: {reason} | "
                f"未実現PnL: {position['unrealized_pnl']:.2f} USD"
            )
            return PositionResult(
                success=True,
                coin=coin,
                action="close",
                message=f"クローズ成功 | 理由: {reason}",
            )

        except Exception as e:
            logger.error(f"ポジションクローズ失敗 {position['coin']}: {e}")
            return PositionResult(
                success=False,
                coin=position["coin"],
                action="close",
                message=str(e),
            )

    def check_stop_loss(self, position: dict[str, Any]) -> bool:
        """ストップロスをチェック"""
        entry_price = position["entry_price"]
        if entry_price <= 0:
            return False

        unrealized_pnl = position["unrealized_pnl"]
        # ポジション価値を概算 (size * entry_price)
        position_value = abs(position["size"]) * entry_price
        if position_value <= 0:
            return False

        loss_pct = -unrealized_pnl / position_value
        return loss_pct >= self.config.stop_loss_pct

    def check_max_drawdown(self, current_value: float) -> bool:
        """最大ドローダウンをチェック"""
        if self.initial_account_value is None:
            self.initial_account_value = current_value
            return False

        drawdown = (self.initial_account_value - current_value) / self.initial_account_value
        return drawdown >= self.config.max_drawdown_pct

    def should_close_for_low_funding(
        self,
        position: dict[str, Any],
        current_funding_rates: list[dict[str, Any]],
    ) -> bool:
        """ファンディングレートが低下した場合にクローズすべきか判定"""
        coin = position["coin"]
        rate_info = next((r for r in current_funding_rates if r["coin"] == coin), None)

        if rate_info is None:
            return True

        current_rate = rate_info["funding_rate"]
        # ファンディングレートが閾値の半分以下になったらクローズ
        threshold = self.config.min_funding_rate / 2

        if position["side"] == "short" and current_rate < threshold:
            return True
        if position["side"] == "long" and current_rate > -threshold:
            return True

        return False

    def run_cycle(self) -> None:
        """1サイクルの戦略を実行"""
        logger.info("=== 戦略サイクル開始 ===")

        # アカウント状態確認
        account_value = self.client.get_account_value()
        logger.info(f"口座残高: {account_value:.2f} USD")

        # 最大ドローダウンチェック
        if self.check_max_drawdown(account_value):
            logger.warning(
                f"最大ドローダウン超過! 全ポジションを決済します。"
                f"初期残高: {self.initial_account_value:.2f} -> 現在: {account_value:.2f}"
            )
            self._close_all_positions("最大ドローダウン超過")
            return

        # 現在のファンディングレート取得
        funding_rates = self.client.get_funding_rates()

        # オープンポジションの確認・管理
        open_positions = self.client.get_open_positions()
        logger.info(f"オープンポジション数: {len(open_positions)}")

        for position in open_positions:
            # ストップロスチェック
            if self.check_stop_loss(position):
                logger.warning(f"ストップロス発動: {position['coin']}")
                self.close_position(position, "ストップロス")
                continue

            # ファンディングレート低下チェック
            if self.should_close_for_low_funding(position, funding_rates):
                logger.info(f"ファンディングレート低下によりクローズ: {position['coin']}")
                self.close_position(position, "ファンディングレート低下")

        # 新規ポジション検討
        open_positions_updated = self.client.get_open_positions()
        if len(open_positions_updated) >= self.config.max_open_positions:
            logger.info(f"最大ポジション数({self.config.max_open_positions})に達しています")
            return

        # 裁定機会スキャン
        signals = self.scan_opportunities()
        existing_coins = {p["coin"] for p in open_positions_updated}

        for signal in signals:
            if len(open_positions_updated) >= self.config.max_open_positions:
                break

            # 既にポジションがある銘柄はスキップ
            if signal.coin in existing_coins:
                continue

            logger.info(
                f"シグナル検出: {signal.coin} {signal.side.upper()} | {signal.reason}"
            )
            result = self.open_position(signal)
            if result.success:
                existing_coins.add(signal.coin)

        logger.info("=== 戦略サイクル完了 ===\n")

    def _close_all_positions(self, reason: str) -> None:
        """全ポジションを決済"""
        positions = self.client.get_open_positions()
        for position in positions:
            self.close_position(position, reason)
