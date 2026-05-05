import httpx
import json
import re
import asyncio
from typing import Optional, Dict, Any
from config import settings

async def get_instagram_profile(username: str) -> Dict[str, Any]:
    """Fetch public Instagram profile data.
    Uses session cookie if configured for best results.
    Falls back to unauthenticated scraping otherwise.
    """
    username = username.lstrip("@")

    # ── Método 1: Instaloader com session cookie (mais confiável) ──
    if settings.instagram_session_id:
        try:
            result = await asyncio.get_event_loop().run_in_executor(
                None, _fetch_with_instaloader, username, settings.instagram_session_id
            )
            if result and not result.get("error"):
                return result
        except Exception:
            pass

    # ── Método 2: API web com cookies de sessão via httpx ──
    session_cookie = settings.instagram_session_id
    base_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "*/*",
        "Accept-Language": "pt-BR,pt;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "X-IG-App-ID": "936619743392459",
        "X-ASBD-ID": "198387",
        "X-IG-WWW-Claim": "0",
        "Origin": "https://www.instagram.com",
        "Referer": f"https://www.instagram.com/{username}/",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }
    if session_cookie:
        base_headers["Cookie"] = f"sessionid={session_cookie}; ds_user_id=1;"

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
            url = f"https://www.instagram.com/api/v1/users/web_profile_info/?username={username}"
            resp = await client.get(url, headers=base_headers)
            if resp.status_code == 200:
                data = resp.json()
                user = data.get("data", {}).get("user", {})
                if user:
                    return _parse_instagram_user(user, username)
    except Exception:
        pass

    # ── Método 3: HTML scraping ──
    try:
        html_headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.9",
        }
        if session_cookie:
            html_headers["Cookie"] = f"sessionid={session_cookie};"
        async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
            resp = await client.get(f"https://www.instagram.com/{username}/", headers=html_headers)
            if resp.status_code == 200:
                result = _extract_from_html(resp.text, username)
                if result:
                    return result
    except Exception:
        pass

    if not session_cookie:
        return _empty_profile(
            username, "instagram",
            "Instagram requer autenticação. Configure o Session ID do Instagram nas configurações do Admin para ativar análises completas."
        )
    return _empty_profile(username, "instagram", "Perfil não encontrado ou privado.")


def _fetch_with_instaloader(username: str, session_id: str) -> Dict[str, Any]:
    """Fetch via Instaloader com session cookie — roda em thread executor"""
    import instaloader
    L = instaloader.Instaloader(
        quiet=True, download_pictures=False, download_videos=False,
        download_comments=False, save_metadata=False
    )
    # Inject session cookie
    L.context._session.cookies.set("sessionid", session_id, domain=".instagram.com")
    L.context._session.cookies.set("ig_did", "AAAAAA", domain=".instagram.com")
    L.context._session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    })
    profile = instaloader.Profile.from_username(L.context, username)
    followers = profile.followers
    following = profile.followees
    posts = profile.mediacount
    engagement = _estimate_engagement_rate(followers, posts)
    credibility = _calc_credibility_score(followers, following, posts, profile.is_verified, profile.biography or "")
    avg_ppm = _estimate_posts_per_month(posts)

    # Localização (disponível para contas business)
    location = ""
    try:
        city = profile.city_name or ""
        if city:
            location = city
    except Exception:
        pass
    try:
        if not location and profile.business_address_json:
            addr = profile.business_address_json
            parts = [addr.get("city_name", ""), addr.get("country_code", "")]
            location = ", ".join(p for p in parts if p)
    except Exception:
        pass

    monthly_reach, monthly_imp = _estimate_monthly_reach(followers, avg_ppm, engagement)

    return {
        "username": profile.username,
        "display_name": profile.full_name,
        "bio": profile.biography,
        "followers": followers,
        "following": following,
        "posts_count": posts,
        "profile_pic": str(profile.profile_pic_url),
        "is_verified": profile.is_verified,
        "is_private": profile.is_private,
        "is_business": profile.is_business_account,
        "category": profile.business_category_name or "",
        "external_url": profile.external_url or "",
        "platform": "instagram",
        "profile_url": f"https://instagram.com/{username}",
        "engagement_rate": engagement,
        "credibility_score": credibility,
        "followers_following_ratio": round(followers / max(following, 1), 2),
        "followers_per_post": round(followers / max(posts, 1), 1),
        "avg_posts_per_month": avg_ppm,
        "account_tier": _get_account_tier(followers),
        "location": location,
        "estimated_monthly_reach": monthly_reach,
        "estimated_monthly_impressions": monthly_imp,
        "audience": analyze_audience(profile.biography or "", location, followers, following,
                                     profile.external_url or "", profile.business_category_name or ""),
        "error": None,
    }


