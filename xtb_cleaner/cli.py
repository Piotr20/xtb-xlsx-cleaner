"""
CLI interface for XTB Trade History Cleaner.

Provides a rich, user-friendly command-line interface with progress indicators,
colored output, and comprehensive summaries.
"""

import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import click
import pandas as pd
import questionary
import yaml
from prompt_toolkit.styles import Style as PromptStyle
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich.tree import Tree

from . import __version__
from .models import AccountType, AssetType, OpenPosition, ProcessingResult, Trade
from .parser import parse_xtb_file
from .transformers import BaseTransformer, get_transformer


console = Console()


# Default config values
DEFAULT_CONFIG = {
    "default_format": "snowball",
    "output_dir": "output",
    "exclude_cfd": False,
    "include_dividends": True,
    "include_open_positions": True,
}


def load_config() -> dict:
    """
    Load configuration from .xtb-cleaner.yaml if it exists.
    
    Returns:
        Config dict merged with defaults
        
    Example:
        >>> config = load_config()
        >>> config["default_format"]
        'snowball'
    """
    config = DEFAULT_CONFIG.copy()
    config_paths = [
        Path.cwd() / ".xtb-cleaner.yaml",
        Path.cwd() / ".xtb-cleaner.yml",
        Path.home() / ".xtb-cleaner.yaml",
    ]
    
    for config_path in config_paths:
        if config_path.exists():
            try:
                with open(config_path) as f:
                    user_config = yaml.safe_load(f) or {}
                    config.update(user_config)
                break
            except Exception:
                pass  # Ignore malformed config files
    
    return config


def filter_by_date_range(
    result: ProcessingResult,
    from_date: Optional[datetime],
    to_date: Optional[datetime],
) -> ProcessingResult:
    """
    Filter trades, dividends, and positions by date range.
    
    Args:
        result: Processing result to filter
        from_date: Start date (inclusive)
        to_date: End date (inclusive)
        
    Returns:
        New ProcessingResult with filtered data
    """
    if from_date is None and to_date is None:
        return result
    
    def in_range(dt: datetime) -> bool:
        if from_date and dt < from_date:
            return False
        if to_date and dt > to_date:
            return False
        return True
    
    filtered_trades = [t for t in result.trades if in_range(t.close_time)]
    filtered_dividends = [d for d in result.dividends if in_range(d.date)]
    filtered_positions = [p for p in result.open_positions if in_range(p.open_time)]
    
    # Count how many were filtered
    trades_date_filtered = len(result.trades) - len(filtered_trades)
    
    return ProcessingResult(
        source_file=result.source_file,
        account=result.account,
        trades=filtered_trades,
        dividends=filtered_dividends,
        open_positions=filtered_positions,
        trades_filtered=result.trades_filtered + trades_date_filtered,
        errors=result.errors,
        warnings=result.warnings,
    )


def merge_results(results: list[ProcessingResult]) -> ProcessingResult:
    """
    Merge multiple ProcessingResults into one.
    
    Args:
        results: List of ProcessingResults to merge
        
    Returns:
        Single merged ProcessingResult
    """
    if not results:
        raise ValueError("No results to merge")
    
    if len(results) == 1:
        return results[0]
    
    all_trades: list[Trade] = []
    all_dividends = []
    all_positions = []
    all_errors = []
    all_warnings = []
    total_filtered = 0
    
    for result in results:
        all_trades.extend(result.trades)
        all_dividends.extend(result.dividends)
        all_positions.extend(result.open_positions)
        all_errors.extend(result.errors)
        all_warnings.extend(result.warnings)
        total_filtered += result.trades_filtered
    
    # Sort by date
    all_trades.sort(key=lambda t: t.close_time)
    all_dividends.sort(key=lambda d: d.date)
    all_positions.sort(key=lambda p: p.open_time)
    
    # Use first account as base, but mark as merged
    base_account = results[0].account
    
    from .models import Account
    merged_account = Account(
        account_id="merged",
        account_type=base_account.account_type,
        currency=base_account.currency,
        owner_name=base_account.owner_name,
    )
    
    return ProcessingResult(
        source_file="merged",
        account=merged_account,
        trades=all_trades,
        dividends=all_dividends,
        open_positions=all_positions,
        trades_filtered=total_filtered,
        errors=all_errors,
        warnings=all_warnings,
    )


