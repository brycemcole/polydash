#!/usr/bin/env python3
"""
Polymarket terminal dashboard (live).

Shows top active markets by volume with up to 5 outcomes per row,
roughly inspired by the screenshot layout Bryce shared.
"""

from __future__ import annotations

import argparse
import json
import math
import time
import shutil
import subprocess
from datetime import datetime
from typing import Any, List, Tuple

import requests
from rich import box
from rich.align import Align
from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

API_URL = "https://gamma-api.polymarket.com/markets"
POLYMARKET_BIN = shutil.which("polymarket")


def _as_float(v: Any, default: float = 0.0) -> float:
    try:
        if v is None:
            return default
        return float(v)
    except Exception:
        return default


def _parse_list(value: Any) -> List[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


def _money_short(value: float) -> str:
    abs_v = abs(value)
    if abs_v >= 1_000_000_000:
        return f"${value / 1_000_000_000:.1f}B"
    if abs_v >= 1_000_000:
        return f"${value / 1_000_000:.1f}M"
    if abs_v >= 1_000:
        return f"${value / 1_000:.1f}K"
    return f"${value:,.0f}"


def _delta_text(delta_cents: float | None) -> Text:
    if delta_cents is None or math.isnan(delta_cents):
        return Text("—", style="dim")
    if abs(delta_cents) < 0.05:
        return Text("±0.0¢", style="dim")
    arrow = "▲" if delta_cents > 0 else "▼"
    style = "green" if delta_cents > 0 else "red"
    return Text(f"{arrow}{abs(delta_cents):.1f}¢", style=style)


def _build_outcome_cells(market: dict[str, Any], max_outcomes: int = 5) -> List[Tuple[str, Text]]:
    outcomes = _parse_list(market.get("outcomes"))
    prices = [_as_float(x, default=float("nan")) for x in _parse_list(market.get("outcomePrices"))]

    # Market-level 1d change is available; for binary markets we can mirror it.
    one_day_change = _as_float(market.get("oneDayPriceChange"), default=float("nan"))
    one_day_cents = one_day_change * 100 if not math.isnan(one_day_change) else None

    cells: List[Tuple[str, Text]] = []
    for i in range(max_outcomes):
        if i >= len(outcomes):
            cells.append(("", Text("")))
            continue

        name = str(outcomes[i])[:18]
        price = prices[i] * 100 if i < len(prices) and not math.isnan(prices[i]) else float("nan")
        price_str = f"{price:.1f}¢" if not math.isnan(price) else "—"

        delta: float | None = None
        if one_day_cents is not None:
            if len(outcomes) == 2:
                delta = one_day_cents if i == 0 else -one_day_cents
            elif i == 0:
                delta = one_day_cents

        cells.append((f"{name} {price_str}", _delta_text(delta)))

    return cells


def _fetch_markets_via_cli(fetch_limit: int) -> List[dict[str, Any]]:
    if not POLYMARKET_BIN:
        return []

    cmd = [
        POLYMARKET_BIN,
        "-o",
        "json",
        "markets",
        "list",
        "--limit",
        str(fetch_limit),
        "--active",
        "true",
        "--closed",
        "false",
    ]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25, check=False)
        if proc.returncode != 0:
            return []
        data = json.loads(proc.stdout)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _fetch_markets_via_http(fetch_limit: int) -> List[dict[str, Any]]:
    params = {
        "limit": fetch_limit,
        "active": "true",
        "closed": "false",
        "archived": "false",
    }
    response = requests.get(API_URL, params=params, timeout=20)
    response.raise_for_status()
    data = response.json()
    return data if isinstance(data, list) else []


def fetch_markets(limit: int = 12) -> List[dict[str, Any]]:
    fetch_limit = max(limit * 8, 150)

    # Prefer official polymarket CLI as requested; fall back to direct API.
    markets = _fetch_markets_via_cli(fetch_limit)
    if not markets:
        markets = _fetch_markets_via_http(fetch_limit)

    # Keep open, active markets sorted by total volume.
    filtered = [m for m in markets if m.get("active") is not False and m.get("closed") is not True]
    filtered.sort(key=lambda m: _as_float(m.get("volumeNum", m.get("volume"))), reverse=True)
    return filtered[:limit]


def build_dashboard(markets: List[dict[str, Any]], refreshed_at: datetime) -> Panel:
    title = Text("POLYMARKET TOP MARKETS", style="bold cyan")
    stamp = Text(refreshed_at.strftime("%b %d %H:%M:%S"), style="dim")

    table = Table(box=box.SIMPLE_HEAVY, expand=True, show_lines=False, pad_edge=False)

    table.add_column("#", style="bold")
    table.add_column("Market", overflow="fold", max_width=42)
    table.add_column("Volume", justify="right", style="yellow")
    table.add_column("24h Vol", justify="right", style="magenta")

    for i in range(1, 6):
        table.add_column(f"#{i}", overflow="fold", max_width=20)
        table.add_column("Δ24h", justify="right", max_width=7)

    for idx, market in enumerate(markets, start=1):
        market_name = str(market.get("question") or market.get("title") or "Untitled")
        volume_total = _money_short(_as_float(market.get("volumeNum", market.get("volume"))))
        volume_24h = _money_short(_as_float(market.get("volume24hr", market.get("volume24hrClob"))))

        outcome_cells = _build_outcome_cells(market, max_outcomes=5)

        row: List[Any] = [
            str(idx),
            market_name,
            volume_total,
            volume_24h,
        ]
        for label, delta in outcome_cells:
            row.append(label)
            row.append(delta)

        table.add_row(*row)

    legend = Text.assemble(
        ("Deltas: ", "dim"),
        ("▲ up ", "green"),
        ("▼ down ", "red"),
        ("(market-level where available) · prices in cents", "dim"),
    )

    header = Table.grid(expand=True)
    header.add_column(justify="left")
    header.add_column(justify="right")
    header.add_row(title, stamp)

    content = Group(header, table, Align.left(legend))
    return Panel(content, border_style="cyan", padding=(0, 1), title="Live", subtitle="Ctrl+C to exit")


def run(refresh_seconds: int, top_n: int) -> None:
    with Live(refresh_per_second=4, screen=True) as live:
        while True:
            try:
                markets = fetch_markets(limit=top_n)
                live.update(build_dashboard(markets, datetime.now()))
            except Exception as exc:
                err = Panel(
                    Text(f"Error fetching markets: {exc}", style="bold red"),
                    title="Polymarket Dashboard",
                    border_style="red",
                )
                live.update(err)
            time.sleep(max(3, refresh_seconds))


def main() -> None:
    parser = argparse.ArgumentParser(description="Polymarket terminal dashboard")
    parser.add_argument("--refresh", type=int, default=30, help="Refresh interval in seconds (default: 30)")
    parser.add_argument("--top", type=int, default=10, help="Number of top markets to display (default: 10)")
    args = parser.parse_args()

    run(refresh_seconds=args.refresh, top_n=max(3, min(args.top, 25)))


if __name__ == "__main__":
    main()
