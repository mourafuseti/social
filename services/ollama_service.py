import httpx
import json
import logging
from config import settings

logger = logging.getLogger(__name__)

async def _call_ollama(prompt: str, model: str, timeout: int = 240) -> str | None:
    """Chama Ollama e retorna o texto gerado, ou None em caso de falha."""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            payload = {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.7,
                    "num_predict": 700,
                }
            }
            resp = await client.post(f"{settings.ollama_url}/api/generate", json=payload)
            if resp.status_code == 200:
                text = resp.json().get("response", "").strip()
                if text:
                    return text.encode("utf-8", errors="replace").decode("utf-8", errors="replace")
    except httpx.TimeoutException:
        logger.warning("Ollama timeout com modelo %s (%ds)", model, timeout)
    except Exception as e:
        logger.warning("Ollama erro: %s", e)
    return None


async def generate_analysis_report(profile_data: dict, platform: str, anomalies: list) -> str:
    """Gera relatório de análise com Ollama. Tenta modelo principal, depois fallback menor."""
    username          = profile_data.get("username", "")
    followers         = profile_data.get("followers", 0)
    following         = profile_data.get("following", 0)
    posts             = profile_data.get("posts_count", 0)
    bio               = profile_data.get("bio", "Sem bio") or "Sem bio"
    verified          = profile_data.get("is_verified", False)
    engagement        = profile_data.get("engagement_rate", 0)
    fpp               = round(profile_data.get("followers_per_post", followers / max(posts, 1)), 1)
    ratio             = round(profile_data.get("followers_following_ratio", followers / max(following, 1)), 2)
    tier              = profile_data.get("account_tier", "Nano")
    credibility_score = profile_data.get("credibility_score", 0)
    location          = profile_data.get("location", "") or ""
    monthly_reach     = profile_data.get("estimated_monthly_reach", 0)
    monthly_imp       = profile_data.get("estimated_monthly_impressions", 0)
    anomaly_texts     = [a["message"] for a in anomalies if a["type"] == "warning"]

    prompt = f"""Você é um especialista sênior em análise de redes sociais, OSINT e detecção de fraudes digitais.
Analise o perfil de {platform.upper()} abaixo e gere um relatório investigativo profissional em português brasileiro.

DADOS DO PERFIL:
- Usuário: @{username}
- Plataforma: {platform.upper()}
- Seguidores: {followers:,}
- Seguindo: {following:,}
- Posts/Vídeos: {posts:,}
- Bio: {bio}
- Verificado: {"Sim" if verified else "Não"}
- Score de credibilidade: {credibility_score}/100
- Tier: {tier}
- Taxa de engajamento estimada: {engagement:.2f}%
- Razão seguidores/seguindo: {ratio}x
- Seguidores por post publicado: {fpp}
- Alcance mensal estimado: {monthly_reach:,}
- Impressões mensais estimadas: {monthly_imp:,}
{f"- Localização: {location}" if location else ""}
- Alertas detectados: {"; ".join(anomaly_texts) if anomaly_texts else "Nenhum"}

Gere um relatório estruturado com:
1. **Resumo do Perfil** — visão geral com contexto do nicho e localização
2. **Análise de Credibilidade** — avalie autenticidade (score {credibility_score}/100)
3. **Análise de Crescimento** — {fpp} seguidores/post: normal para o nicho?
4. **Probabilidade de Seguidores Comprados** — estime Baixa/Média/Alta com justificativa
5. **Engajamento e Alcance** — {engagement:.1f}% e alcance mensal de ~{monthly_reach:,}
6. **Presença Digital** — impacto, nicho e relevância
7. **Conclusão** — confiar, investigar ou desconfiar

Use dados concretos. Máximo 420 palavras. Seja direto e objetivo."""

    # Tenta modelo configurado (até 240s)
    result = await _call_ollama(prompt, settings.ollama_model, timeout=240)
    if result:
        return result

    # Fallback: tenta modelo menor para resposta mais rápida
    fallback_models = ["llama3.2:1b", "tinyllama:latest", "phi3:mini"]
    for fallback in fallback_models:
        result = await _call_ollama(prompt, fallback, timeout=90)
        if result:
            logger.info("Relatório gerado com modelo fallback: %s", fallback)
            return result

    return _fallback_report(profile_data, platform, anomalies)


