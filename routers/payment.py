from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from database import get_db
from models import User, Plan, Payment, PaymentStatus
from auth import require_user, get_current_user
from services import mercadopago_service
import json

router = APIRouter()
templates = Jinja2Templates(directory="templates")

@router.get("/plans", response_class=HTMLResponse)
async def plans_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user(request, None, db)
    result = await db.execute(select(Plan).where(Plan.is_active == True))
    plans = result.scalars().all()
    return templates.TemplateResponse("plans.html", {"request": request, "user": user, "plans": plans})

@router.post("/api/payment/create")
async def create_payment(
    data: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user)
):
    plan_id = data.get("plan_id")
    result = await db.execute(select(Plan).where(Plan.id == plan_id, Plan.is_active == True))
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Plano não encontrado")
    if plan.price <= 0:
        raise HTTPException(status_code=400, detail="Plano gratuito não requer pagamento")

    payment = Payment(
        user_id=current_user.id,
        plan_id=plan.id,
        amount=plan.price,
        status=PaymentStatus.pending,
    )
    db.add(payment)
    await db.commit()
    await db.refresh(payment)

    pix_data = await mercadopago_service.create_pix_payment(
        user_email=current_user.email,
        user_name=current_user.name,
        amount=plan.price,
        plan_name=plan.name,
        payment_id=payment.id,
    )

    if pix_data.get("error"):
        payment.status = PaymentStatus.cancelled
        await db.commit()
        raise HTTPException(status_code=500, detail=pix_data["error"])

    payment.pix_qr_code = pix_data.get("qr_code", "")
    payment.pix_qr_base64 = pix_data.get("qr_base64", "")
    payment.pix_copy_paste = pix_data.get("copy_paste", "")
    payment.mp_payment_id = pix_data.get("mp_payment_id", "")
    await db.commit()

    return {
        "payment_id": payment.id,
        "amount": payment.amount,
        "pix_qr_base64": payment.pix_qr_base64,
        "pix_copy_paste": payment.pix_copy_paste,
        "mp_payment_id": payment.mp_payment_id,
    }

@router.post("/api/payment/webhook")
async def payment_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    body = await request.json()
    if body.get("type") == "payment":
        mp_payment_id = str(body.get("data", {}).get("id", ""))
        if mp_payment_id:
            status_data = await mercadopago_service.check_payment_status(mp_payment_id)
            mp_status = status_data.get("status", "")

            result = await db.execute(select(Payment).where(Payment.mp_payment_id == mp_payment_id))
            payment = result.scalar_one_or_none()
            if payment:
                if mp_status == "approved":
                    payment.status = PaymentStatus.approved
                    result_user = await db.execute(select(User).where(User.id == payment.user_id))
                    user = result_user.scalar_one_or_none()
                    result_plan = await db.execute(select(Plan).where(Plan.id == payment.plan_id))
                    plan = result_plan.scalar_one_or_none()
                    if user and plan:
                        user.plan_id = plan.id
                        user.credits += plan.credits_per_month
                        db.add(user)
                elif mp_status in ("rejected", "cancelled"):
                    payment.status = PaymentStatus.rejected
                db.add(payment)
                await db.commit()
    return {"status": "ok"}

@router.get("/api/payment/{payment_id}/status")
async def get_payment_status(
    payment_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user)
):
    result = await db.execute(select(Payment).where(Payment.id == payment_id, Payment.user_id == current_user.id))
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Pagamento não encontrado")

    # Check real status from MP
    if payment.mp_payment_id and payment.status == PaymentStatus.pending:
        status_data = await mercadopago_service.check_payment_status(payment.mp_payment_id)
        mp_status = status_data.get("status", "")
        if mp_status == "approved":
            payment.status = PaymentStatus.approved
            result_plan = await db.execute(select(Plan).where(Plan.id == payment.plan_id))
            plan = result_plan.scalar_one_or_none()
            if plan:
                current_user.plan_id = plan.id
                current_user.credits += plan.credits_per_month
                db.add(current_user)
            db.add(payment)
            await db.commit()

    return {"status": payment.status.value, "amount": payment.amount}
