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

from .models import Dividend, Exchange, OpenPosition, ProcessingResult, Trade, TradeType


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
        
        # Create clean output filename: account_<id>_<account_type>_<format>
        account_id = result.account.account_id
        account_type = result.account.account_type.value.lower()
        output_name = f"account_{account_id}_{account_type}{self.file_suffix}"
        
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
    - Event: Transaction type (Buy/Sell/Dividend)
    - Date: Transaction date (YYYY-MM-DD)
    - Symbol: Ticker symbol
    - Price: Price per unit (or dividend amount per share)
    - Quantity: Number of units (1 for dividends)
    - Currency: Transaction currency
    - FeeTax: Combined fees and taxes (withholding tax for dividends)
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
    
    def __init__(
        self,
        strip_exchange_suffix: bool = False,
        include_dividends: bool = True,
        include_open_positions: bool = True,
    ):
        """
        Initialize transformer.
        
        Args:
            strip_exchange_suffix: If True, remove .PL/.US/.DE from symbols
            include_dividends: If True, include dividend events in output
            include_open_positions: If True, include open positions as Buy events
        """
        self.strip_exchange_suffix = strip_exchange_suffix
        self.include_dividends = include_dividends
        self.include_open_positions = include_open_positions
    
    def _get_symbol(self, trade: Trade) -> str:
        """Get symbol, optionally stripped of exchange suffix."""
        if self.strip_exchange_suffix:
            return trade.ticker
        return trade.symbol
    
    def _get_dividend_symbol(self, dividend: Dividend) -> str:
        """Get dividend symbol, optionally stripped of exchange suffix."""
        if self.strip_exchange_suffix:
            return dividend.ticker
        return dividend.symbol
    
    def _get_position_symbol(self, position: OpenPosition) -> str:
        """Get position symbol, optionally stripped of exchange suffix."""
        if self.strip_exchange_suffix:
            return position.ticker
        return position.symbol
    
    def transform(self, result: ProcessingResult) -> pd.DataFrame:
        """Transform trades, dividends, and open positions to Snowball Analytics format."""
        rows = []
        
        # Add trade events (closed positions)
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
        
        # Add open positions as Buy events (current holdings)
        if self.include_open_positions:
            for position in result.open_positions:
                # Open positions are Buy transactions that haven't been closed
                rows.append({
                    "Event": "Buy",
                    "Date": position.open_time.strftime("%Y-%m-%d"),
                    "Symbol": self._get_position_symbol(position),
                    "Price": float(position.open_price),
                    "Quantity": float(position.volume),
                    "Currency": result.account.currency,
                    "FeeTax": float(position.commission),
                    "Exchange": "",
                    "Note": "Open position",
                })
        
        # Add dividend events
        if self.include_dividends:
            for dividend in result.dividends:
                rows.append({
                    "Event": "Dividend",
                    "Date": dividend.date.strftime("%Y-%m-%d"),
                    "Symbol": self._get_dividend_symbol(dividend),
                    "Price": float(dividend.net_amount),  # Net amount as "price"
                    "Quantity": 1,  # Dividends are lump sum
                    "Currency": dividend.currency,
                    "FeeTax": float(dividend.withholding_tax),
                    "Exchange": "",
                    "Note": f"Gross: {dividend.gross_amount}" if dividend.withholding_tax > 0 else "",
                })
        
        # Sort by date
        df = pd.DataFrame(rows)
        if not df.empty:
            df = df.sort_values("Date").reset_index(drop=True)
        
        return df


