# Implantação, Configuração e Operação — Módulo de Pagamentos

## 1. Introdução

Este documento apresenta as orientações de configuração, implantação e operação do módulo de Pagamentos do Sistema de Gestão Integrada de Eventos (SGIE), desenvolvido pela Squad 5.

O objetivo é documentar os requisitos necessários para executar o módulo, as configurações utilizadas pelo projeto, as rotinas operacionais e os cuidados necessários para sua disponibilização em ambientes de desenvolvimento e produção.

O módulo de pagamentos faz parte da aplicação Django do SGIE e depende de outros componentes do sistema, como os módulos de Eventos, Inscrições e Usuários.

## 2. Estrutura e dependências

O módulo está localizado no diretório:

```text
pagamentos/
```

Sua implementação utiliza a estrutura padrão do Django e do Django REST Framework.

Entre os principais arquivos estão:

| Arquivo | Responsabilidade |
|---|---|
| `models.py` | Entidades, relacionamentos e regras de integridade |
| `serializers.py` | Validação e serialização dos dados da API |
| `views.py` | Endpoints e operações HTTP |
| `permissions.py` | Controle de acesso e autorização |
| `services.py` | Regras de negócio e processamento financeiro |
| `urls.py` | Definição das rotas |
| `tests.py` | Testes automatizados, quando organizados nesse arquivo |
| `management/commands/expirar_cobrancas.py` | Comando de expiração de cobranças |

A aplicação também depende das configurações gerais do projeto, especialmente as definições de banco de dados, e-mail, arquivos de mídia e variáveis de ambiente.

## 3. Requisitos do ambiente

A análise do projeto identificou as seguintes tecnologias:

| Tecnologia | Utilização |
|---|---|
| Python | Linguagem de programação |
| Django 6.1.1 | Framework principal |
| Django REST Framework 3.18.1 | Construção da API |
| PostgreSQL | Banco de dados utilizado pelo projeto |
| ReportLab | Geração de documentos PDF |
| openpyxl | Geração de relatórios XLSX |
| Gunicorn | Servidor WSGI utilizado na implantação, conforme configuração do projeto |

As versões de ReportLab e openpyxl devem ser confirmadas no arquivo de dependências atualizado.

## 4. Instalação e preparação do ambiente

As instruções abaixo consideram um ambiente Windows com PowerShell.

### 4.1. Acessar o projeto

```powershell
cd C:\Users\arthu\Documents\Github\apiSGIE
```

### 4.2. Ativar o ambiente virtual

Caso o ambiente virtual já esteja criado:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4.3. Instalar as dependências

```powershell
py -m pip install -r requirements.txt
```

Caso as dependências utilizadas para PDF e XLSX ainda não estejam no arquivo de requisitos, é necessário adicioná-las e registrar suas versões antes de preparar uma instalação reproduzível.

### 4.4. Conferir as dependências

```powershell
py -m pip show Django djangorestframework reportlab openpyxl
```

O comando permite verificar se os pacotes estão instalados e identificar suas versões.

## 5. Configurações da aplicação

As configurações gerais do projeto estão em:

```text
core/settings.py
```

O módulo de pagamentos depende de configurações relacionadas a banco de dados, variáveis de ambiente, e-mail e armazenamento de arquivos.

### 5.1. Segredo do webhook

O projeto utiliza a variável:

```text
WEBHOOK_SECRET
```

A configuração identificada é:

```python
WEBHOOK_SECRET = os.environ.get('WEBHOOK_SECRET', '')
```

O valor deve ser configurado no ambiente de execução.

O segredo não deve ser armazenado diretamente no repositório nem compartilhado publicamente.

Sem essa configuração, o endpoint de webhook retorna HTTP 503.

### 5.2. Configuração de e-mail

O projeto utiliza:

```python
DEFAULT_FROM_EMAIL = 'sgie@universidade.edu.br'
```