def _extract_from_html(html: str, username: str) -> Optional[Dict[str, Any]]:
    """Tenta extrair dados do HTML da página de perfil"""
    # Tenta JSON embutido no HTML
    patterns = [
        r'"edge_followed_by":\{"count":(\d+)\}',
        r'"follower_count":(\d+)',
    ]
    followers = 0
    for p in patterns:
        m = re.search(p, html)
        if m:
            followers = int(m.group(1))
            break

    if followers == 0:
        return None

    following = 0
    m = re.search(r'"edge_follow":\{"count":(\d+)\}', html)
    if m: following = int(m.group(1))

    posts = 0
    m = re.search(r'"edge_owner_to_timeline_media":\{"count":(\d+)\}', html)
    if m: posts = int(m.group(1))

    bio = ""
    m = re.search(r'"biography":"([^"]*)"', html)
    if m: bio = m.group(1).encode().decode('unicode_escape')

    display_name = ""
    m = re.search(r'"full_name":"([^"]*)"', html)
    if m: display_name = m.group(1)

    pic = ""
    m = re.search(r'"profile_pic_url_hd":"([^"]*)"', html)
    if m: pic = m.group(1).replace(r'\/', '/')
    else:
        m = re.search(r'"profile_pic_url":"([^"]*)"', html)
        if m: pic = m.group(1).replace(r'\/', '/')

    is_verified = '"is_verified":true' in html
    is_private = '"is_private":true' in html

    engagement = _estimate_engagement_rate(followers, posts)
    credibility = _calc_credibility_score(followers, following, posts, is_verified, bio)
    avg_ppm = _estimate_posts_per_month(posts)
    monthly_reach, monthly_imp = _estimate_monthly_reach(followers, avg_ppm, engagement)

    # Tenta extrair país/cidade de JSON embutido
    location = ""
    m = re.search(r'"city_name":"([^"]+)"', html)
    if m: location = m.group(1)
    if not location:
        m = re.search(r'"location_name":"([^"]+)"', html)
        if m: location = m.group(1)

    return {
        "username": username,
        "display_name": display_name,
        "bio": bio,
        "followers": followers,
        "following": following,
        "posts_count": posts,
        "profile_pic": pic,
        "is_verified": is_verified,
        "is_private": is_private,
        "is_business": '"is_business_account":true' in html,
        "category": "",
        "external_url": "",
        "platform": "instagram",
        "profile_url": f"https://instagram.com/{username}",
        "engagement_rate": engagement,
        "credibility_score": credibility,
        "followers_following_ratio": round(followers / max(following, 1), 2),
        "followers_per_post": round(followers / max(posts, 1), 1),
        "avg_posts_per_month": avg_ppm,
        "account_tier": _get_account_tier(followers),
        "location": location,
        "estimated_monthly_reach": monthly_reach,
        "estimated_monthly_impressions": monthly_imp,
        "audience": analyze_audience(bio, location, followers, following),
        "error": None,
    }

