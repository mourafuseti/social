from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from database import get_db
from models import User, Analysis
from auth import require_user, get_current_user
from services import instagram_service, twitter_service, ollama_service, youtube_service, tiktok_service
import json, httpx, base64

router = APIRouter()
templates = Jinja2Templates(directory="templates")

@router.get("/analyze", response_class=HTMLResponse)
async def analyze_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user(request, None, db)
    if not user:
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("analyze.html", {"request": request, "user": user})

@router.post("/api/analyze")
async def run_analysis(
    data: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user)
):
    platform = data.get("platform", "").lower()
    username = data.get("username", "").strip().lstrip("@")

    if not username:
        raise HTTPException(status_code=400, detail="Username obrigatório")
    if platform not in ("instagram", "twitter", "youtube", "tiktok"):
        raise HTTPException(status_code=400, detail="Plataforma inválida")
    if current_user.credits <= 0:
        raise HTTPException(status_code=403, detail="Créditos insuficientes. Faça upgrade do seu plano.")

    # Fetch profile
    if platform == "instagram":
        profile = await instagram_service.get_instagram_profile(username)
        anomalies = instagram_service.detect_anomalies(profile)
    elif platform == "twitter":
        profile = await twitter_service.get_twitter_profile(username)
        anomalies = twitter_service.detect_anomalies(profile)
    elif platform == "youtube":
        profile = await youtube_service.get_youtube_profile(username)
        anomalies = youtube_service.detect_anomalies(profile)
    else:  # tiktok
        profile = await tiktok_service.get_tiktok_profile(username)
        anomalies = tiktok_service.detect_anomalies(profile)

    # Generate AI report
    ai_report = await ollama_service.generate_analysis_report(profile, platform, anomalies)

    def safe_str(s):
        """Remove surrogate characters que quebram o SQLite"""
        if not s:
            return ""
        return s.encode("utf-8", errors="replace").decode("utf-8", errors="replace")

    def safe_json(obj):
        return json.dumps(obj, ensure_ascii=True)

    # Save analysis
    analysis = Analysis(
        user_id=current_user.id,
        platform=platform,
        username=username,
        display_name=safe_str(profile.get("display_name", "")),
        profile_pic=safe_str(profile.get("profile_pic", "")),
        followers=profile.get("followers", 0),
        following=profile.get("following", 0),
        posts_count=profile.get("posts_count", 0),
        bio=safe_str(profile.get("bio", "")),
        is_verified=profile.get("is_verified", False),
        is_private=profile.get("is_private", False),
        engagement_rate=profile.get("engagement_rate", 0.0),
        raw_data=safe_json(profile),
        ai_report=safe_str(ai_report),
        anomalies=safe_json(anomalies),
    )
    db.add(analysis)

    # Deduct credit
    current_user.credits -= 1
    db.add(current_user)
    await db.commit()
    await db.refresh(analysis)

    return {
        "id": analysis.id,
        "profile": profile,
        "anomalies": anomalies,
        "ai_report": ai_report,
        "credits_remaining": current_user.credits,
    }

@router.get("/api/proxy/image")
async def proxy_image(url: str):
    """Proxy para imagens bloqueadas por CORS (ex: fotos de perfil do Instagram)"""
    if not url or not url.startswith("http"):
        raise HTTPException(status_code=400, detail="URL inválida")
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://www.instagram.com/",
        }
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            content_type = resp.headers.get("content-type", "image/jpeg")
            return Response(content=resp.content, media_type=content_type)
    except Exception:
        raise HTTPException(status_code=502, detail="Não foi possível carregar a imagem")

@router.get("/analysis/{analysis_id}", response_class=HTMLResponse)
async def analysis_detail(analysis_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user(request, None, db)
    if not user:
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/login", status_code=302)

    result = await db.execute(select(Analysis).where(Analysis.id == analysis_id, Analysis.user_id == user.id))
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Análise não encontrada")

    profile = json.loads(analysis.raw_data)
    anomalies = json.loads(analysis.anomalies)

    return templates.TemplateResponse("analysis_detail.html", {
        "request": request,
        "user": user,
        "analysis": analysis,
        "profile": profile,
        "anomalies": anomalies,
    })
