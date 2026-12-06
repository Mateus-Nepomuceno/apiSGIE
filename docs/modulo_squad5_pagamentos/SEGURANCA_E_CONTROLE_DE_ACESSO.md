# Segurança e Controle de Acesso — Módulo de Pagamentos

## 1. Introdução

Este documento descreve os mecanismos de segurança e controle de acesso implementados no módulo de pagamentos do Sistema de Gestão Integrada de Eventos (SGIE).

O objetivo é apresentar as regras de autorização, a proteção dos recursos financeiros, a validação das notificações externas e os mecanismos de integridade utilizados para reduzir riscos de acesso indevido e inconsistência dos dados.

A segurança do módulo depende da integração entre autenticação, permissões do Django REST Framework, regras de negócio dos serviços e restrições dos modelos.

## 2. Princípios de segurança

O módulo adota os seguintes princípios:

- **Autenticação:** operações protegidas exigem identificação do usuário.
- **Autorização:** o acesso depende do papel do usuário, de sua relação com o evento ou da propriedade do objeto.
- **Menor privilégio:** cada usuário deve acessar apenas os recursos necessários à sua atuação.
- **Integridade:** alterações financeiras devem respeitar as regras de negócio e os estados permitidos.
- **Rastreabilidade:** operações relevantes mantêm registros de usuários, datas, estados e identificadores de transação.
- **Proteção de integrações:** notificações externas devem ser verificadas antes de produzir alterações no sistema.

## 3. Autenticação

A autenticação dos usuários é responsabilidade do módulo de usuários e autenticação do SGIE.

O módulo de pagamentos utiliza o usuário autenticado disponibilizado pelo Django REST Framework para aplicar suas regras de autorização.

As permissões analisadas utilizam `request.user` e verificam se o usuário está autenticado antes de permitir o acesso às operações protegidas.

A autenticação e a autorização são responsabilidades distintas:

- A autenticação identifica quem está realizando a requisição.
- A autorização determina quais recursos e operações esse usuário pode acessar.

## 4. Controle de acesso por evento

Uma parte das operações do módulo depende da autorização do usuário sobre determinado evento.

A função `usuario_e_organizador_ou_admin(user, evento)` centraliza essa verificação.

São considerados autorizados:

1. Usuários com `is_staff=True`;
2. Usuários com `is_superuser=True`;
3. Usuário identificado como representante do evento;
4. Usuário que possua o papel contextual `Papel.ORGANIZADOR` para o evento.

Essa verificação permite que a autorização administrativa seja contextualizada por evento, em vez de depender exclusivamente de um perfil global.

### 4.1. Operações administrativas

As operações de administração de categorias e lotes utilizam a permissão `IsOrganizadorDoEventoOuAdmin`.

Essa permissão:
- Exige usuário autenticado;
- Permite operações de leitura conforme as regras de acesso definidas;
- Exige autorização de organizador ou administrador para operações de escrita;
- Verifica a relação do objeto com o evento.

### 4.2. Acesso por propriedade do objeto

A permissão `IsDonoDoObjetoOuOrganizador` controla o acesso a objetos associados a inscrições, pagamentos, reembolsos e certificados.

A verificação considera:

- O usuário proprietário da inscrição;
- O usuário proprietário do pagamento, por meio da cobrança e da inscrição;
- O usuário que solicitou o reembolso;
- O organizador ou administrador autorizado para o evento relacionado.

Usuários com `is_staff` ou `is_superuser` também possuem acesso administrativo conforme a implementação da permissão.

### 4.3. Restrição dos conjuntos de consulta

Além das permissões aplicadas aos objetos, as views utilizam consultas filtradas para limitar os registros retornados.

Esse mecanismo é importante porque permissões de objeto, isoladamente, não substituem a filtragem da listagem.

Na `CobrancaViewSet`, por exemplo, a consulta considera o usuário autenticado, os registros de sua propriedade e os eventos sobre os quais possui autorização administrativa.

## 5. Matriz de acesso

A tabela apresenta uma visão conceitual das permissões identificadas no código.

