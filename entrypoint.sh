#!/usr/bin/env bash

set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput

if [[ -n "${SUPERUSER_NAME:-}" ]]; then
    python manage.py shell <<'PY'
import os
from django.contrib.auth import get_user_model

User = get_user_model()
username = os.environ['SUPERUSER_NAME']
email = os.environ.get('SUPERUSER_EMAIL', '')
password = os.environ.get('SUPERUSER_PASSWORD')

if not password:
    raise RuntimeError('SUPERUSER_PASSWORD é obrigatório quando SUPERUSER_NAME está definido')

if not User.objects.filter(username=username).exists():
    User.objects.create_superuser(username, email, password)
    print('Superuser criado com sucesso!')
else:
    print('Superuser já existe.')
PY
fi

exec python manage.py runserver "0.0.0.0:${PORT:-8000}"
