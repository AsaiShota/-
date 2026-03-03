"""
Hyperliquid ファンディングレート裁定ボット

使い方:
  1. .env.exampleをコピーして.envを作成し、APIキーを設定
  2. pip install -r requirements.txt
  3. python main.py

コマンドライン引数:
  --dry-run   : 実際の注文を出さずにシグナルのみ表示
  --scan-only : ファンディングレートのスキャンのみ実行して終了
"""
import argparse
import sys
import time
from loguru import logger
from rich.console import Console
from rich.table import Table

from config import load_config
from hyperliquid_client import HyperliquidClient
from strategy import FundingRateArbitrageStrategy


console = Console()


def setup_logger(log_level: str = "INFO") -> None:
    logger.remove()
    logger.add(
        sys.stdout,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
        level=log_level,
        colorize=True,
    )
    logger.add(
        "logs/bot_{time:YYYY-MM-DD}.log",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
        level="DEBUG",
        rotation="1 day",
        retention="30 days",
    )


def display_funding_rates(client: HyperliquidClient, top_n: int = 20) -> None:
    """ファンディングレートを表形式で表示"""
    funding_rates = client.get_funding_rates()

    table = Table(title="Hyperliquid ファンディングレート Top 20", show_header=True)
    table.add_column("銘柄", style="cyan", width=10)
    table.add_column("8時間レート", justify="right", width=14)
    table.add_column("年率換算", justify="right", width=12)
    table.add_column("推奨戦略", justify="center", width=12)
    table.add_column("マーク価格", justify="right", width=14)

    for fr in funding_rates[:top_n]:
        rate = fr["funding_rate"]
        rate_annual = fr["funding_rate_annual"]
        rate_str = f"{rate * 100:.4f}%"
        annual_str = f"{rate_annual * 100:.1f}%"

        if rate > 0:
            strategy_str = "[red]ショート[/red]"
            rate_color = "red"
        elif rate < 0:
            strategy_str = "[green]ロング[/green]"
            rate_color = "green"
        else:
            strategy_str = "-"
            rate_color = "white"

        table.add_row(
            fr["coin"],
            f"[{rate_color}]{rate_str}[/{rate_color}]",
            f"[{rate_color}]{annual_str}[/{rate_color}]",
            strategy_str,
            f"${fr['mark_price']:,.4f}",
        )

    console.print(table)


def display_positions(client: HyperliquidClient) -> None:
    """オープンポジションを表示"""
    positions = client.get_open_positions()
    account_value = client.get_account_value()

    console.print(f"\n[bold]口座残高: ${account_value:,.2f} USD[/bold]")

    if not positions:
        console.print("[yellow]オープンポジションなし[/yellow]\n")
        return

    table = Table(title=f"オープンポジション ({len(positions)}件)", show_header=True)
    table.add_column("銘柄", style="cyan")
    table.add_column("サイド", justify="center")
    table.add_column("サイズ", justify="right")
    table.add_column("エントリー価格", justify="right")
    table.add_column("未実現PnL", justify="right")

    for pos in positions:
        side_str = "[green]LONG[/green]" if pos["side"] == "long" else "[red]SHORT[/red]"
        pnl = pos["unrealized_pnl"]
        pnl_color = "green" if pnl >= 0 else "red"

        table.add_row(
            pos["coin"],
            side_str,
            f"{abs(pos['size']):.4f}",
            f"${pos['entry_price']:,.4f}",
            f"[{pnl_color}]${pnl:+.2f}[/{pnl_color}]",
        )

    console.print(table)


def run_bot(dry_run: bool = False) -> None:
    """ボットのメインループ"""
    config = load_config()
    client = HyperliquidClient(config)
    strategy = FundingRateArbitrageStrategy(client, config)

    console.print(
        f"\n[bold green]Hyperliquid ファンディングレート裁定ボット 起動[/bold green]\n"
        f"ネットワーク: {config.network}\n"
        f"最大ポジション: ${config.max_position_usd} USD\n"
        f"レバレッジ: {config.leverage}x\n"
        f"最小ファンディングレート: {config.min_funding_rate * 100:.4f}%/8h\n"
        f"ドライラン: {'有効' if dry_run else '無効'}\n"
    )

    if dry_run:
        logger.info("ドライランモード: 実際の注文は発注しません")

    try:
        while True:
            display_funding_rates(client)
            display_positions(client)

            if not dry_run:
                strategy.run_cycle()
            else:
                signals = strategy.scan_opportunities()
                if signals:
                    console.print(f"\n[bold]検出されたシグナル ({len(signals)}件):[/bold]")
                    for sig in signals[:5]:
                        console.print(
                            f"  {sig.coin} [{sig.side.upper()}] - {sig.reason}"
                        )

            logger.info(f"{config.check_interval_seconds}秒後に次のチェックを実行...")
            time.sleep(config.check_interval_seconds)

    except KeyboardInterrupt:
        logger.info("ボットを停止します...")
        console.print("\n[yellow]ボットを停止しました。[/yellow]")


def main() -> None:
    import os
    os.makedirs("logs", exist_ok=True)

    parser = argparse.ArgumentParser(
        description="Hyperliquid ファンディングレート裁定ボット"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="実際の注文を出さずにシグナルのみ表示",
    )
    parser.add_argument(
        "--scan-only",
        action="store_true",
        help="ファンディングレートをスキャンして表示して終了",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="ログレベル",
    )

    args = parser.parse_args()
    setup_logger(args.log_level)

    if args.scan_only:
        config = load_config()
        client = HyperliquidClient(config)
        display_funding_rates(client, top_n=30)
        display_positions(client)
        return

    run_bot(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
