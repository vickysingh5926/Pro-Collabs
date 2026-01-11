"""
Payment API routes - Razorpay integration.
"""
import hmac
import hashlib
from datetime import datetime
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from pydantic import BaseModel, Field
import razorpay

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.config import settings
from app.models.user import User
from app.models.wallet import Wallet, Transaction, TransactionType, TransactionStatus
from app.models.promotion import Promotion, PromotionStatus
from app.schemas.payment import (
    WalletResponse,
    TransactionResponse,
    TransactionListResponse,
    CreateOrderRequest,
    CreateOrderResponse,
    VerifyPaymentRequest,
    VerifyPaymentResponse,
    WithdrawalRequest,
    WithdrawalResponse,
    PayoutCalculation
)


router = APIRouter(prefix="/payments", tags=["Payments"])

# Initialize Razorpay client
razorpay_client = None
if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
    razorpay_client = razorpay.Client(
        auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
    )


def get_razorpay_client():
    """Get Razorpay client or raise error if not configured."""
    if not razorpay_client:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Payment service not configured"
        )
    return razorpay_client


@router.get("/wallet", response_model=WalletResponse)
async def get_wallet(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get current user's wallet.
    """
    result = await db.execute(
        select(Wallet).where(Wallet.user_id == current_user.id)
    )
    wallet = result.scalar_one_or_none()
    
    if not wallet:
        # Create wallet if doesn't exist
        wallet = Wallet(user_id=current_user.id)
        db.add(wallet)
        await db.commit()
        await db.refresh(wallet)
    
    return wallet


class AddMoneyRequest(BaseModel):
    """Simple add money request for development."""
    amount: float = Field(..., gt=0, description="Amount to add in INR")


class AddMoneyResponse(BaseModel):
    """Response for add money."""
    success: bool
    message: str
    new_balance: float
    transaction_id: UUID




@router.post("/add-money", response_model=AddMoneyResponse)
async def add_money(
    request: AddMoneyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Add money to wallet directly (development/testing endpoint).
    In production, this would be replaced by Razorpay payment flow.
    """
    # Get or create wallet
    result = await db.execute(
        select(Wallet).where(Wallet.user_id == current_user.id)
    )
    wallet = result.scalar_one_or_none()
    
    if not wallet:
        wallet = Wallet(user_id=current_user.id)
        db.add(wallet)
        await db.flush()
    
    # Create deposit transaction
    transaction = Transaction(
        wallet_id=wallet.id,
        type=TransactionType.DEPOSIT,
        status=TransactionStatus.COMPLETED,
        amount=request.amount,
        description=f"Added ₹{request.amount} to wallet",
        completed_at=datetime.utcnow()
    )
    db.add(transaction)
    
    # Update wallet balance
    wallet.balance += request.amount
    
    await db.commit()
    await db.refresh(wallet)
    await db.refresh(transaction)
    
    return AddMoneyResponse(
        success=True,
        message=f"₹{request.amount} added successfully",
        new_balance=wallet.balance,
        transaction_id=transaction.id
    )


@router.get("/transactions", response_model=TransactionListResponse)
async def list_transactions(
    type_filter: Optional[str] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List user's transactions.
    """
    # Get user's wallet
    result = await db.execute(
        select(Wallet).where(Wallet.user_id == current_user.id)
    )
    wallet = result.scalar_one_or_none()
    
    if not wallet:
        return TransactionListResponse(
            transactions=[],
            total=0,
            page=page,
            per_page=per_page
        )
    
    query = select(Transaction).where(Transaction.wallet_id == wallet.id)
    
    if type_filter:
        try:
            type_enum = TransactionType(type_filter)
            query = query.where(Transaction.type == type_enum)
        except ValueError:
            pass
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Order by created_at descending and paginate
    query = query.order_by(Transaction.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    transactions = result.scalars().all()
    
    return TransactionListResponse(
        transactions=transactions,
        total=total,
        page=page,
        per_page=per_page
    )


@router.post("/create-order", response_model=CreateOrderResponse)
async def create_order(
    order_data: CreateOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a Razorpay order for payment.
    """
    client = get_razorpay_client()
    
    # Amount in paise (1 INR = 100 paise)
    amount_paise = int(order_data.amount * 100)
    
    # Create Razorpay order
    try:
        razorpay_order = client.order.create({
            "amount": amount_paise,
            "currency": "INR",
            "notes": {
                "user_id": str(current_user.id),
                "promotion_id": str(order_data.promotion_id) if order_data.promotion_id else ""
            }
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create order: {str(e)}"
        )
    
    # Get user's wallet
    result = await db.execute(
        select(Wallet).where(Wallet.user_id == current_user.id)
    )
    wallet = result.scalar_one_or_none()
    
    if not wallet:
        wallet = Wallet(user_id=current_user.id)
        db.add(wallet)
        await db.flush()
    
    # Create pending transaction
    transaction = Transaction(
        wallet_id=wallet.id,
        type=TransactionType.DEPOSIT if not order_data.promotion_id else TransactionType.ESCROW_HOLD,
        status=TransactionStatus.PENDING,
        amount=order_data.amount,
        description=order_data.description or "Payment",
        promotion_id=order_data.promotion_id,
        razorpay_order_id=razorpay_order["id"]
    )
    db.add(transaction)
    await db.commit()
    
    return CreateOrderResponse(
        order_id=razorpay_order["id"],
        amount=amount_paise,
        currency="INR",
        key_id=settings.RAZORPAY_KEY_ID
    )


@router.post("/verify", response_model=VerifyPaymentResponse)
async def verify_payment(
    payment_data: VerifyPaymentRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Verify Razorpay payment signature and complete transaction.
    """
    client = get_razorpay_client()
    
    # Verify signature
    try:
        # Generate signature
        message = payment_data.razorpay_order_id + "|" + payment_data.razorpay_payment_id
        generated_signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode(),
            message.encode(),
            hashlib.sha256
        ).hexdigest()
        
        if generated_signature != payment_data.razorpay_signature:
            raise ValueError("Invalid signature")
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Payment verification failed: {str(e)}"
        )
    
    # Find and update transaction
    result = await db.execute(
        select(Transaction).where(
            Transaction.razorpay_order_id == payment_data.razorpay_order_id
        )
    )
    transaction = result.scalar_one_or_none()
    
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found"
        )
    
    # Update transaction
    transaction.razorpay_payment_id = payment_data.razorpay_payment_id
    transaction.razorpay_signature = payment_data.razorpay_signature
    transaction.status = TransactionStatus.COMPLETED
    transaction.completed_at = datetime.utcnow()
    
    # Get wallet
    result = await db.execute(
        select(Wallet).where(Wallet.id == transaction.wallet_id)
    )
    wallet = result.scalar_one()
    
    # Update balances
    if transaction.type == TransactionType.DEPOSIT:
        wallet.balance += transaction.amount
    elif transaction.type == TransactionType.ESCROW_HOLD:
        wallet.escrow_balance += transaction.amount
        # Update promotion status if linked
        if transaction.promotion_id:
            result = await db.execute(
                select(Promotion).where(Promotion.id == transaction.promotion_id)
            )
            promotion = result.scalar_one_or_none()
            if promotion and promotion.status == PromotionStatus.PENDING_PAYMENT:
                promotion.status = PromotionStatus.OPEN
                promotion.paid_at = datetime.utcnow()
    
    await db.commit()
    
    return VerifyPaymentResponse(
        success=True,
        message="Payment verified successfully",
        transaction_id=transaction.id
    )


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Handle Razorpay webhooks for payment events.
    """
    # Get raw body
    body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature", "")
    
    # Verify webhook signature
    if settings.RAZORPAY_WEBHOOK_SECRET:
        try:
            expected_signature = hmac.new(
                settings.RAZORPAY_WEBHOOK_SECRET.encode(),
                body,
                hashlib.sha256
            ).hexdigest()
            
            if signature != expected_signature:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid webhook signature"
                )
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Webhook verification failed"
            )
    
    # Parse payload
    import json
    payload = json.loads(body)
    event = payload.get("event")
    
    if event == "payment.captured":
        payment = payload.get("payload", {}).get("payment", {}).get("entity", {})
        order_id = payment.get("order_id")
        payment_id = payment.get("id")
        
        # Find transaction
        result = await db.execute(
            select(Transaction).where(Transaction.razorpay_order_id == order_id)
        )
        transaction = result.scalar_one_or_none()
        
        if transaction and transaction.status == TransactionStatus.PENDING:
            transaction.razorpay_payment_id = payment_id
            transaction.status = TransactionStatus.COMPLETED
            transaction.completed_at = datetime.utcnow()
            
            # Update wallet
            result = await db.execute(
                select(Wallet).where(Wallet.id == transaction.wallet_id)
            )
            wallet = result.scalar_one()
            
            if transaction.type == TransactionType.DEPOSIT:
                wallet.balance += transaction.amount
            elif transaction.type == TransactionType.ESCROW_HOLD:
                wallet.escrow_balance += transaction.amount
            
            await db.commit()
    
    return {"status": "ok"}


@router.post("/withdraw", response_model=WithdrawalResponse)
async def request_withdrawal(
    withdrawal_data: WithdrawalRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Request a withdrawal from wallet balance.
    """
    # Get wallet
    result = await db.execute(
        select(Wallet).where(Wallet.user_id == current_user.id)
    )
    wallet = result.scalar_one_or_none()
    
    if not wallet or wallet.balance < withdrawal_data.amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insufficient balance"
        )
    
    # Create withdrawal transaction
    transaction = Transaction(
        wallet_id=wallet.id,
        type=TransactionType.WITHDRAWAL,
        status=TransactionStatus.PENDING,
        amount=withdrawal_data.amount,
        description=f"Withdrawal to {withdrawal_data.account_holder_name}"
    )
    db.add(transaction)
    
    # Deduct from balance
    wallet.balance -= withdrawal_data.amount
    
    await db.commit()
    await db.refresh(transaction)
    
    # TODO: Initiate actual bank transfer via Razorpay Payouts
    
    return WithdrawalResponse(
        success=True,
        message="Withdrawal request submitted",
        transaction_id=transaction.id,
        estimated_time="2-3 business days"
    )


def calculate_payout(promotion: Promotion) -> PayoutCalculation:
    """
    Calculate payout based on duration bucket.
    
    Payment Logic:
    - < 30 minutes (0.5 hours): 100% refund to requester, no platform fee
    - 30 minutes to < 15 hours: Pro-rata split with 5% platform fee from BOTH parties
    - >= 15 hours: Full payout to promoter with 5% platform fee
    
    Platform fee = 5% from both requester's refund AND promoter's payout
    """
    PLATFORM_FEE_PERCENT = 0.05  # 5%
    FULL_REFUND_THRESHOLD_HOURS = 0.5  # 30 minutes
    FULL_PAYOUT_THRESHOLD_HOURS = 15  # 15 hours
    
    duration_hours = 0.0
    if promotion.started_at:
        if promotion.cancelled_at:
            duration_hours = (promotion.cancelled_at - promotion.started_at).total_seconds() / 3600
        elif promotion.completed_at:
            duration_hours = (promotion.completed_at - promotion.started_at).total_seconds() / 3600
        else:
            duration_hours = (datetime.utcnow() - promotion.started_at).total_seconds() / 3600
    
    total_budget = promotion.budget
    
    if duration_hours < FULL_REFUND_THRESHOLD_HOURS:
        # < 30 minutes: Full refund to requester, no fees
        return PayoutCalculation(
            promotion_id=promotion.id,
            duration_hours=duration_hours,
            original_amount=total_budget,
            promoter_payout=0,
            requester_refund=total_budget,
            platform_fee=0,
            bucket="full_refund"
        )
    elif duration_hours >= FULL_PAYOUT_THRESHOLD_HOURS:
        # >= 15 hours: Full payout to promoter minus 5% platform fee
        platform_fee = total_budget * PLATFORM_FEE_PERCENT
        promoter_payout = total_budget - platform_fee
        return PayoutCalculation(
            promotion_id=promotion.id,
            duration_hours=duration_hours,
            original_amount=total_budget,
            promoter_payout=promoter_payout,
            requester_refund=0,
            platform_fee=platform_fee,
            bucket="full_payout"
        )
    else:
        # 30 minutes to < 15 hours: Pro-rata split with 5% fee from BOTH
        # Calculate time ratio (0 at 30min, 1 at 15hr)
        effective_duration = duration_hours - FULL_REFUND_THRESHOLD_HOURS
        effective_max = FULL_PAYOUT_THRESHOLD_HOURS - FULL_REFUND_THRESHOLD_HOURS
        ratio = effective_duration / effective_max
        
        # Promoter gets proportional amount
        promoter_share = total_budget * ratio
        # Requester gets remaining amount
        requester_share = total_budget * (1 - ratio)
        
        # 5% platform fee from BOTH parties
        promoter_fee = promoter_share * PLATFORM_FEE_PERCENT
        requester_fee = requester_share * PLATFORM_FEE_PERCENT
        total_platform_fee = promoter_fee + requester_fee
        
        # Final amounts after fee deduction
        promoter_payout = promoter_share - promoter_fee
        requester_refund = requester_share - requester_fee
        
        return PayoutCalculation(
            promotion_id=promotion.id,
            duration_hours=duration_hours,
            original_amount=total_budget,
            promoter_payout=round(promoter_payout, 2),
            requester_refund=round(requester_refund, 2),
            platform_fee=round(total_platform_fee, 2),
            bucket="pro_rata"
        )

