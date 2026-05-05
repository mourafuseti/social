import httpx
from typing import Dict, Any
from config import settings


async def get_youtube_profile(channel_input: str) -> Dict[str, Any]:
    """Busca dados públicos de canal do YouTube.
    Aceita: @handle, ID do canal (UCxxx), ou nome do canal.
    Com API key: dados completos.
    Sem API key: scraping básico.
    """
    channel_input = channel_input.lstrip("@").strip()

    if settings.youtube_api_key:
        result = await _fetch_youtube_api(channel_input)
        if result and not result.get("error"):
            return result

    # Fallback: scraping público
    return await _fetch_youtube_scrape(channel_input)


async def _fetch_youtube_api(channel_input: str) -> Dict[str, Any]:
    """YouTube Data API v3 — gratuita com chave do Google Cloud"""
    api_key = settings.youtube_api_key
    base = "https://www.googleapis.com/youtube/v3"

    async with httpx.AsyncClient(timeout=15) as client:
        # Tenta buscar por handle (@username)
        channel_id = None

        # Primeiro tenta buscar por forUsername
        resp = await client.get(f"{base}/channels", params={
            "part": "snippet,statistics,brandingSettings",
            "forHandle": channel_input,
            "key": api_key,
        })
        if resp.status_code == 200:
            data = resp.json()
            items = data.get("items", [])
            if items:
                return _parse_yt_channel(items[0], channel_input)

        # Tenta por ID direto
        if channel_input.startswith("UC"):
            resp = await client.get(f"{base}/channels", params={
                "part": "snippet,statistics,brandingSettings",
                "id": channel_input,
                "key": api_key,
            })
            if resp.status_code == 200:
                data = resp.json()
                items = data.get("items", [])
                if items:
                    return _parse_yt_channel(items[0], channel_input)

        # Busca por nome
        resp = await client.get(f"{base}/search", params={
            "part": "snippet",
            "q": channel_input,
            "type": "channel",
            "maxResults": 1,
            "key": api_key,
        })
        if resp.status_code == 200:
            data = resp.json()
            items = data.get("items", [])
            if items:
                cid = items[0]["id"]["channelId"]
                resp2 = await client.get(f"{base}/channels", params={
                    "part": "snippet,statistics,brandingSettings",
                    "id": cid,
                    "key": api_key,
                })
                if resp2.status_code == 200:
                    d2 = resp2.json()
                    if d2.get("items"):
                        return _parse_yt_channel(d2["items"][0], channel_input)

    return _empty_youtube(channel_input, "Canal não encontrado via API.")


def _parse_yt_channel(item: dict, username: str) -> Dict[str, Any]:
    snippet = item.get("snippet", {})
    stats = item.get("statistics", {})
    branding = item.get("brandingSettings", {}).get("channel", {})

    channel_id = item.get("id", "")
    subscribers = int(stats.get("subscriberCount", 0))
    views = int(stats.get("viewCount", 0))
    videos = int(stats.get("videoCount", 0))
    hidden_subs = stats.get("hiddenSubscriberCount", False)

    avg_views = round(views / max(videos, 1)) if videos > 0 else 0
    engagement = round((avg_views / max(subscribers, 1)) * 100, 2) if subscribers > 0 else 0.0

    credibility = _calc_yt_credibility(subscribers, videos, views, hidden_subs)

    return {
        "username": snippet.get("customUrl", username).lstrip("@"),
        "display_name": snippet.get("title", ""),
        "bio": snippet.get("description", "")[:500],
        "followers": subscribers,
        "following": 0,
        "posts_count": videos,
        "profile_pic": snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
        "is_verified": False,
        "is_private": False,
        "is_business": True,
        "category": branding.get("defaultTab", ""),
        "external_url": branding.get("unsubscribedTrailer", ""),
        "platform": "youtube",
        "profile_url": f"https://youtube.com/channel/{channel_id}",
        "engagement_rate": engagement,
        "credibility_score": credibility,
        "followers_following_ratio": 0.0,
        "avg_posts_per_month": round(videos / 24, 1),
        "account_tier": _get_yt_tier(subscribers),
        "total_views": views,
        "avg_views_per_video": avg_views,
        "hidden_subscribers": hidden_subs,
        "country": snippet.get("country", ""),
        "channel_id": channel_id,
        "error": None,
    }


