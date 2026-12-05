# API e Endpoints — Módulo de Pagamentos

## 1. Introdução

Este documento apresenta a interface de comunicação REST do módulo de pagamentos do Sistema de Gestão Integrada de Eventos (SGIE).

São descritos os recursos disponibilizados, seus endpoints, métodos HTTP, parâmetros conhecidos, operações especiais e regras gerais de autorização.

A API foi desenvolvida utilizando Django REST Framework, com utilização de `ModelViewSet`, `ReadOnlyModelViewSet` e `APIView`.

## 2. Convenções da API

### 2.1. Formato de comunicação

A API utiliza requisições HTTP e respostas em formato JSON para as operações convencionais.

As exportações financeiras também permitem respostas em CSV e XLSX, enquanto os certificados são disponibilizados em formato PDF.

### 2.2. Identificação dos recursos

Os recursos são identificados por seus respectivos identificadores UUID, herdados de `ModeloUUID`.

Nas rotas, `{id}` representa o identificador do registro consultado ou manipulado.

### 2.3. Métodos HTTP

| Método | Finalidade |
|---|---|
| GET | Consultar ou listar recursos. |
| POST | Criar recursos ou executar operações específicas. |
| PUT | Atualizar integralmente um recurso. |
| PATCH | Atualizar parcialmente um recurso. |
| DELETE | Excluir um recurso, quando permitido. |

### 2.4. Prefixo das rotas

As rotas apresentadas neste documento são relativas ao conjunto de URLs do módulo de pagamentos.

O prefixo global depende da configuração principal de URLs do projeto e deve ser confirmado no arquivo de roteamento central.

Portanto, os caminhos apresentados não devem ser interpretados como URLs completas.

## 3. Categorias de preço

As categorias de preço permitem organizar os valores de inscrição de um evento.

**View responsável:** `CategoriaPrecoViewSet`

**Serializer:** `CategoriaPrecoSerializer`

**Permissão:** `IsOrganizadorDoEventoOuAdmin`

### 3.1. Endpoints

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/categorias-preco/` | Lista categorias de preço. |
| POST | `/categorias-preco/` | Cria uma categoria. |
| GET | `/categorias-preco/{id}/` | Consulta uma categoria específica. |
| PUT | `/categorias-preco/{id}/` | Atualiza uma categoria. |
| PATCH | `/categorias-preco/{id}/` | Atualiza parcialmente uma categoria. |
| DELETE | `/categorias-preco/{id}/` | Exclui uma categoria, respeitadas as regras de integridade. |

### 3.2. Parâmetros de consulta

| Parâmetro | Tipo | Descrição |
|---|---|---|
| evento | Identificador | Filtra as categorias pelo evento relacionado. |

### 3.3. Dados da categoria

O `CategoriaPrecoSerializer` disponibiliza os seguintes campos:

- `id`;
- `evento`;
- `nome`;
- `descricao`;
- `ativo`;
- `criado_em`;
- `atualizado_em`.

Os campos `id`, `criado_em` e `atualizado_em` são somente leitura.

### 3.4. Autorização

As operações de escrita exigem autorização de organizador do evento ou administrador.

A consulta de objetos também está sujeita às regras de acesso implementadas na view e na permissão.

## 4. Lotes

Os lotes representam períodos e quantidades de vagas comercializadas dentro de uma categoria de preço.

**View responsável:** `LoteViewSet`

**Serializer:** `LoteSerializer`

**Permissão:** `IsOrganizadorDoEventoOuAdmin`

### 4.1. Endpoints

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/lotes/` | Lista lotes. |
| POST | `/lotes/` | Cria um lote. |
| GET | `/lotes/{id}/` | Consulta um lote específico. |
| PUT | `/lotes/{id}/` | Atualiza um lote. |
| PATCH | `/lotes/{id}/` | Atualiza parcialmente um lote. |
| DELETE | `/lotes/{id}/` | Exclui um lote, respeitadas as restrições de integridade. |

### 4.2. Parâmetros de consulta

| Parâmetro | Tipo | Descrição |
|---|---|---|
| categoria | Identificador | Filtra os lotes pela categoria de preço. |
| evento | Identificador | Filtra os lotes pelo evento relacionado. |