def find_xtb_files(directory: Path) -> list[Path]:
    """
    Find all XTB export files in a directory.
    
    Args:
        directory: Directory to search
        
    Returns:
        List of paths to XTB export files
    """
    files = []
    for pattern in ["account_*.xlsx", "account_*.csv"]:
        files.extend(directory.glob(pattern))
    
    # Remove duplicates (same file in both formats)
    # Prefer XLSX over CSV if both exist
    seen_stems = set()
    unique_files = []
    
    # Sort to ensure XLSX comes before CSV for same stem
    for f in sorted(files, key=lambda x: (x.stem, x.suffix)):
        if f.stem not in seen_stems:
            seen_stems.add(f.stem)
            unique_files.append(f)
    
    return unique_files


def format_account_type(account_type: AccountType) -> str:
    """Format account type with color."""
    colors = {
        AccountType.REGULAR: "cyan",
        AccountType.IKE: "green",
        AccountType.IKZE: "magenta",
    }
    color = colors.get(account_type, "white")
    return f"[{color}]{account_type.value}[/{color}]"


def get_asset_type_color(asset_type: AssetType) -> str:
    """Get color for asset type display."""
    colors = {
        AssetType.STOCK: "green",
        AssetType.ETF: "cyan",
        AssetType.ETC: "yellow",
        AssetType.ETN: "yellow",
        AssetType.REIT: "blue",
        AssetType.CFD: "dim",
        AssetType.INDEX: "dim",
        AssetType.FOREX: "magenta",
        AssetType.CRYPTO: "bright_yellow",
        AssetType.COMMODITY: "yellow",
        AssetType.UNKNOWN: "dim",
    }
    return colors.get(asset_type, "white")


def get_asset_type_icon(asset_type: AssetType) -> str:
    """Get icon for asset type display."""
    icons = {
        AssetType.STOCK: "📈",
        AssetType.ETF: "📊",
        AssetType.ETC: "🪙",
        AssetType.ETN: "📜",
        AssetType.REIT: "🏢",
        AssetType.CFD: "📉",
        AssetType.INDEX: "📉",
        AssetType.FOREX: "💱",
        AssetType.CRYPTO: "₿",
        AssetType.COMMODITY: "🥇",
        AssetType.UNKNOWN: "❓",
    }
    return icons.get(asset_type, "•")


def collect_asset_stats(results: list[ProcessingResult]) -> dict:
    """
    Collect detailed asset statistics from processing results.
    
    Returns a dict with:
    - trades_by_type: {AssetType: count}
    - positions_by_type: {AssetType: count}
    - symbols_by_type: {AssetType: set of symbols}
    - total_value_by_type: {AssetType: Decimal}
    """
    from collections import defaultdict
    from decimal import Decimal
    
    stats = {
        "trades_by_type": defaultdict(int),
        "positions_by_type": defaultdict(int),
        "symbols_by_type": defaultdict(set),
        "position_value_by_type": defaultdict(lambda: Decimal("0")),
        "position_pnl_by_type": defaultdict(lambda: Decimal("0")),
        "dividend_count": 0,
        "dividend_total": Decimal("0"),
    }
    
    for result in results:
        # Count trades by asset type
        for trade in result.trades:
            asset_type = trade.asset_type
            stats["trades_by_type"][asset_type] += 1
            stats["symbols_by_type"][asset_type].add(trade.symbol)
        
        # Count open positions by asset type
        for position in result.open_positions:
            asset_type = position.asset_type
            stats["positions_by_type"][asset_type] += 1
            stats["symbols_by_type"][asset_type].add(position.symbol)
            stats["position_value_by_type"][asset_type] += position.purchase_value
            stats["position_pnl_by_type"][asset_type] += position.gross_profit_loss
        
        # Count dividends
        stats["dividend_count"] += len(result.dividends)
        for div in result.dividends:
            stats["dividend_total"] += div.net_amount
    
    return stats


def get_trade_count_preview(file_path: Path) -> str:
    """
    Get a quick preview of trade count for a file.
    
    This is used in the interactive wizard to show trade counts in file selection.
    May be slow for large files - consider making this optional in the future.
    
    Args:
        file_path: Path to the XTB file
        
    Returns:
        String with trade count or "?" if parsing fails
    """
    try:
        # Quick parse without filtering to get trade count
        result = parse_xtb_file(file_path, exclude_cfd=False)
        total = len(result.trades) + result.trades_filtered
        return f"{total} trade{'s' if total != 1 else ''}"
    except Exception:
        return "?"


