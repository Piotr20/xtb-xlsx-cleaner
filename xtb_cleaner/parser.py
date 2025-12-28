"""
XTB file parser module.

Handles parsing of XTB trade history exports in both XLSX and CSV formats.
Extracts account information and trade data from the messy XTB export format.
"""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

import pandas as pd

from .models import Account, AccountType, ProcessingResult, Trade, TradeType


# Row indices in the XTB export format (0-based after loading)
ACCOUNT_INFO_ROW = 5  # Row with account number and currency
HEADER_ROW = 12       # Row with column headers
DATA_START_ROW = 13   # First row of actual trade data


def parse_decimal(value: str | float | int | None) -> Optional[Decimal]:
    """
    Safely parse a value to Decimal.
    
    Args:
        value: The value to parse (string, float, int, or None)
        
    Returns:
        Decimal value or None if parsing fails or value is empty
        
    Example:
        >>> parse_decimal("123.45")
        Decimal('123.45')
        >>> parse_decimal("")
        None
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if pd.isna(value):
            return None
        return Decimal(str(value))
    value = str(value).strip()
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def parse_datetime(value, fmt: str = "%d/%m/%Y %H:%M:%S") -> Optional[datetime]:
    """
    Parse a datetime from XTB format (handles both strings and datetime objects).
    
    Args:
        value: Datetime string in XTB format (DD/MM/YYYY HH:MM:SS) or datetime object
        fmt: Expected datetime format for string parsing
        
    Returns:
        Parsed datetime object or None if parsing fails
        
    Example:
        >>> parse_datetime("05/02/2025 16:45:42")
        datetime(2025, 2, 5, 16, 45, 42)
        >>> parse_datetime(datetime(2025, 2, 5, 16, 45, 42))
        datetime(2025, 2, 5, 16, 45, 42)
    """
    if value is None or pd.isna(value):
        return None
    
    # Handle pandas Timestamp or datetime objects directly
    if isinstance(value, (datetime, pd.Timestamp)):
        return value if isinstance(value, datetime) else value.to_pydatetime()
    
    value = str(value).strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, fmt)
    except ValueError:
        # Try alternative format (YYYY-MM-DD HH:MM:SS)
        try:
            return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None


def detect_account_type(filename: str) -> AccountType:
    """
    Detect account type from filename.
    
    Args:
        filename: Name of the XTB export file
        
    Returns:
        AccountType based on filename patterns
        
    Example:
        >>> detect_account_type("account_ike_52537140_en_xlsx_2005-12-31_2025-12-22.xlsx")
        AccountType.IKE
    """
    filename_lower = filename.lower()
    if "_ike_" in filename_lower or "ike" in filename_lower.split("_"):
        return AccountType.IKE
    if "_ikze_" in filename_lower or "ikze" in filename_lower.split("_"):
        return AccountType.IKZE
    return AccountType.REGULAR


def extract_account_id(filename: str) -> Optional[str]:
    """
    Extract account ID from filename.
    
    Args:
        filename: Name of the XTB export file
        
    Returns:
        Account ID string or None if not found
        
    Example:
        >>> extract_account_id("account_2675791_en_xlsx_2005-12-31_2025-12-22.xlsx")
        '2675791'
    """
    # Pattern: account_[type_]<id>_<rest>
    # Handle both "account_2675791_..." and "account_ike_52537140_..."
    match = re.search(r'account_(?:ik[ez]_)?(\d+)', filename.lower())
    if match:
        return match.group(1)
    return None


def parse_trade_type(value: str | None) -> Optional[TradeType]:
    """
    Parse trade type from string.
    
    Args:
        value: Trade type string (BUY/SELL)
        
    Returns:
        TradeType enum value or None
    """
    if value is None or pd.isna(value):
        return None
    value = str(value).strip().upper()
    if value == "BUY":
        return TradeType.BUY
    if value == "SELL":
        return TradeType.SELL
    return None


def load_file(file_path: Path) -> pd.DataFrame:
    """
    Load XTB export file (XLSX or CSV) into a DataFrame.
    
    For XLSX files with multiple sheets, this loads the "CLOSED POSITION HISTORY" sheet.
    
    Args:
        file_path: Path to the file to load
        
    Returns:
        Raw DataFrame with all data
        
    Raises:
        ValueError: If file format is not supported
        
    Example:
        >>> df = load_file(Path("account_2675791.xlsx"))
    """
    suffix = file_path.suffix.lower()
    
    if suffix == ".xlsx":
        # Load XLSX - check for multiple sheets
        xlsx = pd.ExcelFile(file_path, engine="openpyxl")
        
        # Look for the closed positions sheet
        target_sheet = None
        for sheet_name in xlsx.sheet_names:
            if "closed" in sheet_name.lower() and "position" in sheet_name.lower():
                target_sheet = sheet_name
                break
        
        # Fall back to first sheet if no closed positions sheet found
        if target_sheet is None:
            target_sheet = xlsx.sheet_names[0]
        
        return pd.read_excel(xlsx, sheet_name=target_sheet, header=None)
    elif suffix == ".csv":
        # Load CSV without headers
        return pd.read_csv(file_path, header=None, encoding="utf-8")
    else:
        raise ValueError(f"Unsupported file format: {suffix}. Use .xlsx or .csv")


def extract_account_info(df: pd.DataFrame, filename: str) -> Account:
    """
    Extract account information from the header rows of XTB export.
    
    Args:
        df: Raw DataFrame loaded from XTB file
        filename: Original filename for account type detection
        
    Returns:
        Account object with parsed information
        
    Example:
        >>> account = extract_account_info(df, "account_ike_52537140.xlsx")
        >>> account.account_type
        AccountType.IKE
    """
    account_type = detect_account_type(filename)
    account_id = extract_account_id(filename)
    
    # Try to extract from the data
    # Row 6 (index 5) typically has: Name and surname, Account, Currency
    # Row 7 (index 6) has the actual values
    currency = "PLN"  # Default
    owner_name = None
    
    try:
        if len(df) > 6:
            # Account ID is in column index 8 (after "Account" label)
            row_values = df.iloc[6].tolist()
            # Find account number (should be a number)
            for val in row_values:
                if isinstance(val, (int, float)) and not pd.isna(val) and val > 10000:
                    if account_id is None:
                        account_id = str(int(val))
                    break
            
            # Currency is usually at index 11
            if len(row_values) > 11 and not pd.isna(row_values[11]):
                currency = str(row_values[11]).strip()
            
            # Owner name is at index 5
            if len(row_values) > 5 and not pd.isna(row_values[5]):
                owner_name = str(row_values[5]).strip()
    except Exception:
        pass  # Use defaults if extraction fails
    
    return Account(
        account_id=account_id or "unknown",
        account_type=account_type,
        currency=currency,
        owner_name=owner_name,
    )


def parse_trades(df: pd.DataFrame) -> list[Trade]:
    """
    Parse trade data from XTB export DataFrame.
    
    Args:
        df: Raw DataFrame from XTB export file
        
    Returns:
        List of Trade objects parsed from the data
        
    Example:
        >>> trades = parse_trades(df)
        >>> len(trades)
        28
    """
    trades = []
    
    # Find the header row (contains "Position", "Symbol", "Type", etc.)
    header_row_idx = None
    for idx in range(min(20, len(df))):  # Search in first 20 rows
        row = df.iloc[idx].tolist()
        row_str = [str(v).strip().lower() for v in row if not pd.isna(v)]
        if "position" in row_str and "symbol" in row_str and "type" in row_str:
            header_row_idx = idx
            break
    
    if header_row_idx is None:
        return trades  # No valid data found
    
    # Get headers and clean them
    headers = df.iloc[header_row_idx].tolist()
    headers = [str(h).strip() if not pd.isna(h) else "" for h in headers]
    
    # Create column name mapping (handle the leading empty column)
    col_map = {}
    for i, h in enumerate(headers):
        h_lower = h.lower()
        if "position" in h_lower:
            col_map["position"] = i
        elif "symbol" in h_lower:
            col_map["symbol"] = i
        elif h_lower == "type":
            col_map["type"] = i
        elif "volume" in h_lower:
            col_map["volume"] = i
        elif "open time" in h_lower:
            col_map["open_time"] = i
        elif "open price" in h_lower:
            col_map["open_price"] = i
        elif "close time" in h_lower:
            col_map["close_time"] = i
        elif "close price" in h_lower:
            col_map["close_price"] = i
        elif "purchase value" in h_lower:
            col_map["purchase_value"] = i
        elif "sale value" in h_lower:
            col_map["sale_value"] = i
        elif h_lower == "sl":
            col_map["stop_loss"] = i
        elif h_lower == "tp":
            col_map["take_profit"] = i
        elif "margin" in h_lower:
            col_map["margin"] = i
        elif "commission" in h_lower:
            col_map["commission"] = i
        elif "swap" in h_lower:
            col_map["swap"] = i
        elif "rollover" in h_lower:
            col_map["rollover"] = i
        elif "gross p/l" in h_lower or "gross profit" in h_lower:
            col_map["gross_pl"] = i
        elif "comment" in h_lower:
            col_map["comment"] = i
    
    # Parse each data row
    for idx in range(header_row_idx + 1, len(df)):
        row = df.iloc[idx].tolist()
        
        # Skip empty rows or summary rows (like "Total")
        position_val = row[col_map.get("position", 1)] if col_map.get("position") else None
        if pd.isna(position_val) or str(position_val).strip().lower() in ("", "total"):
            continue
        
        # Extract values using column map
        def get_val(key: str) -> str | float | None:
            idx = col_map.get(key)
            if idx is None or idx >= len(row):
                return None
            val = row[idx]
            return None if pd.isna(val) else val
        
        # Parse trade type
        trade_type = parse_trade_type(get_val("type"))
        if trade_type is None:
            continue  # Skip rows without valid trade type
        
        # Parse symbol
        symbol = get_val("symbol")
        if symbol is None:
            continue
        symbol = str(symbol).strip()
        
        # Parse volume
        volume = parse_decimal(get_val("volume"))
        if volume is None or volume <= 0:
            continue
        
        # Parse times
        open_time = parse_datetime(get_val("open_time"))
        close_time = parse_datetime(get_val("close_time"))
        if close_time is None:
            continue  # Skip open positions
        
        # Parse prices
        open_price = parse_decimal(get_val("open_price")) or Decimal("0")
        close_price = parse_decimal(get_val("close_price")) or Decimal("0")
        
        # Create trade object
        trade = Trade(
            position_id=str(position_val).strip(),
            symbol=symbol,
            trade_type=trade_type,
            volume=volume,
            open_time=open_time or close_time,  # Fallback to close time
            open_price=open_price,
            close_time=close_time,
            close_price=close_price,
            purchase_value=parse_decimal(get_val("purchase_value")),
            sale_value=parse_decimal(get_val("sale_value")),
            commission=parse_decimal(get_val("commission")) or Decimal("0"),
            swap=parse_decimal(get_val("swap")) or Decimal("0"),
            rollover=parse_decimal(get_val("rollover")) or Decimal("0"),
            gross_profit_loss=parse_decimal(get_val("gross_pl")) or Decimal("0"),
            comment=str(get_val("comment")).strip() if get_val("comment") else None,
            stop_loss=parse_decimal(get_val("stop_loss")),
            take_profit=parse_decimal(get_val("take_profit")),
            margin=parse_decimal(get_val("margin")),
        )
        trades.append(trade)
    
    return trades


def parse_xtb_file(file_path: Path, exclude_cfd: bool = False) -> ProcessingResult:
    """
    Parse an XTB export file and return structured data.
    
    This is the main entry point for parsing XTB trade history files.
    It handles both XLSX and CSV formats and extracts account information
    and trade data.
    
    Args:
        file_path: Path to the XTB export file
        exclude_cfd: If True, filter out CFD/index trades
        
    Returns:
        ProcessingResult containing account info, trades, and any errors/warnings
        
    Example:
        >>> result = parse_xtb_file(Path("account_2675791.xlsx"), exclude_cfd=True)
        >>> print(f"Found {len(result.trades)} stock trades")
        Found 15 stock trades
        
    Raises:
        FileNotFoundError: If the file doesn't exist
        ValueError: If the file format is not supported
    """
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    
    errors: list[str] = []
    warnings: list[str] = []
    
    # Load the file
    try:
        df = load_file(file_path)
    except Exception as e:
        return ProcessingResult(
            source_file=str(file_path),
            account=Account(
                account_id="unknown",
                account_type=AccountType.REGULAR,
                currency="PLN",
            ),
            errors=[f"Failed to load file: {e}"],
        )
    
    # Extract account info
    account = extract_account_info(df, file_path.name)
    
    # Parse trades
    all_trades = parse_trades(df)
    
    if not all_trades:
        warnings.append("No trades found in file")
    
    # Filter CFD trades if requested
    trades_filtered = 0
    if exclude_cfd:
        filtered_trades = [t for t in all_trades if not t.is_cfd]
        trades_filtered = len(all_trades) - len(filtered_trades)
        all_trades = filtered_trades
    
    return ProcessingResult(
        source_file=str(file_path),
        account=account,
        trades=all_trades,
        trades_filtered=trades_filtered,
        errors=errors,
        warnings=warnings,
    )