### 4.3. Dados do lote

O `LoteSerializer` disponibiliza:

- `id`;
- `categoria_preco`;
- `nome`;
- `numero`;
- `preco`;
- `quantidade_total`;
- `quantidade_disponivel`;
- `data_inicio`;
- `data_fim`;
- `ativo`;
- `esta_vigente`;
- `tem_vagas`;
- `criado_em`;
- `atualizado_em`.

Os campos `id`, `quantidade_disponivel`, `criado_em` e `atualizado_em` são somente leitura.

O serializer também valida a relação entre as datas e a quantidade disponível em comparação com a quantidade total.

## 5. Cobranças

As cobranças representam os valores devidos pelos participantes em relação às suas inscrições.

**View responsável:** `CobrancaViewSet`

**Serializer de representação:** `CobrancaSerializer`

**Permissão:** `IsDonoDoObjetoOuOrganizador`

### 5.1. Endpoints

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/cobrancas/` | Lista cobranças acessíveis ao usuário. |
| POST | `/cobrancas/` | Executa a operação de criação exposta pela view. |
| GET | `/cobrancas/{id}/` | Consulta uma cobrança específica. |
| POST | `/cobrancas/{id}/pagar/` | Solicita o processamento de pagamento. |
| POST | `/cobrancas/{id}/conceder-isencao/` | Concede isenção à cobrança. |

### 5.2. Dados de representação

O `CobrancaSerializer` disponibiliza:

- `id`;
- `inscricao`;
- `evento_nome`;
- `participante_nome`;
- `lote`;
- `lote_nome`;
- `valor_original`;
- `valor_final`;
- `status`;
- `data_vencimento`;
- `esta_vencida`;
- `isencao`;
- `criado_em`;
- `atualizado_em`.

Os campos calculados e os dados financeiros definidos pelo sistema são somente leitura, conforme a configuração do serializer.

### 5.3. Operação de pagamento

**Endpoint:** `POST /cobrancas/{id}/pagar/`

**Serializer de entrada:** `ProcessarPagamentoInputSerializer`

Campos conhecidos:

| Campo | Tipo | Obrigatoriedade | Descrição |
|---|---|---|---|
| metodo | Choice | Obrigatório | Método de pagamento escolhido. |
| dados_cartao | Dictionary | Opcional | Dados adicionais necessários ao processamento com cartão. |
| retorno_url | URL | Opcional | URL de retorno informada pelo cliente. |

Métodos de pagamento disponíveis:

- `PIX`;
- `CARTAO_CREDITO`;
- `CARTAO_DEBITO`;
- `BOLETO`.

A operação é processada pelo serviço `ServicoPagamento.processar_pagamento()`.

O resultado pode envolver a criação de um pagamento, atualização de status, dados de transação, QR Code PIX ou URL de pagamento, conforme o método e a resposta do gateway.

### 5.4. Operação de concessão de isenção

**Endpoint:** `POST /cobrancas/{id}/conceder-isencao/`

**Serializer de entrada:** `ConcederIsencaoInputSerializer`

Campos:

| Campo | Tipo | Obrigatoriedade | Descrição |
|---|---|---|---|
| tipo | Choice | Obrigatório | Tipo de isenção: `TOTAL` ou `PARCIAL`. |
| motivo | String | Obrigatório | Justificativa da concessão. |
| desconto_percentual | Decimal | Opcional | Percentual de desconto. |
| desconto_valor | Decimal | Opcional | Valor fixo de desconto. |

Para uma isenção parcial, deve ser informado um percentual positivo ou um valor fixo positivo.

A operação exige autorização de organizador do evento ou administrador.

### 5.5. Ponto técnico pendente: criação de cobranças

A rota `POST /cobrancas/` está exposta pela `CobrancaViewSet`.

Entretanto, a implementação analisada apresenta divergências entre os campos utilizados pela view, o `CobrancaSerializer` e o modelo `Cobranca`.

Também existe o serializer `CriarCobrancaInputSerializer`, que define os seguintes campos:

| Campo | Tipo | Descrição |
|---|---|---|
| inscricao_id | Identificador de inscrição | Inscrição relacionada à cobrança. |
| categoria_id | Identificador de categoria | Categoria de preço, quando aplicável. |
| lote_id | Identificador de lote | Lote selecionado, quando aplicável. |
| dias_vencimento | Inteiro | Quantidade de dias para vencimento; padrão 3 e mínimo 1. |

A utilização efetiva desse serializer na rota precisa ser confirmada.

Por esse motivo, o contrato de entrada e a resposta da operação de criação não são considerados definitivamente documentados neste momento.

## 6. Pagamentos

O recurso de pagamentos permite consultar as operações financeiras registradas e solicitar reembolsos.

**View responsável:** `PagamentoViewSet`

**Tipo de view:** `ReadOnlyModelViewSet`

**Serializer:** `PagamentoSerializer`

### 6.1. Endpoints

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/pagamentos/` | Lista pagamentos acessíveis ao usuário. |
| GET | `/pagamentos/{id}/` | Consulta um pagamento específico. |
| POST | `/pagamentos/{id}/solicitar-reembolso/` | Solicita reembolso de um pagamento. |