def process_files(
    file_list: list[Path],
    no_cfd: bool,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
) -> tuple[list[ProcessingResult], int, int, int, int, int, int]:
    """
    Process XTB files and return results.
    
    Args:
        file_list: List of file paths to process
        no_cfd: Whether to exclude CFD trades
        from_date: Optional start date filter
        to_date: Optional end date filter
        
    Returns:
        Tuple of (results, total_trades, total_filtered, total_stocks, total_cfds, total_dividends, total_open_positions)
    """
    all_results = []
    total_trades = 0
    total_filtered = 0
    total_stocks = 0
    total_cfds = 0
    total_dividends = 0
    total_open_positions = 0
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("Processing files...", total=len(file_list))
        
        for file_path in file_list:
            progress.update(task, description=f"Processing {file_path.name}...")
            
            try:
                result = parse_xtb_file(file_path, exclude_cfd=no_cfd)
                
                # Apply date filter if specified
                if from_date or to_date:
                    result = filter_by_date_range(result, from_date, to_date)
                
                all_results.append(result)
                
                # Count asset types before filtering
                stocks = sum(1 for t in result.trades if not t.is_cfd)
                cfds = result.trades_filtered if no_cfd else sum(1 for t in result.trades if t.is_cfd)
                
                total_trades += len(result.trades) + result.trades_filtered
                total_filtered += result.trades_filtered
                total_stocks += stocks
                total_cfds += cfds
                total_dividends += len(result.dividends)
                total_open_positions += len(result.open_positions)
                
                progress.advance(task)
                
            except Exception as e:
                console.print(f"[red]✗ Error processing {file_path.name}: {e}[/red]")
                progress.advance(task)
                continue
    
    return all_results, total_trades, total_filtered, total_stocks, total_cfds, total_dividends, total_open_positions


