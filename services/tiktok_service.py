import httpx
import json
import re
from typing import Dict, Any


async def get_tiktok_profile(username: str) -> Dict[str, Any]:
    """Busca dados públicos de perfil do TikTok via scraping"""
    username = username.lstrip("@").strip()

    # Método 1: API pública não documentada do TikTok
    result = await _fetch_tiktok_api(username)
    if result and not result.get("error"):
        return result

    # Método 2: Scraping da página de perfil
    result = await _fetch_tiktok_page(username)
    if result and not result.get("error"):
        return result

    return _empty_tiktok(username, "Perfil não encontrado ou bloqueado pelo TikTok.")


async def _fetch_tiktok_api(username: str) -> Dict[str, Any]:
    """Tenta a API web não documentada do TikTok"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "pt-BR,pt;q=0.9",
        "Referer": "https://www.tiktok.com/",
        "sec-ch-ua": '"Chromium";v="124"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    }
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
            url = f"https://www.tiktok.com/api/user/detail/?uniqueId={username}&aid=1988&app_language=pt-BR"
            resp = await client.get(url, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                user_info = data.get("userInfo", {})
                user = user_info.get("user", {})
                stats = user_info.get("stats", {})
                if user and user.get("uniqueId"):
                    return _parse_tiktok_user(user, stats, username)
    except Exception:
        pass
    return _empty_tiktok(username)


async def _fetch_tiktok_page(username: str) -> Dict[str, Any]:
    """Scraping da página pública do TikTok"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
    }
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
            resp = await client.get(f"https://www.tiktok.com/@{username}", headers=headers)
            if resp.status_code == 200:
                html = resp.text
                return _parse_tiktok_html(html, username)
    except Exception:
        pass
    return _empty_tiktok(username)


def _parse_tiktok_user(user: dict, stats: dict, username: str) -> Dict[str, Any]:
    followers = stats.get("followerCount", 0)
    following = stats.get("followingCount", 0)
    videos = stats.get("videoCount", 0)
    likes = stats.get("heartCount", 0)  # total de likes recebidos

    engagement = round((likes / max(videos, 1) / max(followers, 1)) * 100, 2) if followers > 0 and videos > 0 else 0.0
    credibility = _calc_tiktok_credibility(followers, following, videos, likes)

    return {
        "username": user.get("uniqueId", username),
        "display_name": user.get("nickname", ""),
        "bio": user.get("signature", ""),
        "followers": followers,
        "following": following,
        "posts_count": videos,
        "profile_pic": user.get("avatarLarger") or user.get("avatarMedium", ""),
        "is_verified": user.get("verified", False),
        "is_private": user.get("privateAccount", False),
        "is_business": user.get("commerceUserInfo", {}).get("commerceUser", False),
        "category": "",
        "external_url": "",
        "platform": "tiktok",
        "profile_url": f"https://tiktok.com/@{username}",
        "engagement_rate": engagement,
        "credibility_score": credibility,
        "followers_following_ratio": round(followers / max(following, 1), 2),
        "avg_posts_per_month": round(videos / 24, 1),
        "account_tier": _get_tiktok_tier(followers),
        "total_likes": likes,
        "avg_likes_per_video": round(likes / max(videos, 1)),
        "region": user.get("region", ""),
        "error": None,
    }


