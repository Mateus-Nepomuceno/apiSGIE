#!/usr/bin/env bash

set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput

python manage.py shell <<'PY'
import os

from submissao.models import Area

areas_iniciais = os.environ.get('AREAS_INICIAIS', '').strip()
if areas_iniciais:
    for registro in areas_iniciais.split('|'):
        nome, separador, descricao = registro.partition('::')
        nome = nome.strip()
        if not separador or not nome:
            raise ValueError(f'Registro de área inválido em AREAS_INICIAIS: {registro!r}')

        Area.objects.get_or_create(
            nome=nome,
            defaults={'descricao': descricao.strip()},
        )
PY

if [[ -n "${SUPERUSER_EMAIL:-}" ]]; then
    python manage.py shell <<'PY'
import os
from django.contrib.auth import get_user_model

User = get_user_model()
email = os.environ['SUPERUSER_EMAIL']
password = os.environ.get('SUPERUSER_PASSWORD')
cpf = os.environ.get('SUPERUSER_CPF')
nome_completo = os.environ.get('SUPERUSER_FULL_NAME', 'Administrador SGIE')
data_nascimento = os.environ.get('SUPERUSER_BIRTH_DATE', '1990-01-01')
telefone = os.environ.get('SUPERUSER_PHONE', '00000000000')

if not password:
    raise RuntimeError('SUPERUSER_PASSWORD é obrigatório quando SUPERUSER_EMAIL está definido')
if not cpf:
    raise RuntimeError('SUPERUSER_CPF é obrigatório quando SUPERUSER_EMAIL está definido')

if not User.objects.filter(email=email).exists():
    User.objects.create_superuser(
        email=email,
        cpf=cpf,
        nome_completo=nome_completo,
        data_nascimento=data_nascimento,
        telefone=telefone,
        password=password,
    )
    print('Superuser criado com sucesso!')
else:
    print('Superuser já existe.')
PY
fi

exec gunicorn core.wsgi:application --bind "0.0.0.0:${PORT:-8000}"