def display_results(
    all_results: list[ProcessingResult],
    total_trades: int,
    total_stocks: int,
    total_cfds: int,
    total_dividends: int,
    total_open_positions: int,
    no_cfd: bool,
    output_dir: Path,
    transformer: BaseTransformer,
    dry_run: bool,
    output_format: str,
    show_preview: bool = False,
    merge_accounts: bool = False,
) -> list[Path]:
    """
    Display processing results and save output files.
    
    Args:
        all_results: List of processing results
        total_trades: Total number of trades
        total_stocks: Total number of stock trades
        total_cfds: Total number of CFD trades
        total_dividends: Total number of dividends
        total_open_positions: Total number of open positions
        no_cfd: Whether CFDs were excluded
        output_dir: Output directory
        transformer: Transformer to use for output
        dry_run: If True, don't save files
        output_format: Output file format (csv/xlsx)
        show_preview: If True, show sample data preview
        merge_accounts: If True, merge all accounts into one file
        
    Returns:
        List of saved file paths
    """
    saved_files: list[Path] = []
    
    # Display results for each file
    for result in all_results:
        file_name = Path(result.source_file).name
        
        # Create a tree for this file
        tree = Tree(f"[bold]{file_name}[/bold]")
        tree.add(f"Account: [cyan]{result.account.account_id}[/cyan] ({format_account_type(result.account.account_type)})")
        tree.add(f"Currency: [yellow]{result.account.currency}[/yellow]")
        tree.add(f"Trades: [green]{len(result.trades)}[/green]")
        
        if result.dividends:
            tree.add(f"Dividends: [magenta]{len(result.dividends)}[/magenta]")
        
        if result.open_positions:
            tree.add(f"Open positions: [blue]{len(result.open_positions)}[/blue]")
        
        if result.trades_filtered > 0:
            tree.add(f"Filtered: [dim]{result.trades_filtered} trades excluded[/dim]")
        
        if result.errors:
            for error in result.errors:
                tree.add(f"[red]✗ {error}[/red]")
        
        if result.warnings:
            for warning in result.warnings:
                tree.add(f"[yellow]⚠ {warning}[/yellow]")
        
        console.print(tree)
        console.print()
    
    # If merging accounts, combine all results
    if merge_accounts and len(all_results) > 1:
        merged = merge_results(all_results)
        results_to_save = [merged]
        console.print(f"[dim]Merging {len(all_results)} accounts into single output...[/dim]")
        console.print()
    else:
        results_to_save = all_results
    
    # Save output files
    for result in results_to_save:
        has_data = result.trades or result.dividends or result.open_positions
        if not dry_run and has_data:
            output_path = transformer.save(result, output_dir, format=output_format)
            saved_files.append(output_path)
            console.print(f"[green]✓ Saved: {output_path.name}[/green]")
        elif dry_run and has_data:
            console.print(f"[dim]→ Would save to: {output_dir}[/dim]")
            
            # Show preview if requested
            if show_preview:
                df = transformer.transform(result)
                if not df.empty:
                    console.print()
                    console.print("[bold]Preview (first 5 rows):[/bold]")
                    preview = df.head(5).to_string(index=False)
                    console.print(f"[dim]{preview}[/dim]")
                    console.print()
    
    console.print()
    
    # Print beautiful summary
    if all_results:
        # Collect detailed asset statistics
        stats = collect_asset_stats(all_results)
        
        # ═══════════════════════════════════════════════════════════════
        # CLOSED TRADES BREAKDOWN
        # ═══════════════════════════════════════════════════════════════
        if stats["trades_by_type"]:
            trades_table = Table(
                title="[bold]Closed Trades[/bold]",
                border_style="dim",
                show_header=True,
                header_style="bold dim",
            )
            trades_table.add_column("Asset Type", style="bold")
            trades_table.add_column("Count", justify="right")
            trades_table.add_column("Symbols", style="dim")
            
            # Sort by count descending
            sorted_trades = sorted(
                stats["trades_by_type"].items(),
                key=lambda x: x[1],
                reverse=True
            )
            
            for asset_type, count in sorted_trades:
                icon = get_asset_type_icon(asset_type)
                color = get_asset_type_color(asset_type)
                symbols = stats["symbols_by_type"].get(asset_type, set())
                # Show first few symbols
                symbol_list = sorted(symbols)[:5]
                symbol_str = ", ".join(symbol_list)
                if len(symbols) > 5:
                    symbol_str += f" (+{len(symbols) - 5} more)"
                
                trades_table.add_row(
                    f"{icon} [{color}]{asset_type.value}[/{color}]",
                    f"[{color}]{count}[/{color}]",
                    symbol_str,
                )
            
            # Total row
            total = sum(stats["trades_by_type"].values())
            trades_table.add_row("", "", "", end_section=True)
            trades_table.add_row("[bold]Total[/bold]", f"[bold]{total}[/bold]", "")
            
            console.print(trades_table)
            console.print()
        
        # ═══════════════════════════════════════════════════════════════
        # OPEN POSITIONS BREAKDOWN
        # ═══════════════════════════════════════════════════════════════
        if stats["positions_by_type"]:
            positions_table = Table(
                title="[bold]Open Positions (Current Holdings)[/bold]",
                border_style="dim",
                show_header=True,
                header_style="bold dim",
            )
            positions_table.add_column("Asset Type", style="bold")
            positions_table.add_column("Count", justify="right")
            positions_table.add_column("Value", justify="right")
            positions_table.add_column("P/L", justify="right")
            
            # Sort by value descending
            sorted_positions = sorted(
                stats["positions_by_type"].items(),
                key=lambda x: stats["position_value_by_type"].get(x[0], 0),
                reverse=True
            )
            
            total_value = sum(stats["position_value_by_type"].values())
            total_pnl = sum(stats["position_pnl_by_type"].values())
            
            for asset_type, count in sorted_positions:
                icon = get_asset_type_icon(asset_type)
                color = get_asset_type_color(asset_type)
                value = stats["position_value_by_type"].get(asset_type, 0)
                pnl = stats["position_pnl_by_type"].get(asset_type, 0)
                
                # Format P/L with color
                pnl_color = "green" if pnl >= 0 else "red"
                pnl_sign = "+" if pnl >= 0 else ""
                
                positions_table.add_row(
                    f"{icon} [{color}]{asset_type.value}[/{color}]",
                    f"[{color}]{count}[/{color}]",
                    f"{value:,.2f} PLN",
                    f"[{pnl_color}]{pnl_sign}{pnl:,.2f}[/{pnl_color}]",
                )
            
            # Total row
            total_count = sum(stats["positions_by_type"].values())
            pnl_color = "green" if total_pnl >= 0 else "red"
            pnl_sign = "+" if total_pnl >= 0 else ""
            positions_table.add_row("", "", "", "", end_section=True)
            positions_table.add_row(
                "[bold]Total[/bold]",
                f"[bold]{total_count}[/bold]",
                f"[bold]{total_value:,.2f} PLN[/bold]",
                f"[bold {pnl_color}]{pnl_sign}{total_pnl:,.2f}[/bold {pnl_color}]",
            )
            
            console.print(positions_table)
            console.print()
        
        # ═══════════════════════════════════════════════════════════════
        # DIVIDENDS
        # ═══════════════════════════════════════════════════════════════
        if stats["dividend_count"] > 0:
            console.print(
                f"[bold]💰 Dividends:[/bold] {stats['dividend_count']} payments "
                f"([green]+{stats['dividend_total']:,.2f} PLN[/green] net)"
            )
            console.print()
        
        # ═══════════════════════════════════════════════════════════════
        # GENERAL SUMMARY
        # ═══════════════════════════════════════════════════════════════
        summary_table = Table(border_style="dim", show_header=False, box=None)
        summary_table.add_column("", style="dim")
        summary_table.add_column("")
        
        # Date range
        all_dates = []
        for result in all_results:
            min_date, max_date = result.date_range
            if min_date:
                all_dates.append(min_date)
            if max_date:
                all_dates.append(max_date)
        
        summary_table.add_row("📁 Files processed:", str(len(all_results)))
        
        if all_dates:
            min_all = min(all_dates).strftime("%Y-%m-%d")
            max_all = max(all_dates).strftime("%Y-%m-%d")
            summary_table.add_row("📅 Date range:", f"{min_all} → {max_all}")
        
        if saved_files:
            summary_table.add_row("📄 Output files:", str(len(saved_files)))
        
        console.print(summary_table)
        console.print()
        
        if not dry_run and saved_files:
            console.print(f"[green]✓ Output saved to: {output_dir.absolute()}[/green]")
    
    console.print()
    return saved_files


