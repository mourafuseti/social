#!/bin/bash
# SocialOSINT - Start script

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Kill any existing instance on port 8000
if fuser 8000/tcp &>/dev/null; then
    echo "[*] Encerrando instância anterior na porta 8000..."
    fuser -k 8000/tcp 2>/dev/null
    sleep 1
fi

# Create venv if not exists
if [ ! -d "venv" ]; then
    echo "[*] Criando ambiente virtual..."
    python3 -m venv venv
fi

# Install dependencies
echo "[*] Instalando dependências..."
./venv/bin/pip install -q -r requirements.txt

# Copy .env if not exists
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo "[!] Arquivo .env criado. Configure suas credenciais antes de continuar."
    fi
fi

echo ""
echo "=================================="
echo "  SocialOSINT - Iniciando..."
echo "  URL: http://0.0.0.0:8000"
echo "  Ollama: http://localhost:11434"
echo "  1º usuário registrado = admin"
echo "=================================="
echo ""
./venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --reload