def _parse_instagram_user(user: dict, username: str) -> Dict[str, Any]:
    edge_followed = user.get("edge_followed_by", {}).get("count", 0)
    edge_follow = user.get("edge_follow", {}).get("count", 0)
    posts = user.get("edge_owner_to_timeline_media", {}).get("count", 0)

    # Engagement rate: média de likes+comentários por post / seguidores * 100
    # Como não temos likes individuais via scraping público, usamos fórmula estimada
    # Baseada em benchmarks da indústria por faixa de seguidores
    engagement = _estimate_engagement_rate(edge_followed, posts)

    # Credibility score (0-100)
    credibility = _calc_credibility_score(edge_followed, edge_follow, posts,
        user.get("is_verified", False), user.get("biography", ""))

    avg_ppm = _estimate_posts_per_month(posts)
    monthly_reach, monthly_imp = _estimate_monthly_reach(edge_followed, avg_ppm, engagement)

    return {
        "username": user.get("username", username),
        "display_name": user.get("full_name", ""),
        "bio": user.get("biography", ""),
        "followers": edge_followed,
        "following": edge_follow,
        "posts_count": posts,
        "profile_pic": user.get("profile_pic_url_hd") or user.get("profile_pic_url", ""),
        "is_verified": user.get("is_verified", False),
        "is_private": user.get("is_private", False),
        "is_business": user.get("is_business_account", False),
        "category": user.get("category_name", ""),
        "external_url": user.get("external_url", ""),
        "platform": "instagram",
        "profile_url": f"https://instagram.com/{username}",
        "engagement_rate": engagement,
        "credibility_score": credibility,
        "followers_following_ratio": round(edge_followed / max(edge_follow, 1), 2),
        "followers_per_post": round(edge_followed / max(posts, 1), 1),
        "avg_posts_per_month": avg_ppm,
        "account_tier": _get_account_tier(edge_followed),
        "location": user.get("city_name", "") or "",
        "estimated_monthly_reach": monthly_reach,
        "estimated_monthly_impressions": monthly_imp,
        "audience": analyze_audience(
            user.get("biography", ""), user.get("city_name", "") or "",
            edge_followed, edge_follow,
            user.get("external_url", "") or "", user.get("category_name", "") or ""
        ),
        "error": None,
    }

def _parse_instagram_graphql(user: dict, username: str) -> Dict[str, Any]:
    followers = user.get("edge_followed_by", {}).get("count", 0)
    following = user.get("edge_follow", {}).get("count", 0)
    posts = user.get("edge_owner_to_timeline_media", {}).get("count", 0)
    return {
        "username": user.get("username", username),
        "display_name": user.get("full_name", ""),
        "bio": user.get("biography", ""),
        "followers": followers,
        "following": following,
        "posts_count": posts,
        "profile_pic": user.get("profile_pic_url_hd", ""),
        "is_verified": user.get("is_verified", False),
        "is_private": user.get("is_private", False),
        "is_business": user.get("is_business_account", False),
        "category": "",
        "external_url": user.get("external_url", ""),
        "platform": "instagram",
        "profile_url": f"https://instagram.com/{username}",
        "engagement_rate": 0.0,
        "error": None,
    }

def _empty_profile(username: str, platform: str, error: str = "") -> Dict[str, Any]:
    return {
        "username": username,
        "display_name": "",
        "bio": "",
        "followers": 0,
        "following": 0,
        "posts_count": 0,
        "profile_pic": "",
        "is_verified": False,
        "is_private": True,
        "is_business": False,
        "category": "",
        "external_url": "",
        "platform": platform,
        "profile_url": f"https://instagram.com/{username}",
        "engagement_rate": 0.0,
        "credibility_score": 0,
        "followers_following_ratio": 0.0,
        "avg_posts_per_month": 0,
        "account_tier": "Nano",
        "followers_per_post": 0.0,
        "location": "",
        "estimated_monthly_reach": 0,
        "estimated_monthly_impressions": 0,
        "audience": {},
        "error": error,
    }

