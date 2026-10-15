#!/bin/sh
set -e

# Garante que o diretório de dados existe
mkdir -p /app/data

# Executa migrações do banco de dados automaticamente se for o serviço principal
if [ "$1" = "gunicorn" ] || [ "$1" = "python" -a "$2" = "manage.py" -a "$3" = "runserver" ]; then
    echo "[Entrypoint] Aplicando migrações do banco de dados..."
    python manage.py migrate --noinput
    echo "[Entrypoint] Coletando arquivos estáticos..."
    python manage.py collectstatic --noinput --clear || true
fi

exec "$@"
