"""
Payment Pydantic schemas for Razorpay integration.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict


# ============= Wallet Schemas =============

class WalletResponse(BaseModel):
    """Schema for wallet response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    balance: float
    escrow_balance: float
    ad_credits: float


class TransactionResponse(BaseModel):
    """Schema for transaction response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    type: str
    status: str
    amount: float
    description: Optional[str]
    promotion_id: Optional[UUID]
    razorpay_order_id: Optional[str]
    razorpay_payment_id: Optional[str]
    created_at: datetime
    completed_at: Optional[datetime]


class TransactionListResponse(BaseModel):
    """Schema for paginated transaction list."""
    transactions: List[TransactionResponse]
    total: int
    page: int
    per_page: int


# ============= Razorpay Schemas =============

class CreateOrderRequest(BaseModel):
    """Schema for creating a Razorpay order."""
    amount: float = Field(..., gt=0)  # In INR
    promotion_id: Optional[UUID] = None  # If paying for a promotion
    description: Optional[str] = None


class CreateOrderResponse(BaseModel):
    """Schema for Razorpay order creation response."""
    order_id: str
    amount: int  # In paise
    currency: str = "INR"
    key_id: str


class VerifyPaymentRequest(BaseModel):
    """Schema for verifying Razorpay payment."""
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class VerifyPaymentResponse(BaseModel):
    """Schema for payment verification response."""
    success: bool
    message: str
    transaction_id: Optional[UUID] = None


class WithdrawalRequest(BaseModel):
    """Schema for withdrawal request."""
    amount: float = Field(..., gt=0)
    # Bank details (simplified - in production use proper bank account model)
    account_holder_name: str
    account_number: str
    ifsc_code: str


class WithdrawalResponse(BaseModel):
    """Schema for withdrawal response."""
    success: bool
    message: str
    transaction_id: Optional[UUID] = None
    estimated_time: Optional[str] = None


# ============= Payout Calculation Schemas =============

class PayoutCalculation(BaseModel):
    """Schema for payout calculation based on duration bucket."""
    promotion_id: UUID
    duration_hours: float
    original_amount: float
    promoter_payout: float
    requester_refund: float
    platform_fee: float
    bucket: str  # "full_refund", "pro_rata", "full_payout"