def _estimate_engagement_rate(followers: int, posts: int) -> float:
    """Estima taxa de engajamento com base em benchmarks da indústria"""
    if followers <= 0 or posts <= 0:
        return 0.0
    # Benchmarks: nano >8%, micro 4-6%, mid 2-3%, macro 1-2%, mega <1%
    if followers < 1_000:
        base = 8.0
    elif followers < 10_000:
        base = 5.5
    elif followers < 100_000:
        base = 3.5
    elif followers < 1_000_000:
        base = 1.8
    else:
        base = 0.8
    # Pequeno ajuste por frequência de posts
    post_factor = min(posts / 100, 1.5)
    return round(base * (0.7 + 0.3 * post_factor), 2)

def _calc_credibility_score(followers: int, following: int, posts: int,
                             verified: bool, bio: str) -> int:
    score = 50
    ratio = followers / max(following, 1)
    if ratio > 5: score += 20
    elif ratio > 2: score += 10
    elif ratio < 0.5: score -= 20
    if posts > 100: score += 10
    elif posts > 30: score += 5
    elif posts < 5: score -= 15
    if verified: score += 15
    if bio and len(bio) > 20: score += 5
    if following > 5000: score -= 10
    if followers > 10000 and posts < 10: score -= 25
    return max(0, min(100, score))

def _estimate_monthly_reach(followers: int, avg_posts_per_month: float, engagement_rate: float) -> tuple[int, int]:
    """
    Estima alcance mensal único e impressões mensais.
    - Alcance orgânico por post ≈ 20% dos seguidores (benchmark Instagram 2024)
    - Alta taxa de engajamento eleva até 35%; baixa cai para 10-15%
    - Impressões = alcance × fator de re-visualização (~2.5x)
    """
    if followers <= 0:
        return 0, 0
    # Taxa de alcance por post baseada no engajamento
    if engagement_rate >= 5:
        reach_rate = 0.30
    elif engagement_rate >= 3:
        reach_rate = 0.22
    elif engagement_rate >= 1:
        reach_rate = 0.15
    else:
        reach_rate = 0.10
    # Impressões mensais = seguidores × taxa × posts no mês
    monthly_imp = round(followers * reach_rate * max(avg_posts_per_month, 1))
    # Alcance único: usuários distintos (com cap em 80% dos seguidores)
    monthly_reach = min(round(followers * min(reach_rate * 2.5, 0.80)), followers)
    return monthly_reach, monthly_imp


def _estimate_posts_per_month(posts: int) -> float:
    """Estimativa simples — sem data de criação disponível via scraping"""
    if posts <= 0: return 0
    # Assume conta ativa por ~2 anos em média
    return round(posts / 24, 1)

def analyze_audience(bio: str, location: str, followers: int, following: int,
                     external_url: str = "", category: str = "") -> dict:
    """
    Infere informações de audiência a partir de dados públicos do perfil.
    Retorna idioma, mercado primário estimado, nicho e palavras-chave.
    """
    bio = bio or ""
    location = location or ""

    # ── Detecção de idioma ───────────────────────────────────────
    lang_code = "desconhecido"
    lang_name = "Desconhecido"
    lang_flag = "🌐"
    if bio.strip():
        try:
            from langdetect import detect
            detected = detect(bio)
            lang_map = {
                "pt": ("Português", "🇧🇷"),
                "en": ("Inglês", "🇺🇸"),
                "es": ("Espanhol", "🇪🇸"),
                "fr": ("Francês", "🇫🇷"),
                "de": ("Alemão", "🇩🇪"),
                "it": ("Italiano", "🇮🇹"),
                "ja": ("Japonês", "🇯🇵"),
                "ko": ("Coreano", "🇰🇷"),
                "zh-cn": ("Chinês", "🇨🇳"),
                "ar": ("Árabe", "🇸🇦"),
                "ru": ("Russo", "🇷🇺"),
                "nl": ("Holandês", "🇳🇱"),
                "tr": ("Turco", "🇹🇷"),
                "hi": ("Hindi", "🇮🇳"),
                "th": ("Tailandês", "🇹🇭"),
            }
            lang_code = detected
            lang_name, lang_flag = lang_map.get(detected, ("Outro", "🌐"))
        except Exception:
            pass

    # ── Mercado primário estimado ────────────────────────────────
    market = _infer_market(lang_code, location, bio)

    # ── Detecção de nicho ────────────────────────────────────────
    niches = _detect_niches(bio, category, external_url)

    # ── Hashtag / palavras-chave da bio ─────────────────────────
    hashtags = re.findall(r"#(\w+)", bio)
    keywords = list(dict.fromkeys(hashtags))[:8]

    # ── Tipo de conta inferido ──────────────────────────────────
    ratio = followers / max(following, 1)
    if ratio > 20:
        account_type = "Criador de conteúdo / Mídia"
    elif ratio > 5:
        account_type = "Influenciador / Personalidade"
    elif ratio > 1:
        account_type = "Conta pessoal ativa"
    else:
        account_type = "Conta em crescimento / Nova"

    return {
        "language_code": lang_code,
        "language_name": lang_name,
        "language_flag": lang_flag,
        "primary_market": market["name"],
        "market_confidence": market["confidence"],
        "market_flag": market["flag"],
        "niches": niches,
        "hashtags": keywords,
        "account_type": account_type,
    }