def run_interactive_wizard() -> None:
    """
    Run interactive wizard to guide user through file selection and options.
    
    This function presents a step-by-step wizard interface for selecting files,
    format, and processing options.
    """
    console.print()
    console.print(Panel.fit(
        f"[bold blue]XTB Trade History Cleaner[/bold blue] v{__version__}",
        border_style="blue",
    ))
    console.print()
    
    # Determine input directory
    default_input = Path.cwd() / "input"
    search_dir = default_input if default_input.exists() else Path.cwd()
    
    # Find available files
    available_files = find_xtb_files(search_dir)
    
    if not available_files:
        console.print("[yellow]⚠ No XTB export files found.[/yellow]")
        console.print(f"  Searched in: {search_dir}")
        console.print("  Looking for files matching: account_*.xlsx or account_*.csv")
        sys.exit(1)
    
    # Step 1: File selection with preview
    file_choices = []
    for file_path in available_files:
        preview = get_trade_count_preview(file_path)
        file_choices.append(questionary.Choice(
            title=f"{file_path.name} ({preview})",
            value=file_path,
            checked=True,  # All files selected by default
        ))
    
    # Subtle, elegant style - muted colors, no harsh highlighting
    subtle_style = PromptStyle([
        ("qmark", "fg:#5f87af"),              # Muted blue question mark
        ("question", ""),                      # Default text for questions
        ("answer", "fg:#5f87af"),              # Muted blue for answers
        ("pointer", "fg:#5f87af"),             # Muted blue pointer (›)
        ("highlighted", ""),                   # No background highlight on hover
        ("selected", "fg:#5f87af"),            # Muted blue for selected text
        ("instruction", "fg:#666666 italic"),  # Gray italic instructions
        ("text", ""),                          # Default text
        ("checkbox", "fg:#666666"),            # Gray unchecked box
        ("checkbox-selected", "fg:#5f87af"),   # Muted blue checkmark
    ])
    
    selected_files = questionary.checkbox(
        "Select files to process:",
        choices=file_choices,
        style=subtle_style,
        instruction="(↑↓ navigate, space toggle, enter confirm)",
    ).ask()
    
    if not selected_files:
        console.print("[yellow]No files selected. Exiting.[/yellow]")
        sys.exit(0)
    
    console.print()
    
    # Step 2: Format selection
    format_choice = questionary.select(
        "Output format:",
        choices=[
            questionary.Choice("Snowball Analytics", value="snowball"),
            questionary.Choice("Getquin", value="getquin"),
            questionary.Choice("Generic CSV", value="generic"),
        ],
        default="snowball",
        style=subtle_style,
        instruction="(↑↓ navigate, enter select)",
    ).ask()
    
    console.print()
    
    # Keep all trades including CFDs/indexes (no filtering)
    exclude_cfd = False
    
    # Step 3: Output directory
    output_dir_str = questionary.text(
        "Output directory:",
        default="output",
        style=subtle_style,
    ).ask()
    
    output_dir = Path(output_dir_str).expanduser().resolve()
    console.print()
    
    # Show summary
    transformer = get_transformer(format_choice)
    console.print(f"[dim]📂 Input:  {search_dir}[/dim]")
    console.print(f"[dim]📂 Output: {output_dir}[/dim]")
    console.print(f"[dim]📋 Format: {transformer.name}[/dim]")
    console.print()
    
    # Process files
    all_results, total_trades, total_filtered, total_stocks, total_cfds, total_dividends, total_open_positions = process_files(
        file_list=selected_files,
        no_cfd=exclude_cfd,
    )
    
    # Display results (this also saves files)
    display_results(
        all_results=all_results,
        total_trades=total_trades,
        total_stocks=total_stocks,
        total_cfds=total_cfds,
        total_dividends=total_dividends,
        total_open_positions=total_open_positions,
        no_cfd=exclude_cfd,
        output_dir=output_dir,
        transformer=transformer,
        dry_run=False,
        output_format="csv",
    )


