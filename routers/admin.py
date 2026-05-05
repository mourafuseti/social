from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from database import get_db
from models import User, Analysis, Plan, Payment, UserRole
from auth import get_current_user, require_admin, get_password_hash, verify_password
import json, re

router = APIRouter()
templates = Jinja2Templates(directory="templates")

async def _admin_guard(request, db):
    user = await get_current_user(request, None, db)
    if not user:
        return None, RedirectResponse(url="/login", status_code=302)
    if user.role != UserRole.admin:
        return None, RedirectResponse(url="/dashboard", status_code=302)
    return user, None

# ──────────────────────────────────────────────────────────────────
# Pages
# ──────────────────────────────────────────────────────────────────

@router.get("/admin", response_class=HTMLResponse)
async def admin_dashboard(request: Request, db: AsyncSession = Depends(get_db)):
    user, redir = await _admin_guard(request, db)
    if redir: return redir

    total_users    = (await db.execute(select(func.count(User.id)))).scalar() or 0
    total_analyses = (await db.execute(select(func.count(Analysis.id)))).scalar() or 0
    total_revenue  = (await db.execute(
        select(func.sum(Payment.amount)).where(Payment.status == "approved")
    )).scalar() or 0.0

    result_u = await db.execute(select(User).order_by(desc(User.created_at)).limit(20))
    users = result_u.scalars().all()

    result_a = await db.execute(select(Analysis).order_by(desc(Analysis.created_at)).limit(10))
    recent_analyses = result_a.scalars().all()

    result_p = await db.execute(select(Plan))
    plans = result_p.scalars().all()

    return templates.TemplateResponse("admin/dashboard.html", {
        "request": request, "user": user,
        "total_users": total_users, "total_analyses": total_analyses,
        "total_revenue": total_revenue, "users": users,
        "recent_analyses": recent_analyses, "plans": plans,
    })

@router.get("/admin/users", response_class=HTMLResponse)
async def admin_users(request: Request, db: AsyncSession = Depends(get_db)):
    user, redir = await _admin_guard(request, db)
    if redir: return redir
    result = await db.execute(select(User).order_by(desc(User.created_at)))
    users = result.scalars().all()
    # load plans for each user
    for u in users:
        if u.plan_id:
            r = await db.execute(select(Plan).where(Plan.id == u.plan_id))
            u.plan = r.scalar_one_or_none()
        else:
            u.plan = None
    return templates.TemplateResponse("admin/users.html", {"request": request, "user": user, "users": users})

@router.get("/admin/users/new", response_class=HTMLResponse)
async def admin_user_new(request: Request, db: AsyncSession = Depends(get_db)):
    user, redir = await _admin_guard(request, db)
    if redir: return redir
    result_p = await db.execute(select(Plan).where(Plan.is_active == True))
    plans = result_p.scalars().all()
    return templates.TemplateResponse("admin/user_new.html", {"request": request, "user": user, "plans": plans})

@router.get("/admin/plans", response_class=HTMLResponse)
async def admin_plans(request: Request, db: AsyncSession = Depends(get_db)):
    user, redir = await _admin_guard(request, db)
    if redir: return redir
    result = await db.execute(select(Plan).order_by(Plan.price))
    plans = result.scalars().all()
    return templates.TemplateResponse("admin/plans.html", {"request": request, "user": user, "plans": plans})

@router.get("/admin/payments", response_class=HTMLResponse)
async def admin_payments(request: Request, db: AsyncSession = Depends(get_db)):
    user, redir = await _admin_guard(request, db)
    if redir: return redir
    result = await db.execute(select(Payment).order_by(desc(Payment.created_at)).limit(100))
    payments = result.scalars().all()
    return templates.TemplateResponse("admin/payments.html", {"request": request, "user": user, "payments": payments})

