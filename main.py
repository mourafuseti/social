from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, RedirectResponse
from contextlib import asynccontextmanager
from database import init_db, AsyncSessionLocal
from routers import auth, analysis, payment, dashboard, admin
from models import Plan, PlanType, User, UserRole
from auth import get_password_hash
from sqlalchemy import select
import os

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await seed_plans()
    yield

async def seed_plans():
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Plan))
        if result.scalars().first():
            return
        plans = [
            Plan(name="Gratuito", type=PlanType.free, price=0, credits_per_month=5, max_analyses=5,
                 features="5 análises/mês,Instagram + Twitter,Relatório básico"),
            Plan(name="Basic", type=PlanType.basic, price=29.90, credits_per_month=50, max_analyses=50,
                 features="50 análises/mês,Instagram + Twitter,Relatório com IA,Histórico completo"),
            Plan(name="Pro", type=PlanType.pro, price=79.90, credits_per_month=200, max_analyses=200,
                 features="200 análises/mês,Instagram + Twitter,Relatório avançado com IA,Exportar PDF,Suporte prioritário"),
            Plan(name="Enterprise", type=PlanType.enterprise, price=199.90, credits_per_month=1000, max_analyses=1000,
                 features="1000 análises/mês,Todas as plataformas,API acesso,Relatórios ilimitados,Suporte dedicado"),
        ]
        for p in plans:
            db.add(p)
        await db.commit()

app = FastAPI(title="SocialOSINT", version="1.0.0", lifespan=lifespan)

os.makedirs("static/css", exist_ok=True)
os.makedirs("static/js", exist_ok=True)
os.makedirs("templates/admin", exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")

app.include_router(auth.router)
app.include_router(analysis.router)
app.include_router(payment.router)
app.include_router(dashboard.router)
app.include_router(admin.router)

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    from database import AsyncSessionLocal
    from auth import get_current_user
    async with AsyncSessionLocal() as db:
        user = await get_current_user(request, None, db)
    if user:
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/health")
async def health():
    return {"status": "ok"}
