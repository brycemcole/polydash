# polydash

Terminal dashboard for [Polymarket](https://polymarket.com) prediction markets. Shows the top active markets by volume with live prices and 24-hour changes.

## Install

```bash
pip install -r requirements.txt
```

## Usage

```bash
python polydash.py              # top 10 markets, 30s refresh
python polydash.py --top 20     # show more markets
python polydash.py --refresh 10 # faster updates
```

`Ctrl+C` to exit.

## Options

| Flag | Default | Description |
|------|---------|-------------|
| `--top` | 10 | Number of markets to display (max 25) |
| `--refresh` | 30 | Seconds between updates |

## How it works

Fetches live data from Polymarket's Gamma API, sorted by total volume. Each row shows up to 5 outcomes with prices in cents and 24-hour deltas. Uses the official `polymarket` CLI if installed, otherwise falls back to direct HTTP.

## Dependencies

- [Rich](https://github.com/Textualize/rich) — terminal UI rendering
- [Requests](https://requests.readthedocs.io) — HTTP client
