# Entidades e Dicionário de Dados — Módulo de Pagamentos

## 1. Introdução

Este documento apresenta as entidades que compõem o módulo de pagamentos do SGIE, seus atributos, tipos de dados, restrições, valores padrão e relacionamentos.

O módulo possui oito modelos principais e seis grupos de escolhas (`TextChoices`), responsáveis por representar categorias de preço, lotes, cobranças, isenções, pagamentos, reembolsos, certificados e comunicações.

## 2. Convenções gerais

Os modelos do módulo herdam de `ModeloUUID`, que fornece uma chave primária baseada em UUID.

As principais convenções utilizadas são:

- **Chave primária:** identificador UUID herdado de `ModeloUUID`.
- **Relacionamentos:** chaves estrangeiras (`ForeignKey`) e relacionamentos um para um (`OneToOneField`).
- **Valores monetários:** campos `DecimalField`, com precisão de duas casas decimais.
- **Datas e horários:** campos de data e hora utilizados para registrar vencimentos, criação, atualização e processamento.
- **Exclusão de registros relacionados:** comportamento definido por `on_delete`, conforme a integridade dos dados.
- **Campos de auditoria:** registros de criação e atualização, quando existentes no modelo.

Os tipos e restrições apresentados nas tabelas correspondem aos campos definidos nos modelos do módulo.

## 3. Entidades

### 3.1. CategoriaPreco

Representa uma categoria de preço vinculada a um evento. Permite organizar diferentes modalidades de cobrança para os participantes.

| Campo | Tipo | Restrições e padrão | Descrição |
|---|---|---|---|
| evento | ForeignKey | Obrigatório; CASCADE; `related_name='categorias_preco'` | Evento ao qual a categoria pertence. |
| nome | CharField | Máximo de 100 caracteres | Nome da categoria de preço. |
| descricao | TextField | Opcional; padrão vazio | Descrição da categoria. |
| ativo | BooleanField | Padrão `True` | Indica se a categoria está ativa. |
| criado_em | DateTimeField | Preenchimento automático | Data e hora de criação. |
| atualizado_em | DateTimeField | Atualização automática | Data e hora da última atualização. |

**Relacionamentos:**
- Cada categoria pertence a um evento.
- Um evento pode possuir várias categorias de preço.
- A exclusão do evento provoca a exclusão das categorias vinculadas, devido ao comportamento `CASCADE`.

**Ordenação:** pelo campo `nome`.

### 3.2. Lote

Representa um lote de inscrições associado a uma categoria de preço. Armazena o preço, o período de vigência e a quantidade de vagas disponíveis.

| Campo | Tipo | Restrições e padrão | Descrição |
|---|---|---|---|
| categoria_preco | ForeignKey | Obrigatório; CASCADE | Categoria de preço à qual o lote pertence. |
| nome | CharField | Máximo de 100 caracteres | Nome do lote. |
| numero | PositiveIntegerField | Padrão `1` | Número de identificação do lote. |
| preco | DecimalField | 10 dígitos, 2 casas decimais; mínimo 0 | Preço da inscrição no lote. |
| quantidade_total | PositiveIntegerField | Mínimo 1 | Quantidade total de vagas do lote. |
| quantidade_disponivel | PositiveIntegerField | Inicializada com a quantidade total quando não informada | Quantidade de vagas ainda disponíveis. |
| data_inicio | DateTimeField | Obrigatório | Início da vigência do lote. |
| data_fim | DateTimeField | Obrigatório | Encerramento da vigência do lote. |
| ativo | BooleanField | Padrão definido no modelo | Indica se o lote está ativo. |
| criado_em | DateTimeField | Preenchimento automático | Data e hora de criação. |
| atualizado_em | DateTimeField | Atualização automática | Data e hora da última atualização. |

**Validações e comportamentos:**
- A data final deve ser posterior à data inicial.
- A quantidade disponível não pode ultrapassar a quantidade total.
- Quando a quantidade disponível não é informada, o método `save()` a inicializa com o valor de `quantidade_total`.
- O método `esta_vigente` verifica se o lote está ativo e se o momento atual está dentro do período de vigência, considerando os limites do intervalo.
- A propriedade `tem_vagas` indica se a quantidade disponível é maior que zero.

