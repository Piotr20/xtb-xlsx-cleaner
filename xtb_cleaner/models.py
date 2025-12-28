"""
Data models for XTB trade history.

This module defines the core data structures used throughout the application
for representing trades, accounts, and processing results.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional


class TradeType(Enum):
    """
    Type of trade transaction.
    
    Attributes:
        BUY: Purchase transaction
        SELL: Sale transaction
    """
    BUY = "BUY"
    SELL = "SELL"


class AccountType(Enum):
    """
    Type of XTB account.
    
    Attributes:
        REGULAR: Standard trading account
        IKE: Individual Retirement Account (Polish IKE)
        IKZE: Individual Retirement Security Account (Polish IKZE)
    """
    REGULAR = "REGULAR"
    IKE = "IKE"
    IKZE = "IKZE"


class AssetType(Enum):
    """
    Type of traded asset.
    
    Attributes:
        STOCK: Regular stock/equity
        ETF: Exchange-traded fund
        CFD: Contract for difference (derivative)
        INDEX: Index CFD (e.g., W20, DAX)
    """
    STOCK = "STOCK"
    ETF = "ETF"
    CFD = "CFD"
    INDEX = "INDEX"


class Exchange(Enum):
    """
    Stock exchange identifiers.
    
    Attributes:
        WSE: Warsaw Stock Exchange (Poland)
        NYSE: New York Stock Exchange (USA)
        NASDAQ: NASDAQ (USA)
        XETRA: Deutsche Börse XETRA (Germany)
        UNKNOWN: Unknown or unidentified exchange
    """
    WSE = "WSE"
    NYSE = "NYSE"
    NASDAQ = "NASDAQ"
    XETRA = "XETRA"
    UNKNOWN = "UNKNOWN"


# Known CFD/Index symbols that should be filtered when --no-cfd is used
CFD_SYMBOLS = frozenset({
    "W20",      # WIG20 Index
    "DE30",     # DAX Index
    "US500",    # S&P 500 Index
    "US100",    # NASDAQ 100 Index
    "UK100",    # FTSE 100 Index
    "OIL",      # Oil CFD
    "GOLD",     # Gold CFD
    "SILVER",   # Silver CFD
    "EURUSD",   # Forex pair
    "GBPUSD",   # Forex pair
})


@dataclass
class Trade:
    """
    Represents a single closed trade from XTB.
    
    Attributes:
        position_id: Unique identifier for the position
        symbol: Trading symbol (e.g., PKO.PL, AAPL.US)
        trade_type: BUY or SELL
        volume: Number of shares/units traded
        open_time: When the position was opened
        open_price: Price at which position was opened
        close_time: When the position was closed
        close_price: Price at which position was closed
        purchase_value: Total purchase value
        sale_value: Total sale value
        commission: Trading commission/fees
        swap: Overnight swap fees
        rollover: Rollover fees
        gross_profit_loss: Gross P/L before fees
        comment: Additional notes (S/L, T/P, etc.)
        stop_loss: Stop loss price if set
        take_profit: Take profit price if set
        margin: Margin used for CFD trades
        
    Example:
        >>> trade = Trade(
        ...     position_id="1644365202",
        ...     symbol="PKO.PL",
        ...     trade_type=TradeType.BUY,
        ...     volume=Decimal("10"),
        ...     open_time=datetime(2025, 2, 5, 16, 45, 42),
        ...     open_price=Decimal("74.00"),
        ...     close_time=datetime(2025, 7, 21, 15, 56, 2),
        ...     close_price=Decimal("80.66"),
        ...     purchase_value=Decimal("74.00"),
        ...     sale_value=Decimal("80.66"),
        ...     commission=Decimal("0"),
        ...     swap=Decimal("0"),
        ...     rollover=Decimal("0"),
        ...     gross_profit_loss=Decimal("6.66"),
        ... )
    """
    position_id: str
    symbol: str
    trade_type: TradeType
    volume: Decimal
    open_time: datetime
    open_price: Decimal
    close_time: datetime
    close_price: Decimal
    purchase_value: Optional[Decimal] = None
    sale_value: Optional[Decimal] = None
    commission: Decimal = Decimal("0")
    swap: Decimal = Decimal("0")
    rollover: Decimal = Decimal("0")
    gross_profit_loss: Decimal = Decimal("0")
    comment: Optional[str] = None
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None
    margin: Optional[Decimal] = None

    @property
    def ticker(self) -> str:
        """
        Extract clean ticker symbol without exchange suffix.
        
        Returns:
            Ticker symbol without .PL, .US, .DE suffix
            
        Example:
            >>> trade.symbol = "PKO.PL"
            >>> trade.ticker
            'PKO'
        """
        for suffix in [".PL", ".US", ".DE", ".UK", ".FR"]:
            if self.symbol.endswith(suffix):
                return self.symbol[:-len(suffix)]
        return self.symbol

    @property
    def exchange(self) -> Exchange:
        """
        Determine exchange from symbol suffix.
        
        Returns:
            Exchange enum value based on symbol suffix
            
        Example:
            >>> trade.symbol = "PKO.PL"
            >>> trade.exchange
            Exchange.WSE
        """
        suffix_map = {
            ".PL": Exchange.WSE,
            ".US": Exchange.NYSE,  # Simplified, could be NASDAQ
            ".DE": Exchange.XETRA,
        }
        for suffix, exchange in suffix_map.items():
            if self.symbol.endswith(suffix):
                return exchange
        return Exchange.UNKNOWN

    @property
    def asset_type(self) -> AssetType:
        """
        Determine asset type from symbol.
        
        Returns:
            AssetType enum value
            
        Example:
            >>> trade.symbol = "W20"
            >>> trade.asset_type
            AssetType.INDEX
        """
        # Check if it's a known CFD/Index
        base_symbol = self.ticker
        if base_symbol in CFD_SYMBOLS:
            return AssetType.INDEX
        
        # Check for ETF patterns
        if "ETF" in self.symbol.upper():
            return AssetType.ETF
            
        # Check if it has margin (indicates CFD)
        if self.margin and self.margin > 0:
            return AssetType.CFD
            
        return AssetType.STOCK

    @property
    def is_cfd(self) -> bool:
        """
        Check if this trade is a CFD/derivative.
        
        Returns:
            True if the trade is a CFD or index trade
        """
        return self.asset_type in (AssetType.CFD, AssetType.INDEX)

    @property
    def total_fees(self) -> Decimal:
        """
        Calculate total fees for this trade.
        
        Returns:
            Sum of commission, swap, and rollover fees
        """
        return self.commission + self.swap + self.rollover


@dataclass
class Account:
    """
    Represents an XTB trading account.
    
    Attributes:
        account_id: Account number
        account_type: Type of account (REGULAR, IKE, IKZE)
        currency: Base currency of the account
        owner_name: Account holder name
        balance: Current account balance
        equity: Current equity value
        
    Example:
        >>> account = Account(
        ...     account_id="2675791",
        ...     account_type=AccountType.REGULAR,
        ...     currency="PLN",
        ...     owner_name="Piotr Pośpiech",
        ... )
    """
    account_id: str
    account_type: AccountType
    currency: str
    owner_name: Optional[str] = None
    balance: Optional[Decimal] = None
    equity: Optional[Decimal] = None


@dataclass
class ProcessingResult:
    """
    Result of processing a single XTB export file.
    
    Attributes:
        source_file: Path to the source file
        account: Parsed account information
        trades: List of parsed trades
        trades_filtered: Number of trades filtered out
        errors: List of parsing/validation errors
        warnings: List of non-fatal warnings
        
    Example:
        >>> result = ProcessingResult(
        ...     source_file="account_2675791.xlsx",
        ...     account=account,
        ...     trades=[trade1, trade2],
        ...     trades_filtered=5,
        ... )
    """
    source_file: str
    account: Account
    trades: list[Trade] = field(default_factory=list)
    trades_filtered: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def total_trades(self) -> int:
        """Total number of trades including filtered ones."""
        return len(self.trades) + self.trades_filtered

    @property
    def date_range(self) -> tuple[Optional[datetime], Optional[datetime]]:
        """
        Get the date range of trades.
        
        Returns:
            Tuple of (earliest_date, latest_date) or (None, None) if no trades
        """
        if not self.trades:
            return None, None
        dates = [t.close_time for t in self.trades]
        return min(dates), max(dates)

    @property
    def has_errors(self) -> bool:
        """Check if processing had any errors."""
        return len(self.errors) > 0