### 6.2. Dados do pagamento

O `PagamentoSerializer` disponibiliza:

- `id`;
- `cobranca`;
- `valor`;
- `metodo`;
- `status`;
- `transacao_id`;
- `gateway_nome`;
- `qr_code_pix`;
- `url_pagamento`;
- `data_criacao`;
- `data_pagamento`;
- `atualizado_em`.

Os campos são somente leitura na representação da API.

### 6.3. Solicitação de reembolso

**Endpoint:** `POST /pagamentos/{id}/solicitar-reembolso/`

**Serializer de entrada:** `SolicitarReembolsoInputSerializer`

Campos:

| Campo | Tipo | Obrigatoriedade | Descrição |
|---|---|---|---|
| motivo | String | Obrigatório | Justificativa da solicitação. |
| valor | Decimal | Opcional | Valor solicitado para reembolso. |

A solicitação é processada por `ServicoPagamento.solicitar_reembolso()`.

O serviço verifica se o pagamento está aprovado, se já existe um reembolso associado e se o valor solicitado é válido.

A solicitação cria um registro com status `SOLICITADO`, sem executar imediatamente o estorno no gateway.

## 7. Reembolsos

O recurso de reembolsos permite consultar solicitações e executar sua análise administrativa.

**View responsável:** `ReembolsoViewSet`

**Tipo de view:** `ReadOnlyModelViewSet`

**Serializer:** `ReembolsoSerializer`

### 7.1. Endpoints

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/reembolsos/` | Lista reembolsos acessíveis ao usuário. |
| GET | `/reembolsos/{id}/` | Consulta um reembolso específico. |
| POST | `/reembolsos/{id}/aprovar/` | Aprova e inicia o processamento do reembolso. |
| POST | `/reembolsos/{id}/recusar/` | Recusa a solicitação de reembolso. |

### 7.2. Dados do reembolso

O `ReembolsoSerializer` disponibiliza:

- `id`;
- `pagamento`;
- `valor`;
- `motivo`;
- `status`;
- `solicitado_por`;
- `solicitado_por_nome`;
- `analisado_por`;
- `analisado_por_nome`;
- `transacao_reembolso_id`;
- `data_solicitacao`;
- `data_conclusao`;
- `atualizado_em`.

O serializer também define campos somente leitura para identificadores, status, responsáveis, dados da transação e datas.

**Observação:** o campo `motivo_analise` existe no modelo `Reembolso`, mas não está incluído no `ReembolsoSerializer` analisado. Portanto, não deve ser considerado disponível na representação atual da API.

### 7.3. Aprovação

**Endpoint:** `POST /reembolsos/{id}/aprovar/`

A operação exige autorização de organizador do evento ou administrador.

O serviço registra o estado `PROCESSANDO` antes de enviar a solicitação ao gateway.

Se o processamento for concluído com sucesso, o reembolso passa para `CONCLUIDO`.

Se ocorrer falha ou exceção durante a comunicação com o gateway, o registro permanece em `PROCESSANDO`, exigindo tratamento ou reconciliação posterior.

### 7.4. Recusa

**Endpoint:** `POST /reembolsos/{id}/recusar/`

A operação exige autorização administrativa sobre o evento.

A solicitação passa para `RECUSADO` e não executa um estorno no gateway.

**Ponto técnico pendente:** a implementação de `ServicoPagamento.recusar_reembolso()` deve ser confirmada na versão atual do serviço, pois o trecho analisado anteriormente apresentou uma inconsistência de estrutura.

## 8. Certificados

O recurso de certificados permite consultar documentos emitidos, gerar arquivos PDF e disponibilizar downloads.

**View responsável:** `CertificadoViewSet`

**Tipo de view:** `ReadOnlyModelViewSet`

**Serializer:** `CertificadoSerializer`

### 8.1. Endpoints

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/certificados/` | Lista certificados acessíveis ao usuário. |
| GET | `/certificados/{id}/` | Consulta um certificado específico. |
| POST | `/certificados/{id}/gerar-pdf/` | Gera o arquivo PDF do certificado. |
| GET | `/certificados/{id}/download/` | Realiza o download do certificado. |