**Relacionamentos:**
- Cada lote pertence a uma categoria de preço.
- Uma categoria pode possuir vários lotes.
- A exclusão da categoria provoca a exclusão dos lotes vinculados, devido ao comportamento `CASCADE`.

### 3.3. Cobranca

Representa o valor devido por uma inscrição em um evento. Registra os valores original e final, o vencimento e o estado da cobrança.

| Campo | Tipo | Restrições e padrão | Descrição |
|---|---|---|---|
| inscricao | ForeignKey | Obrigatório; CASCADE | Inscrição à qual a cobrança pertence. |
| lote | ForeignKey | Opcional; `null=True`, `blank=True`; PROTECT | Lote associado à cobrança, quando aplicável. |
| valor_original | DecimalField | 10 dígitos, 2 casas decimais; mínimo 0 | Valor antes da aplicação de descontos. |
| valor_final | DecimalField | 10 dígitos, 2 casas decimais; mínimo 0 | Valor efetivamente devido após descontos. |
| status | CharField | Choices `StatusCobranca`; padrão `PENDENTE` | Estado atual da cobrança. |
| data_vencimento | DateTimeField | Obrigatório | Data e hora limite para pagamento. |
| criado_em | DateTimeField | Preenchimento automático | Data e hora de criação. |
| atualizado_em | DateTimeField | Atualização automática | Data e hora da última atualização. |

**Validações e comportamentos:**
- A propriedade `esta_vencida` verifica se a cobrança está pendente e se o momento atual ultrapassou seu vencimento.
- Existe uma restrição única condicional que impede mais de uma cobrança com status `PENDENTE` para a mesma inscrição.
- O nome da restrição é `uniq_cobranca_pendente_por_inscricao`.
- A proteção `PROTECT` impede a exclusão de um lote enquanto houver cobranças que o referenciem.

**Relacionamentos:**
- Cada cobrança pertence a uma inscrição.
- Uma inscrição pode possuir diferentes cobranças ao longo do tempo, respeitada a restrição de uma cobrança pendente por inscrição.
- Uma cobrança pode estar associada a um lote.
- Uma cobrança pode possuir uma isenção de pagamento.
- Uma cobrança pode possuir vários registros de pagamento.

### 3.4. IsencaoPagamento

Representa uma isenção total ou parcial concedida a uma cobrança. Registra o tipo de desconto, seu valor ou percentual e a justificativa.

| Campo | Tipo | Restrições e padrão | Descrição |
|---|---|---|---|
| cobranca | OneToOneField | Obrigatório; CASCADE | Cobrança à qual a isenção está vinculada. |
| tipo | CharField | Choices `TipoIsencao`; padrão `TOTAL` | Tipo de isenção concedida. |
| desconto_percentual | DecimalField | 5 dígitos, 2 casas decimais; padrão 0; entre 0 e 100 | Percentual de desconto. |
| desconto_valor | DecimalField | 10 dígitos, 2 casas decimais; padrão 0; mínimo 0 | Valor fixo de desconto. |
| motivo | TextField | Obrigatório | Justificativa para a concessão da isenção. |
| aprovado_por | ForeignKey | Opcional; `null=True`, `blank=True`; SET_NULL | Usuário responsável pela aprovação. |
| criado_em | DateTimeField | Preenchimento automático | Data e hora de criação. |
| atualizado_em | DateTimeField | Atualização automática | Data e hora da última atualização. |

**Validações e comportamentos:**
- Para uma isenção parcial, deve ser informado um percentual positivo ou um valor fixo positivo.
- Na aplicação de uma isenção total, o valor final da cobrança é definido como zero e seu status passa para `PAGA`.
- Na isenção parcial, o desconto fixo tem prioridade quando informado; caso contrário, utiliza-se o percentual.
- O valor final não pode ficar abaixo de zero.
- Se o valor final resultar em zero, a cobrança passa para `PAGA`.

**Relacionamentos:**
- Cada isenção pertence a uma única cobrança.
- Cada cobrança pode possuir no máximo uma isenção.
- A exclusão da cobrança provoca a exclusão da isenção.
- A exclusão do usuário aprovador não exclui a isenção: o campo `aprovado_por` passa a ser nulo.

