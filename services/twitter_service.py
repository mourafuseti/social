import httpx
import re
from typing import Dict, Any
from config import settings

async def get_twitter_profile(username: str) -> Dict[str, Any]:
    username = username.lstrip("@")

    if settings.twitter_bearer_token:
        try:
            result = await _get_twitter_api(username)
            if result and not result.get("error"):
                return result
        except Exception:
            pass

    try:
        result = await _get_nitter_profile(username)
        if result and not result.get("error"):
            return result
    except Exception:
        pass

    try:
        result = await _get_twitter_syndication(username)
        if result and not result.get("error"):
            return result
    except Exception:
        pass

    return _empty_twitter_profile(username, "Perfil não encontrado ou protegido.")


async def _get_twitter_api(username: str) -> Dict[str, Any]:
    url = f"https://api.twitter.com/2/users/by/username/{username}"
    params = {
        "user.fields": "description,public_metrics,profile_image_url,verified,created_at,location,url,entities"
    }
    headers = {"Authorization": f"Bearer {settings.twitter_bearer_token}"}
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url, headers=headers, params=params)
        if resp.status_code == 200:
            data = resp.json().get("data", {})
            metrics = data.get("public_metrics", {})
            followers = metrics.get("followers_count", 0)
            following = metrics.get("following_count", 0)
            posts = metrics.get("tweet_count", 0)
            return _build_profile(
                username=data.get("username", username),
                display_name=data.get("name", ""),
                bio=data.get("description", ""),
                followers=followers, following=following, posts=posts,
                profile_pic=data.get("profile_image_url", "").replace("_normal", "_400x400"),
                is_verified=data.get("verified", False),
                is_private=False,
                location=data.get("location", ""),
                created_at=str(data.get("created_at", "")),
            )
    return _empty_twitter_profile(username)


async def _get_nitter_profile(username: str) -> Dict[str, Any]:
    instances = [
        "https://nitter.privacydev.net",
        "https://nitter.poast.org",
        "https://nitter.1d4.us",
    ]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml",
    }
    for base in instances:
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=10) as client:
                resp = await client.get(f"{base}/{username}", headers=headers)
                if resp.status_code == 200:
                    profile = _parse_nitter_html(resp.text, username)
                    if profile.get("followers", 0) > 0 or profile.get("display_name"):
                        return profile
        except Exception:
            continue
    return _empty_twitter_profile(username)


def _parse_nitter_html(html: str, username: str) -> Dict[str, Any]:
    def extract(pattern, default=""):
        m = re.search(pattern, html)
        return m.group(1).strip() if m else default

    def parse_count(s: str) -> int:
        if not s:
            return 0
        s = s.replace(",", "").replace(".", "").strip()
        try:
            if "K" in s.upper():
                return int(float(s.upper().replace("K", "")) * 1000)
            if "M" in s.upper():
                return int(float(s.upper().replace("M", "")) * 1_000_000)
            return int(s)
        except Exception:
            return 0

    followers = parse_count(extract(r'<span class="profile-stat-num">([^<]+)</span>\s*</div>\s*<span[^>]*>Followers'))
    following = parse_count(extract(r'<span class="profile-stat-num">([^<]+)</span>\s*</div>\s*<span[^>]*>Following'))
    posts     = parse_count(extract(r'<span class="profile-stat-num">([^<]+)</span>\s*</div>\s*<span[^>]*>Tweets'))

    return _build_profile(
        username=username,
        display_name=extract(r'<a class="profile-card-fullname"[^>]*>([^<]+)<'),
        bio=extract(r'<p class="profile-bio"[^>]*>([^<]+)<'),
        followers=followers, following=following, posts=posts,
        profile_pic=extract(r'<a class="profile-card-avatar"[^>]*href="([^"]+)"'),
        is_verified="verified" in html.lower(),
        is_private="protected" in html.lower(),
        location=extract(r'<div class="profile-location"[^>]*>([^<]+)<'),
    )


async def _get_twitter_syndication(username: str) -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
            url = f"https://cdn.syndication.twimg.com/widgets/followbutton/info.json?screen_names={username}"
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                if data and len(data) > 0:
                    u = data[0]
                    return _build_profile(
                        username=u.get("screen_name", username),
                        display_name=u.get("name", ""),
                        bio=u.get("description", ""),
                        followers=u.get("followers_count", 0),
                        following=u.get("friends_count", 0),
                        posts=u.get("statuses_count", 0),
                        profile_pic=u.get("profile_image_url_https", "").replace("_normal", "_400x400"),
                        is_verified=u.get("verified", False),
                        is_private=u.get("protected", False),
                        location=u.get("location", ""),
                    )
    except Exception:
        pass
    return _empty_twitter_profile(username)


