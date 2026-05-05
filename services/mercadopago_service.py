import httpx
import json
from config import settings
from typing import Dict, Any

async def create_pix_payment(user_email: str, user_name: str, amount: float, plan_name: str, payment_id: int) -> Dict[str, Any]:
    """Create a PIX payment via Mercado Pago API"""
    if not settings.mercadopago_access_token:
        return {"error": "Mercado Pago não configurado", "qr_code": "", "qr_base64": "", "copy_paste": ""}

    payload = {
        "transaction_amount": float(amount),
        "description": f"SocialOSINT - Plano {plan_name}",
        "payment_method_id": "pix",
        "payer": {
            "email": user_email,
            "first_name": user_name.split()[0] if user_name else "Cliente",
            "last_name": " ".join(user_name.split()[1:]) if len(user_name.split()) > 1 else "SocialOSINT",
        },
        "external_reference": str(payment_id),
        "notification_url": f"{settings.app_url}/api/payment/webhook",
    }

    headers = {
        "Authorization": f"Bearer {settings.mercadopago_access_token}",
        "Content-Type": "application/json",
        "X-Idempotency-Key": f"payment-{payment_id}-{user_email}",
    }

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://api.mercadopago.com/v1/payments",
                json=payload,
                headers=headers
            )
            data = resp.json()
            if resp.status_code in (200, 201):
                point_interaction = data.get("point_of_interaction", {})
                transaction_data = point_interaction.get("transaction_data", {})
                return {
                    "mp_payment_id": str(data.get("id", "")),
                    "status": data.get("status", "pending"),
                    "qr_code": transaction_data.get("qr_code", ""),
                    "qr_base64": transaction_data.get("qr_code_base64", ""),
                    "copy_paste": transaction_data.get("qr_code", ""),
                    "error": None,
                }
            else:
                return {"error": data.get("message", "Erro ao criar pagamento"), "qr_code": "", "qr_base64": "", "copy_paste": ""}
    except Exception as e:
        return {"error": str(e), "qr_code": "", "qr_base64": "", "copy_paste": ""}

async def check_payment_status(mp_payment_id: str) -> Dict[str, Any]:
    """Check payment status from Mercado Pago"""
    if not settings.mercadopago_access_token or not mp_payment_id:
        return {"status": "unknown"}
    headers = {"Authorization": f"Bearer {settings.mercadopago_access_token}"}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"https://api.mercadopago.com/v1/payments/{mp_payment_id}",
                headers=headers
            )
            if resp.status_code == 200:
                data = resp.json()
                return {"status": data.get("status", "pending"), "detail": data.get("status_detail", "")}
    except Exception:
        pass
    return {"status": "unknown"}