### 3.5. Pagamento

Representa uma tentativa ou operação de pagamento associada a uma cobrança. Armazena o método utilizado, o estado do processamento e os dados retornados pelo gateway.

| Campo | Tipo | Restrições e padrão | Descrição |
|---|---|---|---|
| cobranca | ForeignKey | Obrigatório; CASCADE; `related_name='pagamentos'` | Cobrança relacionada ao pagamento. |
| valor | DecimalField | 10 dígitos, 2 casas decimais; mínimo 0,01 | Valor da operação de pagamento. |
| metodo | CharField | Choices `MetodoPagamento` | Método de pagamento utilizado. |
| status | CharField | Choices `StatusPagamento`; padrão `PENDENTE` | Estado atual do pagamento. |
| transacao_id | CharField | Máximo de 255 caracteres; vazio permitido; indexado | Identificador da transação no gateway. |
| gateway_nome | CharField | Máximo de 50 caracteres; vazio permitido | Nome do gateway utilizado. |
| detalhes_processamento | JSONField | Padrão `dict` | Dados adicionais retornados durante o processamento. |
| qr_code_pix | TextField | Vazio permitido | Código ou conteúdo do QR Code PIX. |
| url_pagamento | URLField | Máximo de 500 caracteres; vazio permitido | Endereço para realização do pagamento. |
| data_criacao | DateTimeField | Preenchimento automático | Data e hora de criação do pagamento. |
| data_pagamento | DateTimeField | Opcional; aceita nulo | Data e hora da aprovação do pagamento. |
| atualizado_em | DateTimeField | Atualização automática | Data e hora da última atualização. |

**Validações e comportamentos:**
- O método `pode_transicionar_para()` verifica se uma mudança de status é permitida.
- O método `atualizar_status()` aplica as transições válidas e atualiza informações da transação.
- Quando o pagamento passa para `APROVADO`, o campo `data_pagamento` é preenchido.
- Um pagamento pode estar vinculado a um único reembolso, conforme o relacionamento definido no modelo `Reembolso`.

**Relacionamentos:**
- Cada pagamento pertence a uma cobrança.
- Uma cobrança pode possuir vários pagamentos.
- Um pagamento pode possuir, no máximo, um reembolso.

### 3.6. Reembolso

Representa uma solicitação de devolução de um valor pago. Registra o motivo, o valor solicitado, os responsáveis pela solicitação e análise e o resultado do processamento.

| Campo | Tipo | Restrições e padrão | Descrição |
|---|---|---|---|
| pagamento | OneToOneField | Obrigatório; CASCADE | Pagamento ao qual o reembolso está vinculado. |
| valor | DecimalField | 10 dígitos, 2 casas decimais; mínimo 0,01 | Valor solicitado para reembolso. |
| motivo | TextField | Obrigatório | Justificativa apresentada na solicitação. |
| motivo_analise | TextField | Vazio permitido; padrão vazio | Justificativa registrada durante a análise. |
| status | CharField | Choices `StatusReembolso`; padrão `SOLICITADO` | Estado atual do reembolso. |
| solicitado_por | ForeignKey | Obrigatório; PROTECT | Usuário que solicitou o reembolso. |
| analisado_por | ForeignKey | Opcional; `null=True`, `blank=True`; SET_NULL | Usuário responsável pela análise. |
| transacao_reembolso_id | CharField | Máximo de 255 caracteres; vazio permitido | Identificador da operação de estorno no gateway. |
| data_solicitacao | DateTimeField | Preenchimento automático | Data e hora da solicitação. |
| data_conclusao | DateTimeField | Opcional; aceita nulo | Data e hora da conclusão do reembolso. |
| atualizado_em | DateTimeField | Atualização automática | Data e hora da última atualização. |

**Validações e comportamentos:**
- O valor do reembolso deve ser maior que zero.
- O valor solicitado não pode ultrapassar o valor original do pagamento.
- A solicitação e a aprovação são etapas distintas.
- O processamento pode passar pelo estado `PROCESSANDO` antes da conclusão.
- A exclusão do pagamento provoca a exclusão do reembolso.
- A proteção `PROTECT` impede a exclusão do usuário solicitante enquanto houver reembolso associado.
- Se o usuário responsável pela análise for excluído, o campo `analisado_por` passa a ser nulo.