O backend de e-mail é selecionado pela variável:

```text
DJANGO_EMAIL_BACKEND
```

A configuração efetiva deve ser conferida no ambiente utilizado.

É necessário validar:
- Backend de envio;
- Credenciais, quando aplicáveis;
- Endereço de remetente;
- Entrega das mensagens;
- Tratamento de falhas.

A disponibilidade de envio por e-mail não garante, por si só, a entrega efetiva das notificações.

### 5.3. Armazenamento de arquivos

As configurações identificadas são:

```python
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
```

Os certificados são armazenados no diretório:

```text
media/certificados/
```

O ambiente de produção deve garantir armazenamento persistente, cópias de segurança e controle adequado de acesso aos arquivos.

## 6. Banco de dados e migrações

O módulo utiliza o banco de dados configurado pelo projeto SGIE.

Após obter o código e instalar as dependências, as migrações devem ser verificadas.

### 6.1. Verificar migrações pendentes

```powershell
py manage.py showmigrations pagamentos
```

### 6.2. Aplicar migrações

```powershell
py manage.py migrate
```

### 6.3. Conferir a consistência das migrações

```powershell
py manage.py makemigrations --check --dry-run
```

Esse comando verifica se existem alterações nos modelos que ainda não foram convertidas em migrações.

**Atenção:** em produção, a aplicação das migrações deve seguir o processo de implantação do projeto, com backup e planejamento de reversão quando necessário.

## 7. Execução da aplicação

Para executar o projeto em ambiente de desenvolvimento:

```powershell
py manage.py runserver
```

A API de pagamentos será disponibilizada por meio das rotas registradas no arquivo `pagamentos/urls.py` e incluídas na configuração principal de URLs.

O prefixo global deve ser confirmado no arquivo de rotas do projeto antes de divulgar os endereços completos dos endpoints.

## 8. Rotina de expiração de cobranças

O módulo possui o comando de gerenciamento:

```powershell
py manage.py expirar_cobrancas
```

Sua finalidade é localizar cobranças pendentes vencidas e atualizar seus estados conforme as regras de expiração.

### 8.1. Execução manual

No diretório raiz do projeto:

```powershell
py manage.py expirar_cobrancas
```

### 8.2. Arquivo de execução no Windows

Foi criado o arquivo:

```text
executar_expiracao_pagamentos.bat
```

Seu conteúdo é:

```bat
@echo off
cd /d "%~dp0"

py manage.py expirar_cobrancas
```

O arquivo permite executar o comando a partir do diretório em que está localizado.

### 8.3. Agendamento automático

Para que a expiração ocorra periodicamente no Windows, recomenda-se configurar o Agendador de Tarefas.

Uma configuração sugerida é:

- Programa: caminho do arquivo `executar_expiracao_pagamentos.bat`;
- Frequência: a cada cinco minutos;
- Diretório de trabalho: diretório raiz do projeto;
- Conta de execução: usuário com as permissões necessárias;
- Condições: ambiente disponível e banco de dados acessível.

O intervalo de cinco minutos é uma configuração operacional sugerida, não uma garantia de execução.

A rotina automática só deve ser considerada operacional após a criação e validação da tarefa no ambiente de execução.

### 8.4. Ambientes diferentes

Em ambientes Linux ou contêineres, o comando pode ser executado por mecanismos equivalentes, como cron ou agendadores de tarefas da infraestrutura.

A implementação do comando permanece a mesma; o mecanismo de agendamento depende do ambiente de implantação.

## 9. Geração e armazenamento de certificados

A geração de certificados utiliza ReportLab para produzir arquivos PDF.

O processo depende de:
- Certificado associado a uma inscrição;
- Autorização administrativa;
- Certificado marcado como disponível;
- Dependência ReportLab instalada;
- Diretório de mídia configurado e gravável.

O download é realizado por meio da view responsável pela disponibilização do arquivo.