| Recurso ou operação | Participante proprietário | Organizador autorizado | Administrador |
|---|---|---|---|
| Consultar cobranças próprias | Sim | Conforme autorização sobre o evento | Sim |
| Consultar pagamentos próprios | Sim | Conforme autorização sobre o evento | Sim |
| Solicitar reembolso de pagamento próprio | Sim, sujeito às regras de negócio | Não como operação administrativa de outro participante | Conforme regras da operação e da propriedade |
| Consultar reembolsos | Conforme propriedade | Conforme autorização sobre o evento | Sim |
| Aprovar reembolso | Não | Sim | Sim |
| Recusar reembolso | Não | Sim | Sim |
| Criar ou alterar categorias de preço | Não | Sim | Sim |
| Criar ou alterar lotes | Não | Sim | Sim |
| Conceder isenção | Não | Sim | Sim |
| Gerar certificado | Não | Sim | Sim |
| Baixar certificado próprio | Sim, quando disponível | Conforme autorização sobre o evento | Sim |
| Consultar relatório financeiro | Não | Sim | Sim |

**Observação:** a matriz representa as regras gerais identificadas. A autorização efetiva de cada endpoint também depende da implementação da view, da permissão, do queryset e das validações executadas pelo serviço.

## 6. Proteção do webhook

O endpoint de webhook recebe notificações externas relacionadas ao processamento de pagamentos.

Como notificações externas não são realizadas necessariamente por um usuário autenticado do SGIE, a view utiliza `AllowAny` no nível do Django REST Framework.

Essa configuração não significa que o endpoint aceite qualquer notificação sem validação.

A proteção é realizada por meio de um segredo compartilhado configurado no servidor.

### 6.1. Configuração do segredo

A configuração utiliza:

```python
WEBHOOK_SECRET = os.environ.get('WEBHOOK_SECRET', '')
```

O segredo deve ser fornecido pelo ambiente de execução e não deve ser armazenado diretamente no código-fonte.

### 6.2. Validação da requisição

O processamento segue estas etapas:

1. Verifica se `WEBHOOK_SECRET` está configurado.
2. Obtém o segredo enviado na requisição.
3. Compara o segredo recebido com o valor configurado.
4. Utiliza `hmac.compare_digest` para realizar a comparação.
5. Rejeita a requisição se o segredo estiver ausente ou inválido.
6. Valida o corpo da requisição pelo `WebhookPagamentoSerializer`.
7. Encaminha os dados ao serviço de processamento.

### 6.3. Respostas de segurança conhecidas

| Situação | Resposta |
|---|---|
| Segredo não configurado | HTTP 503 — Service Unavailable |
| Segredo inválido | HTTP 403 — Forbidden |

### 6.4. Recomendações adicionais

Para fortalecer a integração, recomenda-se:

- Utilizar HTTPS em todos os ambientes externos;
- Armazenar o segredo em variável de ambiente ou gerenciador de segredos;
- Restringir o acesso ao segredo;
- Definir procedimento de rotação do segredo;
- Registrar falhas de autenticação do webhook;
- Avaliar mecanismos adicionais de validação de origem e proteção contra repetição de notificações.

Essas recomendações não devem ser interpretadas como funcionalidades já implementadas.

## 7. Segurança no processamento de pagamentos

O processamento financeiro é concentrado no serviço `ServicoPagamento`.

Antes de encaminhar uma operação ao gateway, o serviço verifica condições como:

- Existência da cobrança;
- Situação atual da cobrança;
- Situação da inscrição;
- Existência de pagamento anterior aprovado;
- Vencimento da cobrança;
- Validade do método de pagamento informado.

Essas verificações ajudam a impedir operações incompatíveis com o estado atual da inscrição ou da cobrança.

### 7.1. Separação entre cobrança e pagamento

A cobrança representa o valor devido, enquanto o pagamento representa uma tentativa ou operação de liquidação financeira.

Essa separação permite registrar diferentes tentativas de pagamento relacionadas a uma cobrança, mantendo o histórico das operações.

### 7.2. Controle de transições

O modelo `Pagamento` possui mecanismos para validar as mudanças de estado.

As transições válidas identificadas são:

| Estado atual | Próximos estados permitidos |
|---|---|
| PENDENTE | PROCESSANDO, CANCELADO |
| PROCESSANDO | APROVADO, RECUSADO |
| APROVADO | CANCELADO, REEMBOLSADO, PARCIALMENTE_REEMBOLSADO |
| PARCIALMENTE_REEMBOLSADO | Nenhum |
| RECUSADO | Nenhum |
| CANCELADO | Nenhum |
| REEMBOLSADO | Nenhum |

O método `atualizar_status()` aplica as regras de transição e atualiza informações relacionadas à transação.

Quando o pagamento passa para `APROVADO`, o campo `data_pagamento` é preenchido.

Esse controle reduz o risco de alterações arbitrárias ou incompatíveis com o ciclo financeiro.

### 7.3. Dados de transação

