"""
Wallet and Transaction models for payment management.
"""
import uuid
from datetime import datetime
from decimal import Decimal
from sqlalchemy import String, Float, DateTime, ForeignKey, Text, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.types import GUID
import enum

from app.core.database import Base


class TransactionType(str, enum.Enum):
    """Types of wallet transactions."""
    DEPOSIT = "deposit"          # Money added to wallet
    WITHDRAWAL = "withdrawal"    # Money withdrawn
    ESCROW_HOLD = "escrow_hold"  # Money held for promotion
    ESCROW_RELEASE = "escrow_release"  # Money released to promoter
    ESCROW_REFUND = "escrow_refund"    # Money refunded to requester
    PLATFORM_FEE = "platform_fee"      # Platform charges
    AD_CREDIT = "ad_credit"      # Credits earned from watching ads


class TransactionStatus(str, enum.Enum):
    """Transaction status."""
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class Wallet(Base):
    """
    User wallet for managing balance and escrow.
    """
    __tablename__ = "wallets"
    
    id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Foreign key to user
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )
    
    # Balance (in INR, using float for simplicity - use Decimal in production)
    balance: Mapped[float] = mapped_column(Float, default=0.0)
    escrow_balance: Mapped[float] = mapped_column(Float, default=0.0)  # Money held for active promotions
    
    # Ad credits (free promotion credits)
    ad_credits: Mapped[float] = mapped_column(Float, default=0.0)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )
    
    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="wallet")
    transactions: Mapped[list["Transaction"]] = relationship(
        "Transaction",
        back_populates="wallet",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return f"<Wallet user={self.user_id} balance={self.balance}>"


class Transaction(Base):
    """
    Financial transaction record.
    """
    __tablename__ = "transactions"
    
    id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Foreign key to wallet
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("wallets.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Transaction details
    type: Mapped[TransactionType] = mapped_column(
        SQLEnum(TransactionType),
        nullable=False
    )
    status: Mapped[TransactionStatus] = mapped_column(
        SQLEnum(TransactionStatus),
        default=TransactionStatus.PENDING
    )
    
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    
    # Reference to promotion if applicable
    promotion_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("promotions.id", ondelete="SET NULL"),
        nullable=True
    )
    
    # Razorpay references
    razorpay_order_id: Mapped[str] = mapped_column(String(100), nullable=True)
    razorpay_payment_id: Mapped[str] = mapped_column(String(100), nullable=True)
    razorpay_signature: Mapped[str] = mapped_column(String(255), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    
    # Relationships
    wallet: Mapped["Wallet"] = relationship("Wallet", back_populates="transactions")
    
    def __repr__(self) -> str:
        return f"<Transaction {self.type.value} {self.amount}>"


# Import to avoid circular imports
from app.models.user import User
from app.models.promotion import Promotion