def _parse_tiktok_html(html: str, username: str) -> Dict[str, Any]:
    """Extrai dados do JSON embutido no HTML"""
    # TikTok injeta __UNIVERSAL_DATA_FOR_REHYDRATION__ no HTML
    match = re.search(r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', html, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(1))
            # Navega pela estrutura de dados do TikTok
            default = data.get("__DEFAULT_SCOPE__", {})
            detail = default.get("webapp.user-detail", {})
            user_info = detail.get("userInfo", {})
            user = user_info.get("user", {})
            stats = user_info.get("stats", {})
            if user and (user.get("uniqueId") or stats.get("followerCount", 0) > 0):
                return _parse_tiktok_user(user, stats, username)
        except Exception:
            pass

    # Fallback: regex direto no HTML
    def get_num(pattern):
        m = re.search(pattern, html)
        return int(m.group(1).replace(",", "")) if m else 0

    followers = get_num(r'"followerCount":(\d+)')
    following = get_num(r'"followingCount":(\d+)')
    videos = get_num(r'"videoCount":(\d+)')
    likes = get_num(r'"heartCount":(\d+)')

    display_name = ""
    m = re.search(r'"nickname":"([^"]+)"', html)
    if m: display_name = m.group(1)

    bio = ""
    m = re.search(r'"signature":"([^"]*)"', html)
    if m: bio = m.group(1).encode().decode('unicode_escape', errors='replace')

    pic = ""
    m = re.search(r'"avatarLarger":"([^"]+)"', html)
    if m: pic = m.group(1).replace(r"\u002F", "/")

    if followers > 0 or display_name:
        engagement = round((likes / max(videos, 1) / max(followers, 1)) * 100, 2) if followers > 0 and videos > 0 else 0.0
        credibility = _calc_tiktok_credibility(followers, following, videos, likes)
        return {
            "username": username,
            "display_name": display_name,
            "bio": bio,
            "followers": followers,
            "following": following,
            "posts_count": videos,
            "profile_pic": pic,
            "is_verified": '"verified":true' in html,
            "is_private": '"privateAccount":true' in html,
            "is_business": False,
            "category": "",
            "external_url": "",
            "platform": "tiktok",
            "profile_url": f"https://tiktok.com/@{username}",
            "engagement_rate": engagement,
            "credibility_score": credibility,
            "followers_following_ratio": round(followers / max(following, 1), 2),
            "avg_posts_per_month": round(videos / 24, 1),
            "account_tier": _get_tiktok_tier(followers),
            "total_likes": likes,
            "avg_likes_per_video": round(likes / max(videos, 1)) if videos > 0 else 0,
            "region": "",
            "error": None,
        }

    return _empty_tiktok(username)


def _calc_tiktok_credibility(followers: int, following: int, videos: int, likes: int) -> int:
    score = 50
    ratio = followers / max(following, 1)
    if ratio > 10: score += 20
    elif ratio > 3: score += 10
    elif ratio < 0.5: score -= 15

    if videos > 50: score += 10
    elif videos > 10: score += 5
    elif videos < 3: score -= 20

    if likes > 0 and followers > 0:
        avg_like_rate = likes / max(videos, 1) / max(followers, 1) * 100
        if avg_like_rate > 5: score += 10
        elif avg_like_rate > 2: score += 5

    if followers > 1_000_000: score += 5
    if following > 5000: score -= 10

    return max(0, min(100, score))


def _get_tiktok_tier(followers: int) -> str:
    if followers < 1_000: return "Nano"
    if followers < 10_000: return "Micro"
    if followers < 100_000: return "Mid-tier"
    if followers < 1_000_000: return "Macro"
    return "Mega"


def _empty_tiktok(username: str, error: str = "") -> Dict[str, Any]:
    return {
        "username": username, "display_name": "", "bio": "",
        "followers": 0, "following": 0, "posts_count": 0,
        "profile_pic": "", "is_verified": False, "is_private": False,
        "is_business": False, "category": "", "external_url": "",
        "platform": "tiktok",
        "profile_url": f"https://tiktok.com/@{username}",
        "engagement_rate": 0.0, "credibility_score": 0,
        "followers_following_ratio": 0.0, "avg_posts_per_month": 0,
        "account_tier": "Nano", "total_likes": 0, "avg_likes_per_video": 0,
        "region": "", "error": error,
    }


def detect_anomalies(profile: Dict[str, Any]) -> list:
    anomalies = []
    followers = profile.get("followers", 0)
    following = profile.get("following", 0)
    videos = profile.get("posts_count", 0)
    likes = profile.get("total_likes", 0)
    avg_likes = profile.get("avg_likes_per_video", 0)

    if followers > 10000 and videos < 5:
        anomalies.append({"type": "warning", "message": f"Muitos seguidores ({followers:,}) com poucos vídeos ({videos}) — suspeito de compra"})

    if following > 5000:
        anomalies.append({"type": "warning", "message": f"Seguindo {following:,} contas — possível estratégia de follow/unfollow"})

    if followers > 0 and following > 0 and following / max(followers, 1) > 3:
        anomalies.append({"type": "warning", "message": "Razão seguindo/seguidores muito alta — padrão suspeito"})

    if followers > 50000 and avg_likes < 100:
        anomalies.append({"type": "warning", "message": f"Média de likes muito baixa ({avg_likes:,}) para {followers:,} seguidores — engajamento artificial"})

    if profile.get("is_private") and followers > 100000:
        anomalies.append({"type": "info", "message": "Conta privada com muitos seguidores — verifique autenticidade"})

    if not anomalies:
        anomalies.append({"type": "success", "message": "Nenhuma anomalia detectada. Perfil parece legítimo."})

    return anomalies
