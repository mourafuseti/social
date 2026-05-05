from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from database import get_db
from models import User, Plan, UserRole
from schemas import UserCreate, UserLogin, Token
from auth import get_password_hash, verify_password, create_access_token, get_current_user
import json
import re

router = APIRouter()
templates = Jinja2Templates(directory="templates")

@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user(request, None, db)
    if user:
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request})

@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user(request, None, db)
    if user:
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse("register.html", {"request": request})

def _validate_cpf(cpf: str) -> bool:
    """Valida CPF com algoritmo oficial (dígitos verificadores)."""
    digits = re.sub(r"\D", "", cpf)
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    # 1º dígito
    s = sum(int(digits[i]) * (10 - i) for i in range(9))
    d1 = (s * 10 % 11) % 10
    if d1 != int(digits[9]):
        return False
    # 2º dígito
    s = sum(int(digits[i]) * (11 - i) for i in range(10))
    d2 = (s * 10 % 11) % 10
    return d2 == int(digits[10])


@router.post("/api/auth/register")
async def register(user_data: UserCreate, db: AsyncSession = Depends(get_db)):
    import re as _re

    if not user_data.terms_accepted:
        raise HTTPException(status_code=400, detail="Você deve aceitar os Termos de Uso para se cadastrar")

    # Valida CPF
    cpf_clean = _re.sub(r"\D", "", user_data.cpf or "")
    if not cpf_clean:
        raise HTTPException(status_code=400, detail="CPF é obrigatório")
    if not _validate_cpf(cpf_clean):
        raise HTTPException(status_code=400, detail="CPF inválido. Verifique os dígitos e tente novamente")

    result = await db.execute(select(User).where(User.email == user_data.email))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email já cadastrado")

    # CPF duplicado
    result_cpf = await db.execute(select(User).where(User.cpf == cpf_clean))
    if result_cpf.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="CPF já cadastrado em outra conta")

    # First user becomes admin
    result_count = await db.execute(select(User))
    users = result_count.scalars().all()
    role = UserRole.admin if len(users) == 0 else UserRole.client

    # Assign free plan
    result_plan = await db.execute(select(Plan).where(Plan.type == "free"))
    free_plan = result_plan.scalar_one_or_none()

    user = User(
        name=user_data.name,
        email=user_data.email,
        hashed_password=get_password_hash(user_data.password),
        cpf=cpf_clean,
        terms_accepted=True,
        role=role,
        plan_id=free_plan.id if free_plan else None,
        credits=free_plan.credits_per_month if free_plan else 5,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token({"sub": user.email})
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role}}

@router.post("/api/auth/login")
async def login(user_data: UserLogin, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == user_data.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(user_data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Email ou senha incorretos")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Conta desativada")
    token = create_access_token({"sub": user.email})
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role}}

@router.get("/logout")
async def logout(response: Response):
    response = RedirectResponse(url="/login", status_code=302)
    response.delete_cookie("access_token")
    return response