def _build_profile(username, display_name, bio, followers, following, posts,
                   profile_pic, is_verified, is_private, location="", created_at="") -> Dict[str, Any]:
    from services.instagram_service import analyze_audience
    engagement  = _estimate_engagement_rate(followers, posts)
    credibility = _calc_credibility_score(followers, following, posts, is_verified, bio or "")
    avg_ppm     = _estimate_posts_per_month(posts)
    monthly_reach, monthly_imp = _estimate_monthly_reach(followers, avg_ppm, engagement)
    return {
        "username": username,
        "display_name": display_name,
        "bio": bio,
        "followers": followers,
        "following": following,
        "posts_count": posts,
        "profile_pic": profile_pic,
        "is_verified": is_verified,
        "is_private": is_private,
        "location": location,
        "created_at": created_at,
        "platform": "twitter",
        "profile_url": f"https://x.com/{username}",
        "engagement_rate": engagement,
        "credibility_score": credibility,
        "followers_following_ratio": round(followers / max(following, 1), 2),
        "followers_per_post": round(followers / max(posts, 1), 1),
        "avg_posts_per_month": avg_ppm,
        "account_tier": _get_account_tier(followers),
        "estimated_monthly_reach": monthly_reach,
        "estimated_monthly_impressions": monthly_imp,
        "audience": analyze_audience(bio or "", location, followers, following),
        "error": None,
    }


def _empty_twitter_profile(username: str, error: str = "") -> Dict[str, Any]:
    return {
        "username": username,
        "display_name": "", "bio": "",
        "followers": 0, "following": 0, "posts_count": 0,
        "profile_pic": "", "is_verified": False, "is_private": False,
        "location": "", "created_at": "",
        "platform": "twitter",
        "profile_url": f"https://x.com/{username}",
        "engagement_rate": 0.0,
        "credibility_score": 0,
        "followers_following_ratio": 0.0,
        "followers_per_post": 0.0,
        "avg_posts_per_month": 0.0,
        "account_tier": "Nano",
        "estimated_monthly_reach": 0,
        "estimated_monthly_impressions": 0,
        "error": error or "Perfil não encontrado.",
    }


# ── Helpers ──────────────────────────────────────────────────────────

def _estimate_engagement_rate(followers: int, posts: int) -> float:
    if followers <= 0 or posts <= 0:
        return 0.0
    if followers < 1_000:       base = 5.0
    elif followers < 10_000:    base = 3.5
    elif followers < 100_000:   base = 2.0
    elif followers < 1_000_000: base = 1.0
    else:                       base = 0.5
    post_factor = min(posts / 500, 1.5)
    return round(base * (0.7 + 0.3 * post_factor), 2)


def _calc_credibility_score(followers, following, posts, verified, bio) -> int:
    score = 50
    ratio = followers / max(following, 1)
    if ratio > 5:    score += 20
    elif ratio > 2:  score += 10
    elif ratio < 0.5: score -= 20
    if posts > 500:  score += 10
    elif posts > 100: score += 5
    elif posts < 10: score -= 15
    if verified:     score += 15
    if bio and len(bio) > 20: score += 5
    if following > 5000: score -= 10
    return max(0, min(100, score))


def _estimate_posts_per_month(posts: int) -> float:
    if posts <= 0: return 0
    return round(posts / 36, 1)   # ~3 anos de atividade média no Twitter


def _estimate_monthly_reach(followers: int, avg_posts_per_month: float, engagement_rate: float) -> tuple:
    if followers <= 0:
        return 0, 0
    if engagement_rate >= 3:   reach_rate = 0.15
    elif engagement_rate >= 1: reach_rate = 0.10
    else:                      reach_rate = 0.07
    monthly_imp   = round(followers * reach_rate * max(avg_posts_per_month, 1))
    monthly_reach = min(round(followers * min(reach_rate * 2.0, 0.60)), followers)
    return monthly_reach, monthly_imp


def _get_account_tier(followers: int) -> str:
    if followers < 1_000:       return "Nano"
    if followers < 10_000:      return "Micro"
    if followers < 100_000:     return "Mid-tier"
    if followers < 1_000_000:   return "Macro"
    return "Mega"


def detect_anomalies(profile: Dict[str, Any]) -> list:
    anomalies = []
    followers  = profile.get("followers", 0)
    following  = profile.get("following", 0)
    posts      = profile.get("posts_count", 0)
    fpp        = profile.get("followers_per_post", followers / max(posts, 1))
    ratio      = profile.get("followers_following_ratio", followers / max(following, 1))

    if posts >= 200 and fpp < 10:
        anomalies.append({"type": "warning", "message": (
            f"Baixo crescimento orgânico: {fpp:.0f} seguidores/tweet "
            f"({followers:,} seguidores, {posts:,} tweets). Pode indicar seguidores comprados."
        )})
    if followers > 10_000 and posts < 20:
        anomalies.append({"type": "warning", "message": (
            f"Muitos seguidores ({followers:,}) com poucos tweets ({posts}) — suspeito de compra."
        )})
    if following > 5_000:
        anomalies.append({"type": "warning", "message": (
            f"Seguindo {following:,} contas — possível estratégia de follow/unfollow ou bot."
        )})
    if ratio < 0.1 and followers > 1_000:
        anomalies.append({"type": "warning", "message": (
            f"Razão seguidores/seguindo crítica ({ratio:.2f}x) — padrão suspeito."
        )})
    if not profile.get("bio") and followers > 10_000:
        anomalies.append({"type": "info", "message": "Sem bio com muitos seguidores — incomum para conta legítima."})

    # Sinais positivos
    if profile.get("is_verified"):
        anomalies.append({"type": "success", "message": "Conta verificada pela plataforma."})
    if ratio >= 5 and followers >= 500:
        anomalies.append({"type": "success", "message": f"Boa proporção seguidores/seguindo ({ratio:.1f}x)."})

    anomalies.append({"type": "info", "message": (
        "Métricas de engajamento são estimativas — a API pública do Twitter/X é limitada sem Bearer Token."
    )})
    return anomalies