O modelo `Pagamento` armazena informações relacionadas ao processamento:

- Identificador da transação;
- Nome do gateway;
- Detalhes adicionais em formato JSON;
- QR Code PIX, quando aplicável;
- URL de pagamento, quando aplicável;
- Datas de criação, aprovação e atualização.

Esses campos permitem acompanhar as operações e relacionar registros internos às informações retornadas pelo gateway.

**Atenção:** o armazenamento de dados de processamento não deve ser confundido com uma autorização para armazenar dados completos de cartão. Dados sensíveis de pagamento devem ser tratados conforme os requisitos de segurança aplicáveis ao gateway e ao ambiente de processamento.

## 8. Segurança no processo de reembolso

O fluxo de reembolso possui separação entre solicitação e análise administrativa.

### 8.1. Solicitação

O serviço verifica:

- Se o pagamento está aprovado;
- Se já existe um reembolso associado;
- Se o valor solicitado é maior que zero;
- Se o valor não ultrapassa o pagamento original.

O relacionamento um para um entre `Pagamento` e `Reembolso` impede mais de um registro de reembolso associado ao mesmo pagamento.

### 8.2. Aprovação

A aprovação exige autorização de organizador do evento ou administrador.

O serviço registra o estado `PROCESSANDO` antes de realizar a comunicação com o gateway.

Essa separação permite distinguir uma solicitação aprovada administrativamente de um estorno efetivamente concluído.

### 8.3. Tratamento de falhas

Quando ocorre uma exceção ou falha durante a comunicação com o gateway, o reembolso permanece em `PROCESSANDO`, com informações que permitem reconciliação posterior.

Esse estado não deve ser interpretado como confirmação de que o dinheiro foi devolvido.

É importante que a operação tenha acompanhamento operacional para identificar registros que permaneçam nesse estado e verificar sua situação junto ao gateway.

### 8.4. Reembolso parcial e integral

O sistema diferencia o resultado parcial do integral.

**Reembolso parcial:**
- Atualiza o pagamento para `PARCIALMENTE_REEMBOLSADO`;
- Preserva a cobrança;
- Não cancela automaticamente a inscrição pelo fluxo de reembolso integral.

**Reembolso integral:**
- Atualiza o pagamento para `REEMBOLSADO`;
- Cancela a cobrança;
- Cancela a inscrição;
- Devolve a disponibilidade do lote, quando aplicável;
- Aciona o processamento da fila de espera.

## 9. Integridade e consistência dos dados

Os modelos utilizam restrições de banco de dados e validações para proteger as relações entre as entidades.

### 9.1. Restrição de cobrança pendente

A entidade `Cobranca` possui a restrição condicional:

`uniq_cobranca_pendente_por_inscricao`

Essa restrição impede que uma inscrição possua mais de uma cobrança com status `PENDENTE`.

### 9.2. Relacionamentos um para um

Os seguintes relacionamentos limitam a quantidade de registros associados:

- Uma cobrança pode possuir, no máximo, uma isenção;
- Um pagamento pode possuir, no máximo, um reembolso;
- Uma inscrição pode possuir, no máximo, um certificado.

### 9.3. Proteção contra exclusões

Os modelos utilizam diferentes comportamentos de exclusão:

| Comportamento | Finalidade |
|---|---|
| CASCADE | Excluir registros dependentes quando o registro principal é excluído. |
| PROTECT | Impedir a exclusão quando existem registros dependentes protegidos. |
| SET_NULL | Preservar o registro relacionado, removendo apenas a referência ao objeto excluído. |

Essas regras são aplicadas conforme o relacionamento de cada entidade.

### 9.4. Operações transacionais

Os serviços utilizam transações do Django nas operações que exigem consistência entre múltiplos registros.

Esse mecanismo é relevante em operações como aprovação de reembolsos, atualização de cobranças e confirmação de inscrições.

A chamada externa ao gateway deve ser tratada separadamente da transação de banco de dados, considerando que uma operação externa não pode ser revertida automaticamente por um rollback local.

## 10. Segurança de arquivos e certificados

Os certificados são gerados em PDF e armazenados por meio do campo `arquivo` do modelo `Certificado`.

O download é protegido por verificações de autorização.

Antes de disponibilizar o arquivo, a view verifica:

1. Se o usuário possui autorização;
2. Se o certificado está disponível;
3. Se existe um arquivo associado.

O caminho de armazenamento utiliza o diretório `certificados/`, enquanto as configurações do projeto definem:

```python
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
```