def parse_date(value: str) -> datetime:
    """Parse date string in YYYY-MM-DD format."""
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise click.BadParameter(f"Invalid date format: {value}. Use YYYY-MM-DD.")


@click.command()
@click.argument(
    "files",
    nargs=-1,
    type=click.Path(exists=True, path_type=Path),
)
@click.option(
    "--input", "-i",
    "input_dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Input directory. Defaults to 'input' folder.",
)
@click.option(
    "--output", "-o",
    type=click.Path(path_type=Path),
    default=None,
    help="Output directory. Defaults to 'output' folder.",
)
@click.option(
    "--format", "-f",
    type=click.Choice(["snowball", "getquin", "generic"], case_sensitive=False),
    default=None,
    help="Output format for the cleaned data.",
)
@click.option(
    "--no-cfd",
    is_flag=True,
    default=None,
    help="Exclude CFD and index trades (W20, etc.).",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Preview changes without writing files. Use with --preview to see sample data.",
)
@click.option(
    "--preview",
    is_flag=True,
    default=False,
    help="Show sample data preview (first 5 rows) in dry-run mode.",
)
@click.option(
    "--output-format",
    type=click.Choice(["csv", "xlsx"], case_sensitive=False),
    default="csv",
    help="Output file format.",
)
@click.option(
    "--merge",
    is_flag=True,
    default=False,
    help="Merge all accounts into a single output file.",
)
@click.option(
    "--from",
    "from_date_str",
    type=str,
    default=None,
    help="Filter trades from this date (YYYY-MM-DD).",
)
@click.option(
    "--to",
    "to_date_str",
    type=str,
    default=None,
    help="Filter trades to this date (YYYY-MM-DD).",
)
@click.option(
    "--no-interactive",
    is_flag=True,
    default=False,
    help="Disable interactive mode (use batch mode instead).",
)
@click.version_option(version=__version__, prog_name="XTB Cleaner")
def main(
    files: tuple[Path, ...],
    input_dir: Optional[Path],
    output: Optional[Path],
    format: Optional[str],
    no_cfd: Optional[bool],
    dry_run: bool,
    preview: bool,
    output_format: str,
    merge: bool,
    from_date_str: Optional[str],
    to_date_str: Optional[str],
    no_interactive: bool,
):
    """
    Clean XTB trade history exports for portfolio tracking apps.
    
    Process one or more XTB export files (XLSX or CSV) and convert them
    to clean, import-ready formats for Snowball Analytics, Getquin, or
    generic CSV output. Includes trades, dividends, and open positions.
    
    When run without arguments, launches an interactive wizard to guide
    you through file selection and options.
    
    \b
    Examples:
        # Interactive wizard (no arguments)
        uv run python -m xtb_cleaner
        
        # Process specific file (skip wizard)
        uv run python -m xtb_cleaner input/account_2675791.xlsx
        
        # Batch mode with options (skip wizard)
        uv run python -m xtb_cleaner --no-interactive --no-cfd --format snowball
        
        # Preview without saving (shows first 5 rows)
        uv run python -m xtb_cleaner --dry-run --preview
        
        # Merge all accounts into one file
        uv run python -m xtb_cleaner --merge -o merged_output
        
        # Filter by date range
        uv run python -m xtb_cleaner --from 2024-01-01 --to 2024-12-31
        
        # Custom input/output directories
        uv run python -m xtb_cleaner -i ./my_exports -o ./cleaned
    """
    # Load config file
    config = load_config()
    
    # If no files specified and not explicitly non-interactive, run wizard
    if not files and not no_interactive:
        run_interactive_wizard()
        return
    
    # Batch mode - use config or defaults for missing options
    format_name = format or config.get("default_format", "snowball")
    exclude_cfd = no_cfd if no_cfd is not None else config.get("exclude_cfd", False)
    
    # Parse date filters
    from_date = parse_date(from_date_str) if from_date_str else None
    to_date = parse_date(to_date_str) if to_date_str else None
    
    # Print header
    console.print()
    console.print(Panel.fit(
        f"[bold blue]XTB Trade History Cleaner[/bold blue] v{__version__}",
        border_style="blue",
    ))
    console.print()
    
    # Determine input directory
    default_input = Path.cwd() / "input"
    search_dir = input_dir or (default_input if default_input.exists() else Path.cwd())
    
    # Find files to process
    if files:
        file_list = list(files)
    else:
        file_list = find_xtb_files(search_dir)
    
    if not file_list:
        console.print("[yellow]⚠ No XTB export files found.[/yellow]")
        console.print(f"  Searched in: {search_dir}")
        console.print("  Looking for files matching: account_*.xlsx or account_*.csv")
        console.print("  Run with --help for usage information.")
        sys.exit(1)
    
    # Set up output directory (from arg, config, or default)
    output_dir = output or Path(config.get("output_dir", "output"))
    if not output_dir.is_absolute():
        output_dir = Path.cwd() / output_dir
    
    console.print(f"[dim]📂 Input:  {search_dir}[/dim]")
    console.print(f"[dim]📂 Output: {output_dir}[/dim]")
    console.print(f"[dim]📁 Found {len(file_list)} file(s) to process[/dim]")
    console.print()
    
    # Get transformer
    transformer = get_transformer(format_name)
    console.print(f"[dim]📋 Output format: {transformer.name}[/dim]")
    if exclude_cfd:
        console.print("[dim]🚫 CFD/Index trades will be excluded[/dim]")
    if merge:
        console.print("[dim]🔗 Accounts will be merged into single output[/dim]")
    if from_date or to_date:
        date_range_str = f"{from_date.strftime('%Y-%m-%d') if from_date else '...'} → {to_date.strftime('%Y-%m-%d') if to_date else '...'}"
        console.print(f"[dim]📅 Date filter: {date_range_str}[/dim]")
    if dry_run:
        console.print("[yellow]🔍 DRY RUN - no files will be written[/yellow]")
    console.print()
    
    # Process files
    all_results, total_trades, total_filtered, total_stocks, total_cfds, total_dividends, total_open_positions = process_files(
        file_list=file_list,
        no_cfd=exclude_cfd,
        from_date=from_date,
        to_date=to_date,
    )
    
    # Display results (this also saves files if not dry_run)
    display_results(
        all_results=all_results,
        total_trades=total_trades,
        total_stocks=total_stocks,
        total_cfds=total_cfds,
        total_dividends=total_dividends,
        total_open_positions=total_open_positions,
        no_cfd=exclude_cfd,
        output_dir=output_dir,
        transformer=transformer,
        dry_run=dry_run,
        output_format=output_format,
        show_preview=preview,
        merge_accounts=merge,
    )


if __name__ == "__main__":
    main()