class GetquinTransformer(BaseTransformer):
    """
    Transformer for Getquin import format.
    
    Note: Getquin has limited CSV import support, but this format
    is designed to be compatible with their expected structure.
    
    Produces a CSV with columns:
    - Type: Buy/Sell/Dividend
    - Date: YYYY-MM-DD
    - Ticker: Symbol without exchange suffix
    - Shares: Quantity (1 for dividends)
    - Price: Price per share (net amount for dividends)
    - Amount: Total transaction amount
    - Currency: Transaction currency
    - Fees: Transaction fees (withholding tax for dividends)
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
    
    def __init__(self, include_dividends: bool = True, include_open_positions: bool = True):
        """
        Initialize transformer.
        
        Args:
            include_dividends: If True, include dividend events in output
            include_open_positions: If True, include open positions as Buy events
        """
        self.include_dividends = include_dividends
        self.include_open_positions = include_open_positions
    
    def transform(self, result: ProcessingResult) -> pd.DataFrame:
        """Transform trades, dividends, and open positions to Getquin format."""
        rows = []
        
        # Add trade events (closed positions)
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
        
        # Add open positions as Buy events (current holdings like ETFs)
        if self.include_open_positions:
            for position in result.open_positions:
                rows.append({
                    "Type": "Buy",
                    "Date": position.open_time.strftime("%Y-%m-%d"),
                    "Ticker": position.ticker,
                    "Shares": float(position.volume),
                    "Price": float(position.open_price),
                    "Amount": float(position.purchase_value),
                    "Currency": result.account.currency,
                    "Fees": float(position.commission),
                    "Notes": "Open position",
                })
        
        # Add dividend events
        if self.include_dividends:
            for dividend in result.dividends:
                rows.append({
                    "Type": "Dividend",
                    "Date": dividend.date.strftime("%Y-%m-%d"),
                    "Ticker": dividend.ticker,
                    "Shares": 1,
                    "Price": float(dividend.net_amount),
                    "Amount": float(dividend.net_amount),
                    "Currency": dividend.currency,
                    "Fees": float(dividend.withholding_tax),
                    "Notes": f"Gross: {dividend.gross_amount}" if dividend.withholding_tax > 0 else "",
                })
        
        # Sort by date
        df = pd.DataFrame(rows)
        if not df.empty:
            df = df.sort_values("Date").reset_index(drop=True)
        
        return df


class GenericTransformer(BaseTransformer):
    """
    Generic clean CSV transformer.
    
    Produces a comprehensive CSV with all trade information cleaned up,
    suitable for manual import or further processing. Includes trades,
    dividends, and open positions in separate sections.
    
    Columns for Trades:
    - Record Type: "Trade"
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
    
    def __init__(self, include_dividends: bool = True, include_open_positions: bool = True):
        """
        Initialize transformer.
        
        Args:
            include_dividends: If True, include dividend records
            include_open_positions: If True, include open position records
        """
        self.include_dividends = include_dividends
        self.include_open_positions = include_open_positions
    
    def transform(self, result: ProcessingResult) -> pd.DataFrame:
        """Transform trades, dividends, and positions to generic clean format."""
        rows = []
        
        # Add trade records
        for trade in result.trades:
            rows.append({
                "Record Type": "Trade",
                "Position ID": trade.position_id,
                "Symbol": trade.symbol,
                "Ticker": trade.ticker,
                "Type": trade.trade_type.value,
                "Quantity": float(trade.volume),
                "Open Date": trade.open_time.strftime("%Y-%m-%d %H:%M:%S") if trade.open_time else "",
                "Open Price": float(trade.open_price),
                "Close Date": trade.close_time.strftime("%Y-%m-%d %H:%M:%S"),
                "Close Price": float(trade.close_price),
                "Market Price": "",
                "Purchase Value": float(trade.purchase_value) if trade.purchase_value else "",
                "Sale Value": float(trade.sale_value) if trade.sale_value else "",
                "Commission": float(trade.commission),
                "Swap": float(trade.swap),
                "Total Fees": float(trade.total_fees),
                "Gross P/L": float(trade.gross_profit_loss),
                "Withholding Tax": "",
                "Exchange": _format_exchange(trade.exchange),
                "Currency": result.account.currency,
                "Account": result.account.account_id,
                "Account Type": result.account.account_type.value,
                "Notes": trade.comment or "",
            })
        
        # Add dividend records
        if self.include_dividends:
            for dividend in result.dividends:
                rows.append({
                    "Record Type": "Dividend",
                    "Position ID": dividend.id,
                    "Symbol": dividend.symbol,
                    "Ticker": dividend.ticker,
                    "Type": "DIVIDEND",
                    "Quantity": "",
                    "Open Date": "",
                    "Open Price": "",
                    "Close Date": dividend.date.strftime("%Y-%m-%d %H:%M:%S"),
                    "Close Price": "",
                    "Market Price": "",
                    "Purchase Value": "",
                    "Sale Value": float(dividend.gross_amount),
                    "Commission": "",
                    "Swap": "",
                    "Total Fees": "",
                    "Gross P/L": float(dividend.net_amount),
                    "Withholding Tax": float(dividend.withholding_tax),
                    "Exchange": "",
                    "Currency": dividend.currency,
                    "Account": result.account.account_id,
                    "Account Type": result.account.account_type.value,
                    "Notes": dividend.comment or "",
                })
        
        # Add open position records
        if self.include_open_positions:
            for position in result.open_positions:
                rows.append({
                    "Record Type": "Open Position",
                    "Position ID": position.position_id,
                    "Symbol": position.symbol,
                    "Ticker": position.ticker,
                    "Type": position.trade_type.value,
                    "Quantity": float(position.volume),
                    "Open Date": position.open_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "Open Price": float(position.open_price),
                    "Close Date": "",
                    "Close Price": "",
                    "Market Price": float(position.market_price),
                    "Purchase Value": float(position.purchase_value),
                    "Sale Value": "",
                    "Commission": float(position.commission),
                    "Swap": float(position.swap),
                    "Total Fees": float(position.commission + position.swap + position.rollover),
                    "Gross P/L": float(position.gross_profit_loss),
                    "Withholding Tax": "",
                    "Exchange": "",
                    "Currency": result.account.currency,
                    "Account": result.account.account_id,
                    "Account Type": result.account.account_type.value,
                    "Notes": position.comment or "",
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

