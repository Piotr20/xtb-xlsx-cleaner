# XTB Trade History Cleaner

A robust CLI tool for cleaning XTB trade history exports and transforming them into import-ready formats for portfolio tracking apps like **Snowball Analytics** and **Getquin**.

## Features

- 🚀 **Easy to run** - Single command with `uv run`
- 📊 **Multiple output formats** - Snowball Analytics, Getquin, or generic CSV
- 🔍 **Smart parsing** - Handles messy XTB export files automatically
- 🏦 **Account detection** - Recognizes IKE, IKZE, and regular accounts
- 🚫 **CFD filtering** - Option to exclude CFD/index trades
- 📁 **Batch processing** - Process multiple files at once
- 🎨 **Beautiful CLI** - Rich terminal output with progress and summaries

## Quick Start

### Prerequisites

Install [uv](https://github.com/astral-sh/uv) (ultra-fast Python package manager):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env  # Add uv to PATH (or restart terminal)
```

### Usage

Navigate to this directory and run:

```bash
cd /path/to/xtb-xlsx-cleaner
```

### Folder Structure

```
xtb-xlsx-cleaner/
├── input/          ← Drop your XTB export files here
│   └── account_*.xlsx
├── output/         ← Cleaned files appear here
│   └── *_snowball.csv
└── ...
```

### Commands

```bash
# Process all files from input/ → output/
uv run python -m xtb_cleaner

# Exclude CFD trades (keep only stocks/ETFs)
uv run python -m xtb_cleaner --no-cfd

# Choose output format
uv run python -m xtb_cleaner --format snowball   # Default
uv run python -m xtb_cleaner --format getquin
uv run python -m xtb_cleaner --format generic

# Preview without saving files
uv run python -m xtb_cleaner --dry-run

# Custom input/output directories
uv run python -m xtb_cleaner -i ./my_exports -o ./cleaned

# Output as Excel instead of CSV
uv run python -m xtb_cleaner --output-format xlsx
```

## Output Formats

### Snowball Analytics (default)

The `snowball` format produces a CSV ready for [Snowball Analytics](https://snowball-analytics.com/) import:

| Column   | Description                   |
| -------- | ----------------------------- |
| Event    | Buy / Sell                    |
| Date     | Transaction date (YYYY-MM-DD) |
| Symbol   | Ticker symbol                 |
| Price    | Price per unit                |
| Quantity | Number of shares              |
| Currency | Transaction currency          |
| FeeTax   | Fees and taxes combined       |
| Exchange | Stock exchange (WSE, NYSE...) |
| Note     | Additional notes              |

### Getquin

The `getquin` format is designed for [Getquin](https://www.getquin.com/) compatibility:

| Column   | Description                   |
| -------- | ----------------------------- |
| Type     | Buy / Sell                    |
| Date     | Transaction date (YYYY-MM-DD) |
| Ticker   | Clean ticker (no suffix)      |
| Shares   | Quantity                      |
| Price    | Price per share               |
| Amount   | Total transaction amount      |
| Currency | Transaction currency          |
| Fees     | Transaction fees              |
| Notes    | Additional notes              |

### Generic

The `generic` format includes all available trade data:

- Position ID, Symbol, Ticker, Type, Quantity
- Open/Close dates and prices
- Purchase/Sale values
- All fee breakdowns
- Exchange, Currency, Account info

## What Gets Cleaned

The tool automatically handles these XTB export quirks:

- ✅ Removes empty header rows (5 blank rows at top)
- ✅ Strips account metadata rows
- ✅ Removes "CLOSED POSITION HISTORY" section headers
- ✅ Fixes leading empty columns
- ✅ Removes "Total" summary row
- ✅ Converts dates from DD/MM/YYYY to YYYY-MM-DD
- ✅ Identifies account type from filename (IKE, IKZE, Regular)

## Account Types

The tool automatically detects account types from filenames:

| Pattern          | Account Type |
| ---------------- | ------------ |
| `account_ike_*`  | IKE          |
| `account_ikze_*` | IKZE         |
| `account_*`      | Regular      |

## Example Output

```
╭──────────────────────────────────────────────╮
│  XTB Trade History Cleaner v1.0.0            │
╰──────────────────────────────────────────────╯

📁 Found 3 file(s) to process

📋 Output format: Snowball Analytics
🚫 CFD/Index trades will be excluded

account_2675791_en_xlsx_2005-12-31_2025-12-22.xlsx
├── Account: 2675791 (REGULAR)
├── Currency: PLN
├── Trades found: 13
├── Filtered: 15 CFD trades removed
└── ✓ Saved: output/account_2675791_snowball.csv

╭─────────────────────────────────────╮
│ Summary                             │
│                                     │
│   Total trades processed: 45        │
│   Stocks: 32 | CFDs: 13 (excluded)  │
╰─────────────────────────────────────╯
  Date range: 2025-02-05 → 2025-11-24

✓ Output saved to: /path/to/output
```

## Development

```bash
# Install dev dependencies
uv sync --dev

# Run linting
uv run ruff check .

# Run tests
uv run pytest
```

## License

MIT
