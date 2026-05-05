# SocialOSINT

Plataforma profissional de análise OSINT para redes sociais, com inteligência artificial local (Ollama), detecção de seguidores falsos, score de credibilidade e relatórios investigativos — tudo rodando no seu servidor, sem enviar dados a terceiros.

![Python](https://img.shields.io/badge/Python-3.11+-blue?style=flat-square&logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-green?style=flat-square&logo=fastapi)
![Ollama](https://img.shields.io/badge/IA-Ollama%20Local-purple?style=flat-square)
![LGPD](https://img.shields.io/badge/Conformidade-LGPD-orange?style=flat-square)

---

## Funcionalidades

### Análise de Perfis
- **4 plataformas:** Instagram, Twitter/X, YouTube, TikTok
- Score de credibilidade de 0 a 100
- Detecção de seguidores comprados (algoritmo multi-indicador)
- Taxa de engajamento estimada por benchmarks da indústria
- Seguidores por post (indicador de crescimento orgânico)
- Risco de seguidores falsos (Baixo / Médio / Alto)
- Estimativa de alcance e impressões mensais
- Detecção de nicho e idioma da audiência
- Relatório investigativo gerado por IA local (Ollama)

### Painel Admin
- Gerenciamento completo de clientes (criar / editar / desativar / excluir)
- Gestão de planos e créditos
- Histórico de pagamentos PIX (Mercado Pago)
- Configurações: Ollama, Instagram Session ID, YouTube API Key, Twitter Bearer Token

### Pagamentos
- Integração com Mercado Pago PIX e PIX Direto
- Webhook automático para aprovação e crédito na conta

### Segurança e Conformidade
- Cadastro com CPF validado (algoritmo oficial dos dígitos verificadores)
- Aceite de Termos de Uso com base legal LGPD (Lei 13.709/2018)
- Autenticação JWT via cookie seguro
- Senhas com bcrypt

---

## Stack Técnica

| Camada | Tecnologia |
|--------|-----------|
| Backend | FastAPI + Python 3.11+ |
| Banco de dados | SQLite (aiosqlite + SQLAlchemy async) |
| IA | Ollama local (llama3.2, phi3, tinyllama...) |
| Frontend | Jinja2 + Tailwind CSS + Alpine.js + Chart.js |
| Pagamentos | Mercado Pago SDK (PIX) |
| Instagram | Instaloader + scraping HTTP |
| YouTube | YouTube Data API v3 + scraping |
| TikTok | API não documentada + extração de JSON do HTML |
| Twitter | Tweepy (Bearer Token) + scraping |

---

## Instalação

### Pré-requisitos
- Python 3.11+
- [Ollama](https://ollama.com) instalado e rodando localmente
- (Opcional) Conta no Mercado Pago para pagamentos PIX

### 1. Clone o repositório

```bash
git clone https://github.com/mourafuseti/social.git
cd social
```

### 2. Configure as variáveis de ambiente

```bash
cp .env.example .env
nano .env
```

Edite o `.env` com suas configurações:

```env
SECRET_KEY=uma-chave-secreta-longa-e-aleatoria
DATABASE_URL=sqlite+aiosqlite:///./social_osint.db
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:latest

# Mercado Pago (para pagamentos PIX)
MERCADOPAGO_ACCESS_TOKEN=APP_USR-...
MERCADOPAGO_PUBLIC_KEY=APP_USR-...
APP_URL=https://seudominio.com

# Opcional — melhora qualidade das análises
TWITTER_BEARER_TOKEN=
INSTAGRAM_SESSION_ID=
YOUTUBE_API_KEY=
```

### 3. Inicie o servidor

```bash
chmod +x start.sh
./start.sh
```

O script cria automaticamente o ambiente virtual, instala as dependências e inicia o servidor em `http://0.0.0.0:8000`.

### 4. Primeiro acesso

- Acesse `http://localhost:8000/register`
- **O primeiro usuário cadastrado vira administrador automaticamente**
- Acesse o painel admin em `http://localhost:8000/admin`

---

## Configuração do Ollama

### Instalar Ollama
```bash
curl -fsSL https://ollama.com/install.sh | sh
```

### Baixar um modelo (recomendado)
```bash
ollama pull llama3.2:latest   # Melhor qualidade (~2GB)
ollama pull llama3.2:1b       # Mais rápido (~700MB)
ollama pull tinyllama          # Ultra rápido (~600MB)
```

### Configurar no painel admin
Acesse `Admin → Configurações → Inteligência Artificial` e selecione o modelo instalado.

---

## Configuração do Instagram

Para análises completas do Instagram (fotos de perfil, dados reais), é necessário um Session ID:

1. Faça login em [instagram.com](https://instagram.com) no Firefox
2. Pressione `F12` → aba **Armazenamento** → **Cookies** → `instagram.com`
3. Copie o valor do cookie `sessionid`
4. Cole em `Admin → Configurações → Instagram Session ID`

> Use uma conta secundária de preferência.

---

## Estrutura do Projeto

```
social/
├── main.py                  # App FastAPI + inicialização
├── config.py                # Configurações (Pydantic Settings)
├── database.py              # Engine SQLAlchemy + init_db
├── models.py                # Modelos SQLAlchemy (User, Plan, Analysis, Payment)
├── schemas.py               # Schemas Pydantic
├── auth.py                  # JWT, hash de senha, guards
├── routers/
│   ├── auth.py              # Login, registro, logout
│   ├── admin.py             # Painel admin completo
│   ├── analysis.py          # Endpoint de análise OSINT
│   ├── dashboard.py         # Dashboard do cliente
│   └── payment.py           # PIX / Mercado Pago
├── services/
│   ├── instagram_service.py # Scraping Instagram
│   ├── twitter_service.py   # API Twitter/X
│   ├── youtube_service.py   # YouTube Data API + scraping
│   ├── tiktok_service.py    # TikTok scraping
│   ├── ollama_service.py    # Geração de relatório IA
│   └── mercadopago_service.py # Pagamentos PIX
├── templates/               # Jinja2 HTML
│   ├── admin/               # Painel administrativo
│   ├── base.html            # Layout cliente
│   ├── analyze.html         # Página de análise
│   ├── login.html           # Login
│   └── register.html        # Cadastro com CPF + Termos
├── .env.example             # Exemplo de variáveis de ambiente
├── .gitignore               # Exclui .env, .db, venv
└── start.sh                 # Script de inicialização
```

---

## Conformidade Legal

Este sistema analisa **exclusivamente dados públicos** de perfis de redes sociais, conforme:

- **LGPD** (Lei 13.709/2018) — Art. 7º, IX (Legítimo Interesse) e Art. 13 (dados públicos)
- **Marco Civil da Internet** (Lei 12.965/2014) — Art. 15 (retenção de logs)
- **CF/88** — respeito aos direitos fundamentais de privacidade

O uso para stalking, assédio ou qualquer finalidade ilegal é **expressamente proibido** pelos Termos de Uso da plataforma.

---

## Licença

MIT — veja [LICENSE](LICENSE) para detalhes.

---

Feito com Python + FastAPI + Ollama