Em produção, o armazenamento deve ser persistente e protegido contra acesso indevido.

## 10. Exportação de relatórios

O módulo oferece exportação de relatórios financeiros nos formatos:

- JSON;
- CSV;
- XLSX.

A exportação XLSX depende da biblioteca openpyxl.

A exportação deve ser realizada por usuários autorizados para o evento correspondente.

Antes da implantação, recomenda-se validar:
- Disponibilidade das dependências;
- Geração de arquivos válidos;
- Codificação dos arquivos CSV;
- Integridade dos valores exportados;
- Permissões de acesso aos relatórios.

## 11. Integração com gateway de pagamento

O serviço de pagamentos utiliza uma abstração de gateway por meio da interface `GatewayPagamento`.

Na implementação analisada, existe o `GatewaySimulado`, utilizado para representar respostas de processamento em ambiente de desenvolvimento e testes.

Esse gateway não realiza transações financeiras reais.

Para produção, será necessário integrar um provedor financeiro efetivo e validar:
- Credenciais;
- Endpoints;
- Ambiente de homologação;
- Ambiente de produção;
- Processamento de pagamentos;
- Consulta de transações;
- Recebimento de notificações;
- Processamento de estornos;
- Tratamento de erros e indisponibilidade.

A troca do gateway simulado por um provedor real deve preservar as regras de negócio e os contratos utilizados pelos serviços.

## 12. Monitoramento e operação

A operação do módulo deve acompanhar os principais processos financeiros e suas possíveis falhas.

Recomenda-se monitorar:

| Processo | O que acompanhar |
|---|---|
| Geração de cobranças | Falhas, duplicidades e cobranças pendentes |
| Expiração | Execução do comando e quantidade de registros expirados |
| Pagamentos | Transações pendentes, aprovadas e recusadas |
| Webhook | Requisições inválidas, falhas e notificações repetidas |
| Reembolsos | Solicitações, aprovações e registros em PROCESSANDO |
| Certificados | Falhas de geração e armazenamento |
| Relatórios | Erros de exportação e inconsistências |
| Notificações | Falhas de envio e mensagens não entregues |

Reembolsos que permaneçam em `PROCESSANDO` precisam de acompanhamento e reconciliação com o gateway.

Os registros de log não devem expor credenciais, segredos ou dados sensíveis de pagamento.

## 13. Preparação para produção

Antes de disponibilizar o módulo em produção, devem ser verificados os seguintes itens:

- [ ] Dependências do projeto instaladas e registradas;
- [ ] Migrações aplicadas;
- [ ] Banco de dados configurado e acessível;
- [ ] `WEBHOOK_SECRET` configurado;
- [ ] Backend de e-mail configurado;
- [ ] Diretório de mídia persistente;
- [ ] Permissões de arquivos verificadas;
- [ ] HTTPS habilitado;
- [ ] Gateway real integrado e testado;
- [ ] Webhook configurado no provedor;
- [ ] Rotina de expiração agendada;
- [ ] Relatórios JSON, CSV e XLSX testados;
- [ ] Geração e download de certificados testados;
- [ ] Testes de autorização executados;
- [ ] Rotina de backup definida;
- [ ] Monitoramento de erros e transações configurado;
- [ ] Pontos técnicos pendentes resolvidos ou formalmente documentados.

## 14. Considerações finais

A implantação do módulo de pagamentos depende não apenas do código da aplicação, mas também da configuração correta do banco de dados, das dependências, dos serviços externos e das rotinas operacionais.

O comando de expiração, a geração de certificados e a exportação de relatórios são funcionalidades que exigem atenção específica durante a preparação do ambiente.

A utilização do gateway simulado deve permanecer restrita a desenvolvimento e testes até que uma integração financeira real seja implementada e validada.

A disponibilização em produção deve ocorrer somente após a confirmação das configurações, dos mecanismos de segurança e dos testes necessários.