"""
Output format transformers.

This module provides transformers that convert parsed XTB trade data
into various output formats for different portfolio tracking applications.
"""

from abc import ABC, abstractmethod
from decimal import Decimal
from pathlib import Path
from typing import Optional

import pandas as pd

from .models import Exchange, ProcessingResult, Trade, TradeType


class BaseTransformer(ABC):
    """
    Abstract base class for output format transformers.
    
    Subclasses must implement the transform() method to convert
    ProcessingResult data into the target format.
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name of the output format."""
        pass
    
    @property
    @abstractmethod
    def file_suffix(self) -> str:
        """Suffix to add to output filename (e.g., '_snowball')."""
        pass
    
    @abstractmethod
    def transform(self, result: ProcessingResult) -> pd.DataFrame:
        """
        Transform processing result into output format.
        
        Args:
            result: ProcessingResult containing parsed trades
            
        Returns:
            DataFrame in the target format
        """
        pass
    
    def save(
        self,
        result: ProcessingResult,
        output_dir: Path,
        format: str = "csv",
    ) -> Path:
        """
        Transform and save the result to a file.
        
        Args:
            result: ProcessingResult to transform
            output_dir: Directory to save output file
            format: Output format ('csv' or 'xlsx')
            
        Returns:
            Path to the saved file
            
        Example:
            >>> transformer = SnowballTransformer()
            >>> path = transformer.save(result, Path("output/"))
            >>> print(path)
            output/account_2675791_snowball.csv
        """
        df = self.transform(result)
        
        # Create output filename
        source_name = Path(result.source_file).stem
        output_name = f"{source_name}{self.file_suffix}"
        
        output_dir.mkdir(parents=True, exist_ok=True)
        
        if format == "xlsx":
            output_path = output_dir / f"{output_name}.xlsx"
            df.to_excel(output_path, index=False, engine="openpyxl")
        else:
            output_path = output_dir / f"{output_name}.csv"
            df.to_csv(output_path, index=False)
        
        return output_path


def _format_exchange(exchange: Exchange) -> str:
    """Map Exchange enum to display string."""
    exchange_map = {
        Exchange.WSE: "WSE",
        Exchange.NYSE: "NYSE",
        Exchange.NASDAQ: "NASDAQ",
        Exchange.XETRA: "XETRA",
        Exchange.UNKNOWN: "",
    }
    return exchange_map.get(exchange, "")


class SnowballTransformer(BaseTransformer):
    """
    Transformer for Snowball Analytics import format.
    
    Produces a CSV with the following columns:
    - Event: Transaction type (Buy/Sell)
    - Date: Transaction date (YYYY-MM-DD)
    - Symbol: Ticker symbol
    - Price: Price per unit
    - Quantity: Number of units
    - Currency: Transaction currency
    - FeeTax: Combined fees and taxes
    - Exchange: Stock exchange
    - Note: Additional notes
    
    Example:
        >>> transformer = SnowballTransformer()
        >>> df = transformer.transform(result)
        >>> df.columns.tolist()
        ['Event', 'Date', 'Symbol', 'Price', 'Quantity', 'Currency', 'FeeTax', 'Exchange', 'Note']
    """
    
    @property
    def name(self) -> str:
        return "Snowball Analytics"
    
    @property
    def file_suffix(self) -> str:
        return "_snowball"
    
    def __init__(self, strip_exchange_suffix: bool = False):
        """
        Initialize transformer.
        
        Args:
            strip_exchange_suffix: If True, remove .PL/.US/.DE from symbols
        """
        self.strip_exchange_suffix = strip_exchange_suffix
    
    def _get_symbol(self, trade: Trade) -> str:
        """Get symbol, optionally stripped of exchange suffix."""
        if self.strip_exchange_suffix:
            return trade.ticker
        return trade.symbol
    
    def transform(self, result: ProcessingResult) -> pd.DataFrame:
        """Transform trades to Snowball Analytics format."""
        rows = []
        
        for trade in result.trades:
            # Determine event type
            event = "Buy" if trade.trade_type == TradeType.BUY else "Sell"
            
            # Format date
            date = trade.close_time.strftime("%Y-%m-%d")
            
            # Calculate fees
            fees = float(trade.total_fees)
            
            # Build note from comment
            note = trade.comment if trade.comment else ""
            
            rows.append({
                "Event": event,
                "Date": date,
                "Symbol": self._get_symbol(trade),
                "Price": float(trade.close_price),
                "Quantity": float(trade.volume),
                "Currency": result.account.currency,
                "FeeTax": fees,
                "Exchange": _format_exchange(trade.exchange),
                "Note": note,
            })
        
        return pd.DataFrame(rows)