@router.get("/admin/settings", response_class=HTMLResponse)
async def admin_settings(request: Request, db: AsyncSession = Depends(get_db)):
    user, redir = await _admin_guard(request, db)
    if redir: return redir
    from config import settings as cfg
    return templates.TemplateResponse("admin/settings.html", {
        "request": request, "user": user,
        "ollama_url": cfg.ollama_url,
        "ollama_model": cfg.ollama_model,
        "mp_token": cfg.mercadopago_access_token or "",
        "mp_pubkey": cfg.mercadopago_public_key or "",
        "app_url": cfg.app_url,
        "twitter_token": cfg.twitter_bearer_token or "",
        "ig_session": cfg.instagram_session_id or "",
        "youtube_api_key": cfg.youtube_api_key or "",
    })

# ──────────────────────────────────────────────────────────────────
# API — Users
# ──────────────────────────────────────────────────────────────────

@router.post("/api/admin/users/create")
async def create_user(data: dict, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_admin)):
    result = await db.execute(select(User).where(User.email == data["email"]))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="E-mail já cadastrado")
    plan_id = data.get("plan_id")
    credits = int(data.get("credits", 0))
    if not credits and plan_id:
        r = await db.execute(select(Plan).where(Plan.id == plan_id))
        p = r.scalar_one_or_none()
        if p: credits = p.credits_per_month
    user = User(
        name=data["name"], email=data["email"],
        hashed_password=get_password_hash(data["password"]),
        role=UserRole.client, plan_id=plan_id, credits=credits,
    )
    db.add(user); await db.commit(); await db.refresh(user)
    return {"status": "ok", "id": user.id}

@router.post("/api/admin/users/{user_id}/toggle")
async def toggle_user(user_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_admin)):
    result = await db.execute(select(User).where(User.id == user_id))
    u = result.scalar_one_or_none()
    if not u: raise HTTPException(status_code=404, detail="Usuário não encontrado")
    u.is_active = not u.is_active
    await db.commit()
    return {"status": "ok", "is_active": u.is_active}

@router.post("/api/admin/users/{user_id}/edit")
async def edit_user(user_id: int, data: dict, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_admin)):
    result = await db.execute(select(User).where(User.id == user_id))
    u = result.scalar_one_or_none()
    if not u: raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if data.get("name"): u.name = data["name"]
    if data.get("email"): u.email = data["email"]
    if data.get("password"): u.hashed_password = get_password_hash(data["password"])
    await db.commit()
    return {"status": "ok"}

@router.post("/api/admin/users/{user_id}/credits")
async def add_credits(user_id: int, data: dict, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_admin)):
    result = await db.execute(select(User).where(User.id == user_id))
    u = result.scalar_one_or_none()
    if not u: raise HTTPException(status_code=404, detail="Usuário não encontrado")
    u.credits += int(data.get("credits", 0))
    await db.commit()
    return {"status": "ok", "credits": u.credits}

@router.delete("/api/admin/users/{user_id}/delete")
async def delete_user(user_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_admin)):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Não é possível excluir sua própria conta")
    result = await db.execute(select(User).where(User.id == user_id))
    u = result.scalar_one_or_none()
    if not u: raise HTTPException(status_code=404, detail="Usuário não encontrado")
    await db.delete(u); await db.commit()
    return {"status": "ok"}

# ──────────────────────────────────────────────────────────────────
# API — Plans
# ──────────────────────────────────────────────────────────────────

@router.post("/api/admin/plans")
async def create_plan(data: dict, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_admin)):
    from models import PlanType
    # auto-generate a type slug from name
    slug = re.sub(r'[^a-z0-9]', '_', data["name"].lower())[:20]
    # check unique
    r = await db.execute(select(Plan).where(Plan.type == slug))
    if r.scalar_one_or_none():
        slug = slug + "_2"
    try:
        ptype = PlanType(slug)
    except Exception:
        ptype = PlanType.basic
    plan = Plan(
        name=data["name"], type=ptype,
        price=float(data.get("price", 0)),
        credits_per_month=int(data.get("credits_per_month", 5)),
        max_analyses=int(data.get("max_analyses", 5)),
        features=data.get("features", ""),
    )
    db.add(plan); await db.commit(); await db.refresh(plan)
    return {"status": "ok", "id": plan.id}