### 3.7. Certificado

Representa o certificado de participação de um participante em um evento. Armazena o código de autenticação, o arquivo gerado e informações sobre sua disponibilidade e emissão.

| Campo | Tipo | Restrições e padrão | Descrição |
|---|---|---|---|
| inscricao | OneToOneField | Obrigatório; CASCADE | Inscrição à qual o certificado pertence. |
| codigo_autenticacao | CharField | Máximo de 100 caracteres; único e indexado; padrão UUID | Código utilizado para identificar e autenticar o certificado. |
| arquivo | FileField | Upload para `certificados/`; opcional | Arquivo do certificado gerado. |
| disponivel | BooleanField | Padrão `False` | Indica se o certificado está disponível. |
| carga_horaria | PositiveIntegerField | Padrão 0 | Carga horária registrada no certificado. |
| emitido_em | DateTimeField | Preenchimento automático | Data e hora de emissão. |
| atualizado_em | DateTimeField | Atualização automática | Data e hora da última atualização. |

**Relacionamentos:**
- Cada certificado pertence a uma única inscrição.
- Cada inscrição pode possuir, no máximo, um certificado.
- A exclusão da inscrição provoca a exclusão do certificado.

### 3.8. Comunicacao

Representa uma comunicação direcionada a um usuário, podendo estar relacionada a um certificado. Armazena o canal, o assunto, a mensagem e o resultado do envio.

| Campo | Tipo | Restrições e padrão | Descrição |
|---|---|---|---|
| destinatario | ForeignKey | Obrigatório; AUTH_USER_MODEL; CASCADE; `related_name='comunicacoes_recebidas'` | Usuário que recebe a comunicação. |
| certificado | ForeignKey | Opcional; `null=True`, `blank=True`; SET_NULL; `related_name='comunicacoes'` | Certificado relacionado à comunicação, quando aplicável. |
| canal | CharField | Choices `Canal`; padrão `EMAIL` | Canal utilizado para a comunicação. |
| assunto | CharField | Máximo de 255 caracteres | Assunto da comunicação. |
| mensagem | TextField | Obrigatório | Conteúdo da mensagem. |
| enviado | BooleanField | Padrão `False` | Indica se o envio foi registrado como realizado. |
| data_envio | DateTimeField | Opcional; aceita nulo | Data e hora do envio. |
| criado_em | DateTimeField | Preenchimento automático | Data e hora de criação do registro. |

**Relacionamentos:**
- Cada comunicação pertence a um destinatário.
- Um usuário pode receber várias comunicações.
- Uma comunicação pode estar vinculada a um certificado.
- Um certificado pode possuir várias comunicações.
- A exclusão do destinatário provoca a exclusão de suas comunicações.
- A exclusão do certificado não exclui a comunicação: o campo `certificado` passa a ser nulo.

**Observação:** embora o modelo ofereça os canais `SMS` e `WHATSAPP`, a existência dessas opções não significa que haja integração de envio efetiva para esses canais.

## 4. Enumerações e escolhas

As enumerações definem os valores aceitos em campos específicos dos modelos.

### 4.1. StatusCobranca

Utilizada no campo `status` do modelo `Cobranca`.

| Valor | Descrição |
|---|---|
| PENDENTE | Cobrança aguardando pagamento. |
| PAGA | Cobrança quitada. |
| CANCELADA | Cobrança cancelada. |
| EXPIRADA | Cobrança cujo prazo de pagamento expirou. |

### 4.2. StatusPagamento

Utilizada no campo `status` do modelo `Pagamento`.

| Valor | Descrição |
|---|---|
| PENDENTE | Pagamento criado, aguardando processamento. |
| PROCESSANDO | Pagamento em processamento pelo gateway. |
| APROVADO | Pagamento aprovado. |
| RECUSADO | Pagamento recusado. |
| CANCELADO | Pagamento cancelado. |
| REEMBOLSADO | Pagamento integralmente reembolsado. |
| PARCIALMENTE_REEMBOLSADO | Pagamento reembolsado parcialmente. |

As transições de status são controladas pelo método `atualizar_status()` do modelo `Pagamento`.

### 4.3. StatusReembolso