def _infer_market(lang_code: str, location: str, bio: str) -> dict:
    loc_lower = (location + " " + bio).lower()

    # Palavras-chave geográficas
    geo_signals = {
        "Brasil": (["brasil", "brazil", "br", "são paulo", "rio", "belo horizonte",
                    "curitiba", "brasília", "recife", "salvador", "fortaleza"], "🇧🇷"),
        "EUA / Global": (["usa", "united states", "new york", "california", "los angeles",
                          "miami", "chicago", "houston", "english"], "🇺🇸"),
        "Portugal": (["portugal", "lisboa", "porto", "coimbra", "pt"], "🇵🇹"),
        "Espanha": (["spain", "españa", "madrid", "barcelona", "espanha"], "🇪🇸"),
        "México": (["mexico", "méxico", "cdmx", "guadalajara", "monterrey"], "🇲🇽"),
        "Argentina": (["argentina", "buenos aires", "córdoba", "rosario"], "🇦🇷"),
        "Colômbia": (["colombia", "bogotá", "medellín", "cali"], "🇨🇴"),
        "Reino Unido": (["uk", "london", "england", "united kingdom", "manchester"], "🇬🇧"),
        "França": (["france", "paris", "lyon", "marseille", "français"], "🇫🇷"),
        "Alemanha": (["germany", "deutschland", "berlin", "münchen"], "🇩🇪"),
        "Itália": (["italy", "italia", "rome", "milan", "napoli"], "🇮🇹"),
        "Índia": (["india", "mumbai", "delhi", "bangalore", "hindi"], "🇮🇳"),
        "Japão": (["japan", "tokyo", "osaka", "japonês"], "🇯🇵"),
    }

    for country, (keywords, flag) in geo_signals.items():
        if any(kw in loc_lower for kw in keywords):
            return {"name": country, "confidence": "Alta", "flag": flag}

    # Fallback por idioma
    lang_to_market = {
        "pt":    {"name": "Brasil / Portugal",    "confidence": "Média", "flag": "🇧🇷"},
        "en":    {"name": "EUA / Internacional",  "confidence": "Média", "flag": "🇺🇸"},
        "es":    {"name": "América Latina / ES",  "confidence": "Média", "flag": "🇪🇸"},
        "fr":    {"name": "França / Francófono",  "confidence": "Média", "flag": "🇫🇷"},
        "de":    {"name": "Alemanha / DACH",       "confidence": "Média", "flag": "🇩🇪"},
        "it":    {"name": "Itália",               "confidence": "Média", "flag": "🇮🇹"},
        "ja":    {"name": "Japão",                "confidence": "Média", "flag": "🇯🇵"},
        "ko":    {"name": "Coreia do Sul",         "confidence": "Média", "flag": "🇰🇷"},
        "hi":    {"name": "Índia",                "confidence": "Média", "flag": "🇮🇳"},
        "ar":    {"name": "Países Árabes",        "confidence": "Média", "flag": "🇸🇦"},
        "ru":    {"name": "Rússia / Europa Leste","confidence": "Média", "flag": "🇷🇺"},
    }
    if lang_code in lang_to_market:
        return lang_to_market[lang_code]

    return {"name": "Internacional / Não identificado", "confidence": "Baixa", "flag": "🌐"}