### 8.2. Dados do certificado

O `CertificadoSerializer` disponibiliza:

- `id`;
- `codigo_autenticacao`;
- `inscricao`;
- `evento_nome`;
- `participante_nome`;
- `arquivo`;
- `disponivel`;
- `carga_horaria`;
- `emitido_em`.

Os campos `id`, `codigo_autenticacao` e `emitido_em` são somente leitura.

### 8.3. Geração de PDF

A operação de geração:

1. Verifica a autorização do usuário.
2. Confere se o certificado está disponível para emissão.
3. Gera o documento PDF.
4. Salva o arquivo no campo `arquivo`.
5. Disponibiliza o documento para download.

A geração utiliza a biblioteca ReportLab.

### 8.4. Download

A operação verifica se o usuário possui autorização para acessar o certificado, se ele está disponível e se existe um arquivo associado.

Quando as verificações são atendidas, a API retorna o arquivo PDF.

### 8.5. Validação pública

Foi identificado um método `validar` na view de certificados, mas ele não foi encontrado como uma ação registrada no arquivo `pagamentos/urls.py` analisado.

Consequentemente, não há uma rota de validação pública documentada neste momento.

## 9. Webhook de pagamento

O webhook recebe notificações externas sobre o processamento de pagamentos.

**View responsável:** `WebhookPagamentoView`

**Método:** `APIView`

**Endpoint:** `POST /pagamentos/webhook/`

### 9.1. Dados de entrada

**Serializer:** `WebhookPagamentoSerializer`

| Campo | Tipo | Obrigatoriedade | Descrição |
|---|---|---|---|
| transacao_id | String | Obrigatório | Identificador da transação no gateway. |
| status | Choice | Obrigatório | Novo status informado para o pagamento. |
| detalhes | Dictionary | Opcional | Informações adicionais da notificação. |

### 9.2. Segurança

O endpoint utiliza o segredo configurado em `WEBHOOK_SECRET`.

O processamento segue as seguintes verificações:

1. Verifica se o segredo está configurado no servidor.
2. Compara o segredo recebido com o valor armazenado.
3. Rejeita requisições com segredo inválido.
4. Valida os dados recebidos pelo serializer.
5. Encaminha a notificação ao serviço responsável pelo processamento.

A comparação utiliza `hmac.compare_digest`.

### 9.3. Respostas de erro conhecidas

| Situação | Código HTTP |
|---|---|
| Segredo não configurado | 503 — Service Unavailable |
| Segredo inválido | 403 — Forbidden |

Os demais códigos e corpos de resposta dependem da implementação da view e do serviço.

## 10. Relatórios financeiros

O recurso de relatórios disponibiliza indicadores e exportações financeiras por evento.

**View responsável:** `RelatorioFinanceiroEventoView`

**Método:** `APIView`

**Endpoint:** `GET /eventos/{evento_id}/relatorio-financeiro/`

### 10.1. Parâmetros

| Parâmetro | Local | Obrigatoriedade | Descrição |
|---|---|---|---|
| evento_id | Caminho da URL | Obrigatório | Identificador do evento. |
| formato | Query string | Opcional | Formato do relatório: `json`, `csv` ou `xlsx`. |

### 10.2. Formatos disponíveis

