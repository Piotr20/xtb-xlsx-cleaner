"""
CLI interface for XTB Trade History Cleaner.

Provides a rich, user-friendly command-line interface with progress indicators,
colored output, and comprehensive summaries.
"""

import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.tree import Tree

from . import __version__
from .models import AccountType, AssetType
from .parser import parse_xtb_file
from .transformers import get_transformer


console = Console()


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
    default="snowball",
    help="Output format for the cleaned data.",
)
@click.option(
    "--no-cfd",
    is_flag=True,
    default=False,
    help="Exclude CFD and index trades (W20, etc.).",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Preview changes without writing files.",
)
@click.option(
    "--output-format",
    type=click.Choice(["csv", "xlsx"], case_sensitive=False),
    default="csv",
    help="Output file format.",
)
@click.version_option(version=__version__, prog_name="XTB Cleaner")
def main(
    files: tuple[Path, ...],
    input_dir: Optional[Path],
    output: Optional[Path],
    format: str,
    no_cfd: bool,
    dry_run: bool,
    output_format: str,
):
    """
    Clean XTB trade history exports for portfolio tracking apps.
    
    Process one or more XTB export files (XLSX or CSV) and convert them
    to clean, import-ready formats for Snowball Analytics, Getquin, or
    generic CSV output.
    
    \b
    Examples:
        # Process all files from input/ folder
        uv run python -m xtb_cleaner
        
        # Process specific file
        uv run python -m xtb_cleaner input/account_2675791.xlsx
        
        # Exclude CFD trades and output for Snowball
        uv run python -m xtb_cleaner --no-cfd --format snowball
        
        # Preview without saving
        uv run python -m xtb_cleaner --dry-run
        
        # Custom input/output directories
        uv run python -m xtb_cleaner -i ./my_exports -o ./cleaned
    """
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
    
    # Set up output directory
    output_dir = output or Path.cwd() / "output"
    
    console.print(f"[dim]📂 Input:  {search_dir}[/dim]")
    console.print(f"[dim]📂 Output: {output_dir}[/dim]")
    console.print(f"[dim]📁 Found {len(file_list)} file(s) to process[/dim]")
    console.print()
    
    # Get transformer
    transformer = get_transformer(format)
    console.print(f"[dim]📋 Output format: {transformer.name}[/dim]")
    if no_cfd:
        console.print("[dim]🚫 CFD/Index trades will be excluded[/dim]")
    if dry_run:
        console.print("[yellow]🔍 DRY RUN - no files will be written[/yellow]")
    console.print()
    
    # Process each file
    total_trades = 0
    total_filtered = 0
    total_stocks = 0
    total_cfds = 0
    all_results = []
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        for file_path in file_list:
            task = progress.add_task(f"Processing {file_path.name}...", total=None)
            
            try:
                result = parse_xtb_file(file_path, exclude_cfd=no_cfd)
                all_results.append(result)
                
                # Count asset types before filtering
                stocks = sum(1 for t in result.trades if not t.is_cfd)
                cfds = result.trades_filtered if no_cfd else sum(1 for t in result.trades if t.is_cfd)
                
                total_trades += len(result.trades) + result.trades_filtered
                total_filtered += result.trades_filtered
                total_stocks += stocks
                total_cfds += cfds
                
                progress.remove_task(task)
                
            except Exception as e:
                progress.remove_task(task)
                console.print(f"[red]✗ Error processing {file_path.name}: {e}[/red]")
                continue
    
    # Display results for each file
    for result in all_results:
        file_name = Path(result.source_file).name
        
        # Create a tree for this file
        tree = Tree(f"[bold]{file_name}[/bold]")
        tree.add(f"Account: [cyan]{result.account.account_id}[/cyan] ({format_account_type(result.account.account_type)})")
        tree.add(f"Currency: [yellow]{result.account.currency}[/yellow]")
        tree.add(f"Trades found: [green]{len(result.trades)}[/green]")
        
        if result.trades_filtered > 0:
            tree.add(f"Filtered: [dim]{result.trades_filtered} CFD trades removed[/dim]")
        
        if result.errors:
            for error in result.errors:
                tree.add(f"[red]✗ {error}[/red]")
        
        if result.warnings:
            for warning in result.warnings:
                tree.add(f"[yellow]⚠ {warning}[/yellow]")
        
        # Save output
        if not dry_run and result.trades:
            output_path = transformer.save(result, output_dir, format=output_format)
            tree.add(f"[green]✓ Saved: {output_path}[/green]")
        elif dry_run and result.trades:
            tree.add(f"[dim]→ Would save to: {output_dir}[/dim]")
        
        console.print(tree)
        console.print()
    
    # Print summary
    if all_results:
        console.print(Panel.fit(
            f"[bold]Summary[/bold]\n\n"
            f"  Total trades processed: [cyan]{total_trades}[/cyan]\n"
            f"  Stocks: [green]{total_stocks}[/green] | "
            f"CFDs: [dim]{total_cfds}[/dim]"
            + (f" (excluded)" if no_cfd else ""),
            border_style="dim",
        ))
        
        # Date range
        all_dates = []
        for result in all_results:
            min_date, max_date = result.date_range
            if min_date:
                all_dates.append(min_date)
            if max_date:
                all_dates.append(max_date)
        
        if all_dates:
            min_all = min(all_dates).strftime("%Y-%m-%d")
            max_all = max(all_dates).strftime("%Y-%m-%d")
            console.print(f"  [dim]Date range: {min_all} → {max_all}[/dim]")
        
        console.print()
        
        if not dry_run:
            console.print(f"[green]✓ Output saved to: {output_dir.absolute()}[/green]")
    
    console.print()


if __name__ == "__main__":
    main()