def _detect_niches(bio: str, category: str, url: str) -> list:
    bio_lower = (bio + " " + category + " " + url).lower()
    niche_map = [
        ("Tecnologia & TI",        ["tech", "tecnologia", "software", "developer", "dev", "programação",
                                     "código", "python", "javascript", "linux", "hacking", "cybersecurity",
                                     "cibersegurança", "segurança", "hardware", "esp32", "arduino", "iot"]),
        ("Marketing Digital",       ["marketing", "growth", "seo", "ads", "vendas", "funil", "copywriting",
                                     "tráfego", "leads", "conversão"]),
        ("Finanças & Investimentos", ["finanças", "investimento", "bolsa", "cripto", "bitcoin", "renda",
                                      "finance", "money", "trading", "forex"]),
        ("Educação & Cursos",        ["educação", "curso", "ensino", "professor", "aprendizado", "aula",
                                      "tutorial", "coach", "mentor", "education"]),
        ("Fitness & Saúde",          ["fitness", "academia", "treino", "saúde", "nutrição", "dieta",
                                      "workout", "gym", "health", "wellness"]),
        ("Lifestyle & Moda",         ["lifestyle", "moda", "fashion", "estilo", "look", "beauty", "beleza"]),
        ("Gastronomia",              ["food", "receita", "cozinha", "gastronomia", "chef", "culinária"]),
        ("Viagem & Turismo",         ["viagem", "travel", "turismo", "aventura", "mochileiro"]),
        ("Games & E-sports",         ["games", "gaming", "gamer", "esports", "streamer", "twitch",
                                      "playstation", "xbox", "nintendo"]),
        ("Arte & Design",            ["arte", "design", "ilustração", "criativo", "art", "graphic"]),
        ("Música",                   ["música", "music", "cantor", "banda", "dj", "produtor musical"]),
        ("Negócios & Empreendedorismo", ["negócio", "empreendedor", "startup", "ceo", "founder",
                                         "entrepreneur", "business"]),
        ("Humor & Entretenimento",   ["humor", "comédia", "entretenimento", "memes", "entertainment"]),
        ("Política & Sociedade",     ["política", "society", "direito", "law", "jornalismo", "news"]),
    ]
    found = []
    for name, keywords in niche_map:
        if any(kw in bio_lower for kw in keywords):
            found.append(name)
    return found[:4]  # máximo 4 nichos


def _get_account_tier(followers: int) -> str:
    if followers < 1_000: return "Nano"
    if followers < 10_000: return "Micro"
    if followers < 100_000: return "Mid-tier"
    if followers < 1_000_000: return "Macro"
    return "Mega"