class GetquinTransformer(BaseTransformer):
    """
    Transformer for Getquin import format.
    
    Note: Getquin has limited CSV import support, but this format
    is designed to be compatible with their expected structure.
    
    Produces a CSV with columns:
    - Type: Buy/Sell
    - Date: YYYY-MM-DD
    - Ticker: Symbol without exchange suffix
    - Shares: Quantity
    - Price: Price per share
    - Amount: Total transaction amount
    - Currency: Transaction currency
    - Fees: Transaction fees
    - Notes: Additional notes
    
    Example:
        >>> transformer = GetquinTransformer()
        >>> df = transformer.transform(result)
    """
    
    @property
    def name(self) -> str:
        return "Getquin"
    
    @property
    def file_suffix(self) -> str:
        return "_getquin"
    
    def transform(self, result: ProcessingResult) -> pd.DataFrame:
        """Transform trades to Getquin format."""
        rows = []
        
        for trade in result.trades:
            # Calculate total amount
            if trade.trade_type == TradeType.BUY:
                amount = trade.purchase_value or (trade.volume * trade.close_price)
            else:
                amount = trade.sale_value or (trade.volume * trade.close_price)
            
            rows.append({
                "Type": "Buy" if trade.trade_type == TradeType.BUY else "Sell",
                "Date": trade.close_time.strftime("%Y-%m-%d"),
                "Ticker": trade.ticker,
                "Shares": float(trade.volume),
                "Price": float(trade.close_price),
                "Amount": float(amount) if amount else 0,
                "Currency": result.account.currency,
                "Fees": float(trade.total_fees),
                "Notes": trade.comment or "",
            })
        
        return pd.DataFrame(rows)


class GenericTransformer(BaseTransformer):
    """
    Generic clean CSV transformer.
    
    Produces a comprehensive CSV with all trade information cleaned up,
    suitable for manual import or further processing.
    
    Columns:
    - Position ID: Unique trade identifier
    - Symbol: Trading symbol with exchange suffix
    - Ticker: Clean ticker without suffix
    - Type: BUY/SELL
    - Quantity: Volume traded
    - Open Date: Position open date
    - Open Price: Position open price
    - Close Date: Position close date  
    - Close Price: Position close price
    - Purchase Value: Total purchase amount
    - Sale Value: Total sale amount
    - Commission: Trading commission
    - Swap: Swap fees
    - Total Fees: All fees combined
    - Gross P/L: Gross profit/loss
    - Exchange: Stock exchange
    - Currency: Account currency
    - Account: Account ID
    - Account Type: REGULAR/IKE/IKZE
    - Notes: Comments
    
    Example:
        >>> transformer = GenericTransformer()
        >>> df = transformer.transform(result)
    """
    
    @property
    def name(self) -> str:
        return "Generic Clean CSV"
    
    @property
    def file_suffix(self) -> str:
        return "_clean"
    
    def transform(self, result: ProcessingResult) -> pd.DataFrame:
        """Transform trades to generic clean format."""
        rows = []
        
        for trade in result.trades:
            rows.append({
                "Position ID": trade.position_id,
                "Symbol": trade.symbol,
                "Ticker": trade.ticker,
                "Type": trade.trade_type.value,
                "Quantity": float(trade.volume),
                "Open Date": trade.open_time.strftime("%Y-%m-%d %H:%M:%S") if trade.open_time else "",
                "Open Price": float(trade.open_price),
                "Close Date": trade.close_time.strftime("%Y-%m-%d %H:%M:%S"),
                "Close Price": float(trade.close_price),
                "Purchase Value": float(trade.purchase_value) if trade.purchase_value else "",
                "Sale Value": float(trade.sale_value) if trade.sale_value else "",
                "Commission": float(trade.commission),
                "Swap": float(trade.swap),
                "Total Fees": float(trade.total_fees),
                "Gross P/L": float(trade.gross_profit_loss),
                "Exchange": _format_exchange(trade.exchange),
                "Currency": result.account.currency,
                "Account": result.account.account_id,
                "Account Type": result.account.account_type.value,
                "Notes": trade.comment or "",
            })
        
        return pd.DataFrame(rows)


def get_transformer(format_name: str) -> BaseTransformer:
    """
    Get a transformer instance by format name.
    
    Args:
        format_name: Name of the format ('snowball', 'getquin', 'generic')
        
    Returns:
        Appropriate transformer instance
        
    Raises:
        ValueError: If format name is not recognized
        
    Example:
        >>> transformer = get_transformer("snowball")
        >>> isinstance(transformer, SnowballTransformer)
        True
    """
    transformers = {
        "snowball": SnowballTransformer,
        "getquin": GetquinTransformer,
        "generic": GenericTransformer,
    }
    
    format_lower = format_name.lower()
    if format_lower not in transformers:
        valid = ", ".join(transformers.keys())
        raise ValueError(f"Unknown format '{format_name}'. Valid formats: {valid}")
    
    return transformers[format_lower]()