### 10.1. Recomendações

Para ambientes de produção, recomenda-se:

- Evitar exposição pública irrestrita do diretório de arquivos;
- Controlar o acesso aos arquivos por meio da aplicação;
- Realizar backups dos certificados;
- Definir políticas de retenção;
- Proteger os arquivos contra substituição não autorizada;
- Avaliar a utilização de armazenamento privado ou serviço de objetos.

## 11. Segurança das notificações

O serviço `ServicoNotificacao` cria registros de comunicação associados ao destinatário e, opcionalmente, ao certificado.

Para e-mail, o serviço utiliza a configuração de envio do Django e trata falhas com `fail_silently=True`.

Esse comportamento evita que uma falha de envio interrompa necessariamente o fluxo principal da operação financeira.

Entretanto, também significa que falhas de comunicação podem não ser evidentes para o usuário que iniciou a operação.

Recomenda-se manter mecanismos de monitoramento e registro das falhas de envio.

Os canais SMS e WhatsApp existem como opções no modelo `Comunicacao`, mas não foi identificada uma integração efetiva de envio para esses canais no código analisado.

## 12. Riscos e pontos de atenção

A análise identificou pontos que merecem atenção na revisão de segurança e operação.

| Ponto | Risco ou impacto | Medida recomendada |
|---|---|---|
| Webhook sem segredo configurado | Notificações legítimas não podem ser processadas. | Configurar e monitorar `WEBHOOK_SECRET`. |
| Repetição de notificações | Processamento duplicado ou atualização indevida de estado, caso a idempotência não cubra todos os cenários. | Validar identificadores, estados e regras de idempotência. |
| Reembolso em PROCESSANDO | Operação externa pode ficar sem confirmação definitiva. | Implementar rotina de reconciliação e monitoramento. |
| Dados sensíveis de cartão | Exposição de informações financeiras. | Não armazenar dados completos de cartão e seguir as práticas do gateway. |
| Falhas silenciosas de e-mail | Participante pode não receber comunicação sem que a operação principal indique a falha. | Registrar e monitorar erros de envio. |
| Arquivos de certificados | Acesso indevido caso o armazenamento seja exposto diretamente. | Manter controle de acesso e armazenamento adequado. |
| Filtros de queryset | Exposição de dados de outros participantes se houver falha na filtragem. | Testar isolamento de acesso entre usuários e eventos. |
| Dependência de configuração externa | Falhas de operação por variáveis ou serviços ausentes. | Validar configurações no ambiente de implantação. |

## 13. Testes de segurança recomendados

A validação do módulo deve contemplar testes que verifiquem não apenas o funcionamento normal, mas também tentativas de acesso indevido e situações de erro.

### 13.1. Autorização

- Participante não consegue consultar cobranças de outro participante;
- Participante não consegue consultar pagamentos de outro participante;
- Participante não consegue aprovar ou recusar reembolso;
- Organizador consegue administrar recursos do evento autorizado;
- Organizador não consegue administrar recursos de evento sem autorização;
- Administrador possui acesso administrativo conforme as regras implementadas.

### 13.2. Webhook

- Requisição com segredo válido;
- Requisição com segredo inválido;
- Requisição sem segredo;
- Segredo não configurado no servidor;
- Identificador de transação inexistente;
- Notificação repetida;
- Notificação com status incompatível.

### 13.3. Pagamentos e reembolsos

- Tentativa de pagamento de cobrança já paga;
- Tentativa de pagamento de cobrança vencida;
- Tentativa de reembolso de pagamento não aprovado;
- Reembolso com valor superior ao pagamento;
- Solicitação duplicada de reembolso;
- Falha durante comunicação com o gateway;
- Reembolso parcial;
- Reembolso integral.

### 13.4. Arquivos e notificações

- Participante não consegue baixar certificado de outro usuário;
- Certificado indisponível não pode ser baixado;
- Arquivo inexistente deve gerar resposta adequada;
- Falha de envio de e-mail não deve ser confundida com envio bem-sucedido.

## 14. Considerações finais

A segurança do módulo de pagamentos depende da combinação entre autenticação, autorização contextual por evento, controle de propriedade dos objetos, validação dos dados e integridade das operações financeiras.

A proteção do webhook, o controle de transições de status e a separação entre solicitação e conclusão de reembolsos são mecanismos importantes para a confiabilidade do sistema.

Os riscos e recomendações apresentados devem orientar os testes finais e a preparação do ambiente de produção, sem confundir medidas recomendadas com funcionalidades já implementadas.