Utilizada no campo `status` do modelo `Reembolso`.

| Valor | Descrição |
|---|---|
| SOLICITADO | Reembolso solicitado e aguardando análise. |
| PROCESSANDO | Reembolso em processamento. |
| CONCLUIDO | Reembolso concluído. |
| RECUSADO | Solicitação de reembolso recusada. |

### 4.4. TipoIsencao

Utilizada no campo `tipo` do modelo `IsencaoPagamento`.

| Valor | Descrição |
|---|---|
| TOTAL | Isenção integral da cobrança. |
| PARCIAL | Desconto parcial sobre o valor da cobrança. |

### 4.5. MetodoPagamento

Utilizada no campo `metodo` do modelo `Pagamento`.

| Valor | Descrição |
|---|---|
| PIX | Pagamento por PIX. |
| CARTAO_CREDITO | Pagamento por cartão de crédito. |
| CARTAO_DEBITO | Pagamento por cartão de débito. |
| BOLETO | Pagamento por boleto bancário. |

### 4.6. Canal

Utilizada no campo `canal` do modelo `Comunicacao`.

| Valor | Descrição |
|---|---|
| EMAIL | Comunicação por e-mail. |
| SMS | Comunicação por mensagem SMS. |
| WHATSAPP | Comunicação pelo WhatsApp. |

## 5. Resumo dos relacionamentos

| Entidade de origem | Relacionamento | Entidade relacionada | Cardinalidade |
|---|---|---|---|
| Evento | CategoriaPreco.evento | CategoriaPreco | Um evento para várias categorias. |
| CategoriaPreco | Lote.categoria_preco | Lote | Uma categoria para vários lotes. |
| Inscricao | Cobranca.inscricao | Cobranca | Uma inscrição para várias cobranças ao longo do tempo. |
| Lote | Cobranca.lote | Cobranca | Um lote pode estar associado a várias cobranças. |
| Cobranca | IsencaoPagamento.cobranca | IsencaoPagamento | Uma cobrança para, no máximo, uma isenção. |
| Cobranca | Pagamento.cobranca | Pagamento | Uma cobrança para vários pagamentos. |
| Pagamento | Reembolso.pagamento | Reembolso | Um pagamento para, no máximo, um reembolso. |
| Inscricao | Certificado.inscricao | Certificado | Uma inscrição para, no máximo, um certificado. |
| Usuário | Comunicacao.destinatario | Comunicacao | Um usuário para várias comunicações. |
| Certificado | Comunicacao.certificado | Comunicacao | Um certificado para várias comunicações. |

## 6. Restrições de integridade relevantes

As principais restrições de integridade implementadas nos modelos são:

1. **Cobrança pendente por inscrição:** uma inscrição não pode possuir mais de uma cobrança com status `PENDENTE`, por meio da restrição única condicional `uniq_cobranca_pendente_por_inscricao`.
2. **Isenção por cobrança:** o relacionamento um para um impede mais de uma isenção para a mesma cobrança.
3. **Reembolso por pagamento:** o relacionamento um para um impede mais de um reembolso associado ao mesmo pagamento.
4. **Certificado por inscrição:** o relacionamento um para um impede mais de um certificado para a mesma inscrição.
5. **Código de autenticação:** o código do certificado deve ser único.
6. **Limite de desconto:** o percentual de desconto deve permanecer entre 0 e 100.
7. **Vigência do lote:** a data final deve ser posterior à data inicial.
8. **Disponibilidade do lote:** a quantidade disponível não pode superar a quantidade total.
9. **Limite de reembolso:** o valor solicitado não pode superar o valor do pagamento.
10. **Proteção de referências:** os relacionamentos configurados com `PROTECT` impedem exclusões que comprometeriam referências existentes.

## 7. Considerações finais

Os modelos do módulo de pagamentos organizam os dados financeiros e operacionais relacionados às inscrições em eventos.

A separação entre cobrança, pagamento e reembolso permite registrar diferentes etapas do processo financeiro. Da mesma forma, as entidades de isenção, certificado e comunicação complementam o fluxo de atendimento aos participantes.

As chaves estrangeiras, relacionamentos um para um, restrições condicionais e validações dos modelos contribuem para a integridade e a consistência dos dados do módulo.