async def _fetch_youtube_scrape(channel_input: str) -> Dict[str, Any]:
    """Scraping básico sem API key"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": "pt-BR,pt;q=0.9",
    }
    urls = [
        f"https://www.youtube.com/@{channel_input}/about",
        f"https://www.youtube.com/c/{channel_input}/about",
        f"https://www.youtube.com/{channel_input}/about",
    ]
    import re
    for url in urls:
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    html = resp.text

                    subscribers = 0
                    m = re.search(r'"subscriberCountText":\{"simpleText":"([^"]+)"', html)
                    if m:
                        sub_str = m.group(1)
                        subscribers = _parse_yt_count(sub_str)

                    display_name = ""
                    m = re.search(r'"channelMetadataRenderer":\{"title":"([^"]+)"', html)
                    if m: display_name = m.group(1)

                    bio = ""
                    m = re.search(r'"description":"([^"]{10,}?)"', html)
                    if m: bio = m.group(1).replace("\\n", "\n")[:300]

                    videos = 0
                    m = re.search(r'"videoCountText":\{"runs":\[.*?"text":"(\d[\d,\.]+)"', html)
                    if m: videos = _parse_yt_count(m.group(1))

                    pic = ""
                    m = re.search(r'"avatar":\{"decoratedAvatarViewModel".*?"url":"([^"]+)"', html)
                    if not m:
                        m = re.search(r'"thumbnail":\{"thumbnails":\[.*?"url":"(https://yt3[^"]+)"', html)
                    if m: pic = m.group(1)

                    if display_name or subscribers > 0:
                        credibility = _calc_yt_credibility(subscribers, videos, 0, False)
                        return {
                            "username": channel_input,
                            "display_name": display_name,
                            "bio": bio,
                            "followers": subscribers,
                            "following": 0,
                            "posts_count": videos,
                            "profile_pic": pic,
                            "is_verified": False,
                            "is_private": False,
                            "is_business": True,
                            "category": "",
                            "external_url": "",
                            "platform": "youtube",
                            "profile_url": f"https://youtube.com/@{channel_input}",
                            "engagement_rate": 0.0,
                            "credibility_score": credibility,
                            "followers_following_ratio": 0.0,
                            "avg_posts_per_month": round(videos / 24, 1),
                            "account_tier": _get_yt_tier(subscribers),
                            "total_views": 0,
                            "avg_views_per_video": 0,
                            "hidden_subscribers": False,
                            "country": "",
                            "channel_id": "",
                            "error": None,
                        }
        except Exception:
            continue

    return _empty_youtube(
        channel_input,
        "Canal não encontrado. Configure a YouTube API Key no Admin para resultados melhores."
    )


def _parse_yt_count(s: str) -> int:
    import re
    s = s.strip().upper().replace(",", "").replace(".", "")
    m = re.sub(r"[^\d\.KMB]", "", s)
    try:
        if "B" in m: return int(float(m.replace("B", "")) * 1_000_000_000)
        if "M" in m: return int(float(m.replace("M", "")) * 1_000_000)
        if "K" in m: return int(float(m.replace("K", "")) * 1_000)
        digits = re.sub(r"[^\d]", "", m)
        return int(digits) if digits else 0
    except Exception:
        return 0


def _calc_yt_credibility(subscribers: int, videos: int, views: int, hidden: bool) -> int:
    score = 50
    if subscribers > 1_000_000: score += 20
    elif subscribers > 100_000: score += 15
    elif subscribers > 10_000: score += 10
    elif subscribers > 1_000: score += 5
    if videos > 200: score += 10
    elif videos > 50: score += 5
    elif videos < 5: score -= 20
    if hidden: score -= 5
    if views > 0 and subscribers > 0:
        ratio = views / max(subscribers, 1)
        if ratio > 100: score += 10
        elif ratio > 20: score += 5
    return max(0, min(100, score))


def _get_yt_tier(subs: int) -> str:
    if subs < 1_000: return "Nano"
    if subs < 10_000: return "Micro"
    if subs < 100_000: return "Mid-tier"
    if subs < 1_000_000: return "Macro"
    return "Mega"


def _empty_youtube(username: str, error: str = "") -> Dict[str, Any]:
    return {
        "username": username,
        "display_name": "",
        "bio": "",
        "followers": 0,
        "following": 0,
        "posts_count": 0,
        "profile_pic": "",
        "is_verified": False,
        "is_private": False,
        "is_business": True,
        "category": "",
        "external_url": "",
        "platform": "youtube",
        "profile_url": f"https://youtube.com/@{username}",
        "engagement_rate": 0.0,
        "credibility_score": 0,
        "followers_following_ratio": 0.0,
        "avg_posts_per_month": 0,
        "account_tier": "Nano",
        "total_views": 0,
        "avg_views_per_video": 0,
        "hidden_subscribers": False,
        "country": "",
        "channel_id": "",
        "error": error,
    }


def detect_anomalies(profile: Dict[str, Any]) -> list:
    anomalies = []
    subscribers = profile.get("followers", 0)
    videos = profile.get("posts_count", 0)
    views = profile.get("total_views", 0)
    avg_views = profile.get("avg_views_per_video", 0)
    hidden = profile.get("hidden_subscribers", False)

    if hidden:
        anomalies.append({"type": "info", "message": "Contagem de inscritos oculta pelo canal — comum em canais maiores"})

    if videos > 0 and subscribers > 10000 and avg_views < subscribers * 0.01:
        anomalies.append({"type": "warning", "message": f"Média de visualizações ({avg_views:,}) muito baixa para {subscribers:,} inscritos — possível compra de inscritos"})

    if videos < 5 and subscribers > 10000:
        anomalies.append({"type": "warning", "message": f"Muitos inscritos ({subscribers:,}) com poucos vídeos ({videos}) — canal suspeito"})

    if views > 0 and subscribers > 0:
        ratio = views / max(subscribers, 1)
        if ratio < 5:
            anomalies.append({"type": "warning", "message": f"Visualizações totais muito baixas em relação aos inscritos — engajamento suspeito"})

    if not anomalies:
        anomalies.append({"type": "success", "message": "Nenhuma anomalia detectada. Canal parece legítimo."})

    return anomalies