def detect_anomalies(profile: Dict[str, Any]) -> list:
    anomalies = []
    followers  = profile.get("followers", 0)
    following  = profile.get("following", 0)
    posts      = profile.get("posts_count", 0)
    engagement = profile.get("engagement_rate", 0.0)
    verified   = profile.get("is_verified", False)
    bio        = profile.get("bio", "") or ""
    ratio      = followers / max(following, 1)
    fpp        = followers / max(posts, 1)      # seguidores por post

    # ── 1. Crescimento orgânico x volume de conteúdo ─────────────
    if posts >= 80 and followers < 10_000:
        if fpp < 12:
            anomalies.append({
                "type": "warning",
                "message": (
                    f"Baixo crescimento orgânico: {fpp:.0f} seguidores/post "
                    f"({followers:,} seguidores, {posts} publicações). "
                    "Pode indicar compra de seguidores ou queda acentuada de base — "
                    "contas autênticas com esse volume de conteúdo costumam ter >20 seg/post."
                )
            })
        elif fpp < 20:
            anomalies.append({
                "type": "info",
                "message": (
                    f"Eficiência de crescimento abaixo da média: {fpp:.0f} seguidores/post. "
                    "Pode ser nicho muito específico ou conteúdo com alcance limitado."
                )
            })

    # ── 2. Muitos seguidores, poucos posts ────────────────────────
    if followers > 10_000 and posts < 15:
        anomalies.append({
            "type": "warning",
            "message": (
                f"Alto número de seguidores ({followers:,}) com muito poucos posts ({posts}) — "
                "forte indicador de compra de seguidores ou conta migrada."
            )
        })

    # ── 3. Estratégia follow/unfollow ─────────────────────────────
    if following > 5_000:
        anomalies.append({
            "type": "warning",
            "message": (
                f"Seguindo {following:,} contas — estratégia agressiva de follow/unfollow. "
                "Muitas contas que compram seguidores usam bots de follow."
            )
        })
    elif following >= 400 and ratio < 5 and followers < 15_000:
        anomalies.append({
            "type": "info",
            "message": (
                f"Seguindo {following:,} contas com razão seg/seg de {ratio:.1f}x — "
                "possível uso de follow/unfollow para ganhar seguidores artificialmente."
            )
        })

    # ── 4. Razão seguidores/seguindo muito baixa ──────────────────
    if ratio < 0.1 and followers > 1_000:
        anomalies.append({
            "type": "warning",
            "message": (
                f"Razão seguidores/seguindo crítica ({ratio:.2f}x): {followers:,} / {following:,}. "
                "Perfil com mais pessoas seguidas do que seguidores — padrão suspeito."
            )
        })

    # ── 5. Engajamento estimado abaixo do esperado ────────────────
    if followers >= 1_000 and posts >= 30:
        # Piso esperado por faixa (benchmarks de mercado)
        if followers < 10_000:
            expected_min = 3.5
        elif followers < 100_000:
            expected_min = 2.0
        else:
            expected_min = 1.0
        if engagement < expected_min:
            anomalies.append({
                "type": "warning",
                "message": (
                    f"Engajamento estimado ({engagement:.1f}%) abaixo do esperado para a faixa "
                    f"({expected_min:.1f}%+). Seguidores inativos ou comprados reduzem a entrega "
                    "pelo algoritmo, derrubando o engajamento real."
                )
            })

    # ── 6. Sem bio com muitos seguidores ─────────────────────────
    if not bio.strip() and followers > 5_000:
        anomalies.append({
            "type": "info",
            "message": "Perfil sem biografia com volume alto de seguidores — incomum para conta legítima."
        })

    # ── 7. Conta privada com muitos seguidores ────────────────────
    if profile.get("is_private") and followers > 50_000:
        anomalies.append({
            "type": "info",
            "message": "Conta privada com alto número de seguidores — verifique autenticidade."
        })

    # ── 8. Sinais positivos ───────────────────────────────────────
    if verified:
        anomalies.append({
            "type": "success",
            "message": "Conta verificada pela plataforma — alto indicador de autenticidade."
        })
    if ratio >= 5 and followers >= 500:
        anomalies.append({
            "type": "success",
            "message": f"Boa proporção seguidores/seguindo ({ratio:.1f}x) — padrão típico de conta orgânica."
        })
    if fpp >= 20 and posts >= 50:
        anomalies.append({
            "type": "success",
            "message": f"Crescimento orgânico saudável: {fpp:.0f} seguidores por post publicado."
        })
    if bio.strip() and len(bio) > 30:
        anomalies.append({
            "type": "success",
            "message": "Biografia detalhada presente — sinal positivo de perfil ativo e autêntico."
        })

    # ── 9. Nota sobre estimativas ─────────────────────────────────
    anomalies.append({
        "type": "info",
        "message": (
            "Métricas de engajamento são estimativas baseadas em benchmarks por faixa de seguidores — "
            "a API pública do Instagram não expõe curtidas/comentários individuais."
        )
    })

    return anomalies