@router.post("/api/admin/plans/{plan_id}/edit")
async def edit_plan(plan_id: int, data: dict, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_admin)):
    result = await db.execute(select(Plan).where(Plan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan: raise HTTPException(status_code=404, detail="Plano não encontrado")
    if data.get("name"): plan.name = data["name"]
    if "price" in data: plan.price = float(data["price"])
    if "credits_per_month" in data: plan.credits_per_month = int(data["credits_per_month"])
    if "max_analyses" in data: plan.max_analyses = int(data["max_analyses"])
    if "features" in data: plan.features = data["features"]
    await db.commit()
    return {"status": "ok"}

@router.post("/api/admin/plans/{plan_id}/toggle")
async def toggle_plan(plan_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_admin)):
    result = await db.execute(select(Plan).where(Plan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan: raise HTTPException(status_code=404, detail="Plano não encontrado")
    plan.is_active = not plan.is_active
    await db.commit()
    return {"status": "ok", "is_active": plan.is_active}

# ──────────────────────────────────────────────────────────────────
# API — Settings
# ──────────────────────────────────────────────────────────────────

def _write_env(updates: dict):
    """Update .env file with new values"""
    import os
    env_path = ".env"
    lines = []
    if os.path.exists(env_path):
        with open(env_path, "r") as f:
            lines = f.readlines()
    env = {}
    for line in lines:
        if "=" in line and not line.startswith("#"):
            k, v = line.strip().split("=", 1)
            env[k.strip()] = v.strip()
    env.update(updates)
    with open(env_path, "w") as f:
        for k, v in env.items():
            f.write(f"{k}={v}\n")

@router.post("/api/admin/settings/ollama")
async def save_ollama_settings(data: dict, current_user: User = Depends(require_admin)):
    _write_env({
        "OLLAMA_URL": data.get("ollama_url", "http://localhost:11434"),
        "OLLAMA_MODEL": data.get("ollama_model", "llama3.2:latest"),
    })
    return {"status": "ok"}

@router.post("/api/admin/settings/mercadopago")
async def save_mp_settings(data: dict, current_user: User = Depends(require_admin)):
    _write_env({
        "MERCADOPAGO_ACCESS_TOKEN": data.get("mp_token", ""),
        "MERCADOPAGO_PUBLIC_KEY": data.get("mp_pubkey", ""),
        "APP_URL": data.get("app_url", "http://localhost:8000"),
    })
    return {"status": "ok"}

@router.post("/api/admin/settings/twitter")
async def save_twitter_settings(data: dict, current_user: User = Depends(require_admin)):
    _write_env({"TWITTER_BEARER_TOKEN": data.get("twitter_bearer_token", "")})
    return {"status": "ok"}

@router.post("/api/admin/settings/instagram")
async def save_instagram_settings(data: dict, current_user: User = Depends(require_admin)):
    _write_env({"INSTAGRAM_SESSION_ID": data.get("session_id", "")})
    # Reload config cache
    from config import get_settings
    get_settings.cache_clear()
    return {"status": "ok"}

@router.post("/api/admin/settings/youtube")
async def save_youtube_settings(data: dict, current_user: User = Depends(require_admin)):
    _write_env({"YOUTUBE_API_KEY": data.get("youtube_api_key", "")})
    from config import get_settings
    get_settings.cache_clear()
    return {"status": "ok"}

@router.post("/api/admin/settings/password")
async def change_admin_password(data: dict, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_admin)):
    if not verify_password(data.get("current_password", ""), current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Senha atual incorreta")
    new_pw = data.get("new_password", "")
    if len(new_pw) < 6:
        raise HTTPException(status_code=400, detail="Nova senha deve ter pelo menos 6 caracteres")
    current_user.hashed_password = get_password_hash(new_pw)
    db.add(current_user); await db.commit()
    return {"status": "ok"}
