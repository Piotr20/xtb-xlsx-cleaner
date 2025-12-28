# XTB Trade History Cleaner

A robust CLI tool for cleaning XTB trade history exports and transforming them into import-ready formats for portfolio tracking apps like **Snowball Analytics** and **Getquin**.

## Features

- 🎯 **Interactive wizard** - Step-by-step guide for file selection and options
- 🚀 **Easy to run** - Single command with `uv run` (launches wizard)
- 📊 **Multiple output formats** - Snowball Analytics, Getquin, or generic CSV
- 🔍 **Smart parsing** - Handles messy XTB export files automatically
- 🏦 **Account detection** - Recognizes IKE, IKZE, and regular accounts
- 💰 **Dividend support** - Extracts dividend payments and withholding tax
- 📈 **Open positions** - Includes current holdings in output
- 🔀 **Account merging** - Combine all accounts into a single output file
- 📅 **Date filtering** - Filter trades by date range
- 🚫 **CFD filtering** - Option to exclude CFD/index trades
- 📁 **Batch processing** - Process multiple files at once
- 🎨 **Beautiful CLI** - Rich terminal output with progress bars and summary tables
- ⚙️ **Config file support** - Save your preferences in `.xtb-cleaner.yaml`

## Quick Start

### Prerequisites

Install [uv](https://github.com/astral-sh/uv) (ultra-fast Python package manager):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env  # Add uv to PATH (or restart terminal)
```

### Global Installation (Optional)

To install `xtb` command globally for use from any directory:

```bash
cd xtb-xlsx-cleaner
./install.sh
export PATH="$HOME/.local/bin:$PATH"  # Add to ~/.zshrc to make permanent
```

Then you can use `xtb` from anywhere:

```bash
xtb                    # Interactive wizard
xtb --help             # Show help
xtb --merge            # Merge all accounts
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
├── .xtb-cleaner.yaml  ← Optional config file
└── ...
```

### Commands

```bash
# Interactive wizard (recommended - no arguments needed!)
uv run python -m xtb_cleaner

# Process all files from input/ → output/ (batch mode)
uv run python -m xtb_cleaner --no-interactive

# Process specific file (skips wizard)
uv run python -m xtb_cleaner input/account_2675791.xlsx

# Merge all accounts into a single output file
uv run python -m xtb_cleaner --no-interactive --merge

# Filter by date range
uv run python -m xtb_cleaner --no-interactive --from 2024-01-01 --to 2024-12-31

# Exclude CFD/index trades
uv run python -m xtb_cleaner --no-interactive --no-cfd

# Choose output format
uv run python -m xtb_cleaner --no-interactive --format snowball
uv run python -m xtb_cleaner --no-interactive --format getquin
uv run python -m xtb_cleaner --no-interactive --format generic

# Preview without saving files (with sample data)
uv run python -m xtb_cleaner --dry-run --preview

# Custom input/output directories
uv run python -m xtb_cleaner -i ./my_exports -o ./cleaned

# Output as Excel instead of CSV
uv run python -m xtb_cleaner --output-format xlsx
```

## Output Formats

### Snowball Analytics (default)

The `snowball` format produces a CSV ready for [Snowball Analytics](https://snowball-analytics.com/) import:

| Column   | Description                        |
| -------- | ---------------------------------- |
| Event    | Buy / Sell / Dividend              |
| Date     | Transaction date (YYYY-MM-DD)      |
| Symbol   | Ticker symbol                      |
| Price    | Price per unit (net for dividends) |
| Quantity | Number of shares (1 for dividends) |
| Currency | Transaction currency               |
| FeeTax   | Fees/taxes (withholding tax)       |
| Exchange | Stock exchange (WSE, NYSE...)      |
| Note     | Additional notes                   |

### Getquin

The `getquin` format is designed for [Getquin](https://www.getquin.com/) compatibility:

| Column   | Description                   |
| -------- | ----------------------------- |
| Type     | Buy / Sell / Dividend         |
| Date     | Transaction date (YYYY-MM-DD) |
| Ticker   | Clean ticker (no suffix)      |
| Shares   | Quantity (1 for dividends)    |
| Price    | Price per share               |
| Amount   | Total transaction amount      |
| Currency | Transaction currency          |
| Fees     | Transaction fees              |
| Notes    | Additional notes              |

### Generic

The `generic` format includes all available data:

- **Trades**: Position ID, Symbol, Ticker, Type, Quantity, Open/Close dates and prices, Purchase/Sale values, All fee breakdowns, Exchange, Currency, Account info
- **Dividends**: Symbol, Gross amount, Withholding tax, Net amount
- **Open Positions**: Current holdings with market prices and unrealized P/L

## Data Extracted

### Trades (CLOSED POSITION HISTORY)

- Position ID, Symbol, Trade Type (Buy/Sell)
- Open time, price, and value
- Close time, price, and value
- Commission, swap, rollover fees
- Gross profit/loss

### Dividends (CASH OPERATION HISTORY)

- Dividend date and amount
- Associated symbol
- Withholding tax (linked automatically)
- Net amount after tax

### Open Positions (OPEN POSITION sheet)

- Current holdings
- Open time and purchase price
- Current market price
- Unrealized profit/loss

## What Gets Cleaned

The tool automatically handles these XTB export quirks:

- ✅ Removes empty header rows (5 blank rows at top)
- ✅ Strips account metadata rows
- ✅ Handles multi-sheet XLSX files
- ✅ Removes "Total" summary row
- ✅ Converts dates from DD/MM/YYYY to YYYY-MM-DD
- ✅ Handles datetime objects from Excel
- ✅ Identifies account type from filename (IKE, IKZE, Regular)
- ✅ Links withholding tax to dividend entries

## Config File

Create a `.xtb-cleaner.yaml` file in your project directory or home folder to set default options:

```yaml
# .xtb-cleaner.yaml
default_format: snowball # snowball, getquin, or generic
output_dir: output # default output directory
exclude_cfd: false # exclude CFD trades by default
include_dividends: true # include dividend events
include_open_positions: true # include open positions
```

The config file is searched in this order:

1. `.xtb-cleaner.yaml` in current directory
2. `.xtb-cleaner.yml` in current directory
3. `.xtb-cleaner.yaml` in home directory

Command-line options always override config file settings.

## Account Types

The tool automatically detects account types from filenames:

| Pattern          | Account Type |
| ---------------- | ------------ |
| `account_ike_*`  | IKE          |
| `account_ikze_*` | IKZE         |
| `account_*`      | Regular      |

## Interactive Wizard

When you run `uv run python -m xtb_cleaner` without arguments, an interactive wizard guides you through:

1. **File Selection** - Choose which files to process (multi-select with trade count preview)
2. **Format Selection** - Pick output format (Snowball/Getquin/Generic)
3. **Output Directory** - Where to save cleaned files

All trades (including CFDs and indexes) are preserved by default. Use `--no-cfd` in batch mode if you want to exclude them.

## Example Output

```
╭──────────────────────────────────╮
│ XTB Trade History Cleaner v2.0.0 │
╰──────────────────────────────────╯

📂 Input:  /path/to/input
📂 Output: /path/to/output
📁 Found 3 file(s) to process

📋 Output format: Snowball Analytics

account_2675791_en_xlsx_2005-12-31_2025-12-22.xlsx
├── Account: 2675791 (REGULAR)
├── Currency: PLN
├── Trades: 28
└── Dividends: 1

account_ike_52537140_en_xlsx_2005-12-31_2025-12-22.xlsx
├── Account: 52537140 (IKE)
├── Currency: PLN
├── Trades: 9
└── Open positions: 54

account_ikze_52953880_en_xlsx_2005-12-31_2025-12-22.xlsx
├── Account: 52953880 (IKZE)
├── Currency: PLN
├── Trades: 9
├── Dividends: 5
└── Open positions: 33

✓ Saved: account_2675791_regular_snowball.csv
✓ Saved: account_52537140_ike_snowball.csv
✓ Saved: account_52953880_ikze_snowball.csv

                   Summary
┌─────────────────┬─────────────────────────┐
│ Files processed │ 3                       │
│ Total trades    │ 46                      │
│   └─ Stocks     │ 29                      │
│   └─ CFDs       │ 17                      │
│ Dividends       │ 6                       │
│ Open positions  │ 87                      │
│ Date range      │ 2025-02-10 → 2025-11-24 │
│ Output files    │ 3                       │
└─────────────────┴─────────────────────────┘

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
