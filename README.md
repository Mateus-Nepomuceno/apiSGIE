# Docker (desenvolvimento)

Requer Docker Engine com suporte a BuildKit. Para criar a imagem e iniciar a API:

```bash
docker build -t sgie .
docker run --rm -p 8000:8000 -e DJANGO_DEBUG=1 sgie
```

A aplicação fica disponível em `http://localhost:8000`. O contêiner aplica as migrações ao iniciar e usa o SQLite incluído no projeto; os dados do banco são descartados ao remover o contêiner. Para persistir dados, monte um volume em `/app` ou configure um banco externo antes de uso prolongado.
