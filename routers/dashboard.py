from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from database import get_db
from models import User, Analysis, Plan, Payment
from auth import get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="templates")

@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user(request, None, db)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if user.role.value == "admin":
        return RedirectResponse(url="/admin", status_code=302)

    # Get recent analyses
    result = await db.execute(
        select(Analysis).where(Analysis.user_id == user.id)
        .order_by(desc(Analysis.created_at)).limit(10)
    )
    analyses = result.scalars().all()

    # Get plan info
    plan = None
    if user.plan_id:
        result_plan = await db.execute(select(Plan).where(Plan.id == user.plan_id))
        plan = result_plan.scalar_one_or_none()

    # Stats
    result_count = await db.execute(
        select(func.count(Analysis.id)).where(Analysis.user_id == user.id)
    )
    total_analyses = result_count.scalar() or 0

    ig_count = await db.execute(
        select(func.count(Analysis.id)).where(Analysis.user_id == user.id, Analysis.platform == "instagram")
    )
    tw_count = await db.execute(
        select(func.count(Analysis.id)).where(Analysis.user_id == user.id, Analysis.platform == "twitter")
    )

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "analyses": analyses,
        "plan": plan,
        "total_analyses": total_analyses,
        "ig_count": ig_count.scalar() or 0,
        "tw_count": tw_count.scalar() or 0,
    })

@router.get("/api/ollama/status")
async def ollama_status():
    from services.ollama_service import check_ollama_status
    return await check_ollama_status()