| Formato | Descrição |
|---|---|
| json | Retorna os indicadores em estrutura JSON. |
| csv | Exporta os dados em arquivo CSV. |
| xlsx | Exporta os dados em planilha Excel. |

### 10.3. Indicadores

O relatório contempla:

- Valor bruto;
- Valor reembolsado;
- Valor líquido;
- Valor pendente;
- Quantidade de pagamentos;
- Distribuição por método de pagamento;
- Vendas por lote.

### 10.4. Autorização

A operação exige usuário autenticado e autorização de organizador do evento ou administrador.

## 11. Resumo geral das rotas

A tabela consolida as rotas identificadas no arquivo `pagamentos/urls.py` e nas ações das respectivas views.

| Recurso | Método | Endpoint relativo |
|---|---|---|
| Categorias | GET | `/categorias-preco/` |
| Categorias | POST | `/categorias-preco/` |
| Categorias | GET | `/categorias-preco/{id}/` |
| Categorias | PUT/PATCH | `/categorias-preco/{id}/` |
| Categorias | DELETE | `/categorias-preco/{id}/` |
| Lotes | GET | `/lotes/` |
| Lotes | POST | `/lotes/` |
| Lotes | GET | `/lotes/{id}/` |
| Lotes | PUT/PATCH | `/lotes/{id}/` |
| Lotes | DELETE | `/lotes/{id}/` |
| Cobranças | GET | `/cobrancas/` |
| Cobranças | POST | `/cobrancas/` |
| Cobranças | GET | `/cobrancas/{id}/` |
| Cobranças | POST | `/cobrancas/{id}/pagar/` |
| Cobranças | POST | `/cobrancas/{id}/conceder-isencao/` |
| Pagamentos | GET | `/pagamentos/` |
| Pagamentos | GET | `/pagamentos/{id}/` |
| Pagamentos | POST | `/pagamentos/{id}/solicitar-reembolso/` |
| Reembolsos | GET | `/reembolsos/` |
| Reembolsos | GET | `/reembolsos/{id}/` |
| Reembolsos | POST | `/reembolsos/{id}/aprovar/` |
| Reembolsos | POST | `/reembolsos/{id}/recusar/` |
| Certificados | GET | `/certificados/` |
| Certificados | GET | `/certificados/{id}/` |
| Certificados | POST | `/certificados/{id}/gerar-pdf/` |
| Certificados | GET | `/certificados/{id}/download/` |
| Webhook | POST | `/pagamentos/webhook/` |
| Relatórios | GET | `/eventos/{evento_id}/relatorio-financeiro/` |

## 12. Pontos técnicos pendentes de confirmação

Antes de considerar este contrato de API definitivo, devem ser confirmados os seguintes pontos:

1. **Prefixo global:** conferir o caminho completo de inclusão das URLs do módulo no roteamento principal.
2. **Criação de cobranças:** corrigir ou confirmar a compatibilidade entre `CobrancaViewSet.create()`, `CobrancaSerializer` e `CriarCobrancaInputSerializer`.
3. **Recusa de reembolso:** confirmar a existência e a estrutura correta de `ServicoPagamento.recusar_reembolso()`.
4. **Campo motivo_analise:** decidir se deve ser disponibilizado no `ReembolsoSerializer` ou permanecer apenas no modelo.
5. **Validação de certificados:** confirmar se haverá uma rota específica para o método `validar`.
6. **Respostas detalhadas:** registrar exemplos reais de requisições e respostas após a conferência dos testes de API.
7. **Dependências:** confirmar que as bibliotecas necessárias para geração de PDF e XLSX estão declaradas no arquivo de dependências do projeto.

## 13. Considerações finais

A API do módulo de pagamentos oferece recursos para administrar categorias e lotes, consultar cobranças e pagamentos, solicitar e analisar reembolsos, gerar certificados, receber notificações de pagamento e consultar relatórios financeiros.

A separação dos recursos por endpoints e o uso de serializers e permissões específicas permitem organizar o acesso às funcionalidades.

Os pontos técnicos pendentes estão explicitamente identificados para orientar a revisão final do contrato da API e evitar documentar como definitivas operações cuja implementação ainda precisa ser confirmada.