def _fallback_report(profile_data: dict, platform: str, anomalies: list) -> str:
    username  = profile_data.get("username", "")
    followers = profile_data.get("followers", 0)
    following = profile_data.get("following", 0)
    posts     = profile_data.get("posts_count", 0)
    verified  = profile_data.get("is_verified", False)
    fpp       = round(profile_data.get("followers_per_post", followers / max(posts, 1)), 1)
    ratio     = round(followers / max(following, 1), 2)
    tier      = profile_data.get("account_tier", "Nano")
    credibility_score = profile_data.get("credibility_score", 0)
    monthly_reach = profile_data.get("estimated_monthly_reach", 0)
    monthly_imp   = profile_data.get("estimated_monthly_impressions", 0)
    location  = profile_data.get("location", "") or ""

    credibility = "alta" if credibility_score >= 70 else "moderada" if credibility_score >= 40 else "baixa"

    # Avaliação de risco de seguidores comprados
    if fpp < 12 and posts >= 80:
        fake_risk = "MÉDIO-ALTO"
        fake_text = f"Com apenas {fpp} seguidores por post e {posts} publicações, o crescimento orgânico está abaixo do esperado (benchmark: >20/post), levantando suspeita de aquisição artificial."
    elif fpp < 20 and posts >= 80:
        fake_risk = "MÉDIO"
        fake_text = f"Crescimento de {fpp} seguidores/post está abaixo da média para contas ativas — recomenda-se análise adicional."
    else:
        fake_risk = "BAIXO"
        fake_text = "Não há indícios claros de seguidores comprados nos dados disponíveis."

    warning_items = [a["message"] for a in anomalies if a["type"] == "warning"]
    warnings_text = "\n".join(f"- {m}" for m in warning_items) if warning_items else "- Nenhuma anomalia significativa."

    return f"""## Relatório de Análise OSINT — @{username} ({platform.upper()})

**1. Resumo do Perfil**
Perfil @{username} ({tier} Influencer) com {followers:,} seguidores e {posts:,} publicações.
{f"Localização registrada: {location}. " if location else ""}{"Conta verificada." if verified else "Conta não verificada."}
Score de credibilidade: **{credibility_score}/100** ({credibility.upper()}).

**2. Análise de Credibilidade**
Razão seguidores/seguindo: **{ratio:.2f}x** {"— padrão saudável." if ratio > 3 else "— merece atenção."}
{"Conta verificada pela plataforma, o que eleva a credibilidade." if verified else "Conta sem verificação oficial."}

**3. Análise de Crescimento**
Eficiência de crescimento: **{fpp} seguidores por post** publicado.
{"Crescimento abaixo do benchmark de mercado (>20 seg/post para contas ativas)." if fpp < 20 else "Crescimento dentro do esperado para o nicho."}

**4. Probabilidade de Seguidores Comprados**
Risco estimado: **{fake_risk}**
{fake_text}

**5. Engajamento e Alcance**
Taxa de engajamento estimada: **{profile_data.get("engagement_rate", 0):.1f}%**
Alcance mensal estimado: ~**{monthly_reach:,}** usuários únicos
Impressões mensais estimadas: ~**{monthly_imp:,}** visualizações

**6. Pontos de Atenção**
{warnings_text}

**7. Conclusão**
{"Perfil com indicadores mistos — crescimento orgânico baixo sugere investigação adicional antes de parcerias." if fpp < 20 else f"Perfil aparenta ser legítimo com credibilidade {credibility}."}

---
*Análise gerada automaticamente pelo OSINT Social Analyzer · Dados públicos · IA offline*"""


async def check_ollama_status() -> dict:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{settings.ollama_url}/api/tags")
            if resp.status_code == 200:
                models = resp.json().get("models", [])
                return {"online": True, "models": [m["name"] for m in models]}
    except Exception:
        pass
    return {"online": False, "models": []}
