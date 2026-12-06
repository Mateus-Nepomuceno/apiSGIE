# Arquitetura e Fluxos — Módulo de Pagamentos

## 1. Introdução

Este documento descreve a arquitetura interna do módulo de pagamentos do Sistema de Gestão Integrada de Eventos (SGIE), apresentando a organização das camadas, as responsabilidades dos componentes e os principais fluxos de execução.

O módulo foi desenvolvido utilizando Django e Django REST Framework, organizando suas funcionalidades em modelos, serializers, views, permissões e serviços.

Sua arquitetura busca separar as responsabilidades de exposição da API, validação dos dados, aplicação das regras de negócio e persistência das informações.

## 2. Visão geral da arquitetura

O módulo de pagamentos está organizado em camadas que trabalham em conjunto para executar as operações financeiras e administrativas relacionadas aos eventos.

### 2.1. Componentes principais

| Componente | Responsabilidade |
|---|---|
| Views | Receber as requisições HTTP, aplicar permissões, coordenar operações e retornar respostas. |
| Serializers | Validar dados de entrada e estruturar dados de saída da API. |
| Permissions | Controlar o acesso às funcionalidades e aos objetos do módulo. |
| Services | Concentrar regras de negócio e coordenar operações que envolvem várias entidades. |
| Models | Representar as entidades, seus atributos, relacionamentos e validações. |
| Gateway de pagamento | Abstrair a comunicação com o mecanismo responsável pelo processamento financeiro. |
| Serviço de notificações | Registrar e encaminhar comunicações aos participantes. |
| Comando de gerenciamento | Executar a rotina de expiração de cobranças vencidas. |

### 2.2. Organização lógica

O fluxo geral de uma operação segue esta sequência:

1. O cliente envia uma requisição HTTP.
2. A view recebe a requisição e verifica as permissões aplicáveis.
3. O serializer valida os dados recebidos, quando necessário.
4. A view aciona o serviço responsável pela operação.
5. O serviço executa as regras de negócio e interage com os modelos.
6. Os modelos persistem ou consultam os dados no banco de dados.
7. Quando necessário, o serviço interage com o gateway ou com o serviço de notificações.
8. A view retorna a resposta HTTP ao cliente.

```text
Cliente / Frontend
        |
        v
     API REST
        |
        v
      Views
        |
        +------> Permissions
        |
        +------> Serializers
        |
        v
      Services
        |
        +------> Models
        |          |
        |          v
        |       Banco de dados
        |
        +------> Gateway de pagamento
        |
        +------> Serviço de notificações
        |
        v
   Resposta HTTP
```

## 3. Responsabilidades das camadas

### 3.1. Camada de apresentação da API — Views

As views disponibilizam os recursos do módulo por meio de endpoints REST.

As principais classes são:

| Classe | Responsabilidade |
|---|---|
| CategoriaPrecoViewSet | Consultar, criar, atualizar e excluir categorias de preço. |
| LoteViewSet | Consultar, criar, atualizar e excluir lotes. |
| CobrancaViewSet | Consultar cobranças, processar pagamentos e conceder isenções. |
| PagamentoViewSet | Consultar pagamentos e solicitar reembolsos. |
| ReembolsoViewSet | Consultar solicitações e executar ações de aprovação ou recusa. |
| CertificadoViewSet | Consultar certificados, gerar arquivos PDF e disponibilizar downloads. |
| WebhookPagamentoView | Receber notificações externas sobre o processamento de pagamentos. |
| RelatorioFinanceiroEventoView | Gerar relatórios e indicadores financeiros de eventos. |

As views também são responsáveis por aplicar as permissões de acesso e coordenar a execução das operações.

### 3.2. Camada de validação — Serializers

Os serializers validam os dados recebidos pela API e controlam a representação das informações retornadas.

Entre os principais serializers estão:

- `CategoriaPrecoSerializer`;
- `LoteSerializer`;
- `CobrancaSerializer`;
- `CriarCobrancaInputSerializer`;
- `IsencaoPagamentoSerializer`;
- `ConcederIsencaoInputSerializer`;
- `ProcessarPagamentoInputSerializer`;
- `PagamentoSerializer`;
- `SolicitarReembolsoInputSerializer`;
- `ReembolsoSerializer`;
- `WebhookPagamentoSerializer`;
- `CertificadoSerializer`.

A separação entre serializers de entrada e de representação permite controlar quais dados podem ser enviados pelo cliente e quais são definidos internamente pelo sistema.

### 3.3. Camada de autorização — Permissions

O módulo utiliza permissões específicas para controlar o acesso aos dados e às operações.

A função `usuario_e_organizador_ou_admin()` verifica se o usuário possui autorização administrativa sobre determinado evento.

São considerados autorizados:
- Usuários com perfil de administrador do Django (`is_staff` ou `is_superuser`);
- O representante do evento;
- Usuários que possuam o papel contextual de organizador para o evento.

As principais classes de permissão são:

**IsOrganizadorDoEventoOuAdmin**

Controla operações administrativas relacionadas a categorias e lotes. As operações de leitura podem ser permitidas conforme a regra de acesso definida, enquanto as operações de escrita exigem autorização de organizador ou administrador.

**IsDonoDoObjetoOuOrganizador**

Controla o acesso a objetos relacionados às inscrições, pagamentos, reembolsos e certificados, considerando a propriedade do registro e a autorização administrativa sobre o evento.

A autorização também depende da consulta utilizada pela view para limitar os registros retornados ao usuário.

### 3.4. Camada de serviços — Services

A camada de serviços concentra as regras de negócio e coordena operações que envolvem diferentes entidades.

Os principais componentes são:

| Serviço | Responsabilidade |
|---|---|
| ServicoCobranca | Gerar cobranças e conceder isenções. |
| ServicoPagamento | Processar pagamentos, tratar notificações do gateway e coordenar reembolsos. |
| GatewayPagamento | Definir a interface de comunicação com o gateway financeiro. |
| GatewaySimulado | Fornecer uma implementação simulada do processamento de pagamentos. |
| ServicoNotificacao | Registrar e enviar comunicações aos participantes. |

A utilização dessa camada evita concentrar regras complexas diretamente nas views e facilita a reutilização e os testes das operações.

### 3.5. Camada de persistência — Models

Os modelos representam as entidades persistidas no banco de dados:

- `CategoriaPreco`;
- `Lote`;
- `Cobranca`;
- `IsencaoPagamento`;
- `Pagamento`;
- `Reembolso`;
- `Certificado`;
- `Comunicacao`.

Além dos atributos e relacionamentos, alguns modelos possuem validações e métodos próprios, como as verificações de vigência dos lotes, aplicação de isenções e controle das transições de status dos pagamentos.

## 4. Integrações com outros módulos

O módulo de pagamentos depende de informações e funcionalidades disponibilizadas por outros componentes do SGIE.

| Módulo integrado | Integração |
|---|---|
| Eventos | Consulta informações dos eventos, incluindo organizador, preço e capacidade. |
| Inscrições | Utiliza os dados das inscrições e atualiza seus estados conforme o resultado das operações financeiras. |
| Usuários | Identifica participantes, solicitantes de reembolso, responsáveis por análises e usuários autorizados. |

O módulo também utiliza o serviço de fila de espera do componente de inscrições no fluxo de cancelamento de uma inscrição após reembolso integral.

Essas integrações são realizadas por meio dos relacionamentos entre modelos e da utilização de serviços disponibilizados pelos respectivos módulos.

## 5. Fluxos principais

### 5.1. Fluxo de configuração de categorias e lotes

O organizador ou administrador configura as categorias de preço e seus respectivos lotes.

**Etapas:**

1. O usuário autorizado acessa a funcionalidade de categorias de preço.
2. O sistema valida sua autorização para administrar o evento.
3. A categoria é criada e vinculada ao evento.
4. O usuário cadastra um ou mais lotes para a categoria.
5. O sistema valida o preço, a quantidade de vagas e o período de vigência.
6. Os registros são armazenados no banco de dados.

```text
Organizador / Administrador
          |
          v
 Criar categoria de preço
          |
          v
 Validar autorização
          |
          v
 Salvar categoria
          |
          v
      Criar lote
          |
          v
 Validar dados do lote
          |
          v
     Salvar lote
```

### 5.2. Fluxo de geração de cobrança

O serviço `ServicoCobranca.gerar_cobranca()` é responsável por gerar uma cobrança associada a uma inscrição.

**Etapas e validações:**

1. Recebe a inscrição e os parâmetros relacionados à categoria e ao lote.
2. Verifica se a inscrição está na lista de espera.
3. Verifica se o evento possui cobrança aplicável.
4. Verifica se já existe uma cobrança pendente para a inscrição.
5. Trata uma cobrança pendente que já esteja vencida.
6. Verifica se a categoria e o lote pertencem ao evento da inscrição.
7. Quando aplicável, seleciona um lote ativo e vigente.
8. Verifica a disponibilidade de vagas.
9. Calcula o valor da cobrança.
10. Define o prazo de vencimento.
11. Persiste a cobrança com status `PENDENTE`.

```text
Inscrição
    |
    v
Verificar lista de espera
    |
    v
Verificar cobrança aplicável
    |
    v
Verificar cobrança pendente existente
    |
    v
Validar categoria e lote
    |
    v
Verificar vigência e disponibilidade
    |
    v
Calcular valor e vencimento
    |
    v
Criar cobrança PENDENTE
```

**Observação técnica:** a implementação de geração de cobrança pelo serviço está definida. Entretanto, a integração da operação de criação exposta pela `CobrancaViewSet` precisa ser conferida em conjunto com o serializer utilizado pela view, pois foram identificadas divergências entre os campos esperados pela view e os disponibilizados pelo `CobrancaSerializer`.

### 5.3. Fluxo de processamento de pagamento

O processamento é realizado por `ServicoPagamento.processar_pagamento()`.

**Etapas:**

1. O participante solicita o pagamento de uma cobrança.
2. A view valida os dados enviados, incluindo o método de pagamento.
3. O serviço verifica se a cobrança já foi paga.
4. Verifica se a inscrição está apta ao pagamento.
5. Verifica se a cobrança está vencida.
6. Cria um registro de pagamento com status `PENDENTE`.
7. Atualiza o status para `PROCESSANDO`.
8. Encaminha a operação ao gateway.
9. Recebe o resultado do processamento.
10. Atualiza o registro de pagamento com o status e os dados retornados.
11. Se aprovado, atualiza a cobrança e a inscrição.
12. Quando aplicável, atualiza a disponibilidade do lote e envia uma notificação.

```text
Participante
     |
     v
Solicitar pagamento
     |
     v
Validar cobrança e inscrição
     |
     v
Verificar vencimento
     |
     v
Criar Pagamento PENDENTE
     |
     v
Atualizar para PROCESSANDO
     |
     v
Enviar ao gateway
     |
     v
Receber resultado
     |
     v
Atualizar status
     |
     +----------------------+
     |                      |
     v                      v
  APROVADO              RECUSADO
     |                      |
     v                      v
Cobrança PAGA          Registrar recusa
     |
     v
Confirmar inscrição
     |
     v
Atualizar vagas do lote
     |
     v
Notificar participante
```

O fluxo utiliza os estados definidos em `StatusPagamento`, respeitando as transições permitidas pelo modelo `Pagamento`.

### 5.4. Fluxo de confirmação por webhook

O webhook permite receber notificações externas relacionadas a uma transação de pagamento.

**Etapas:**

1. O gateway envia uma requisição para o endpoint de webhook.
2. A view verifica se o segredo de integração está configurado.
3. Compara o segredo recebido com o segredo armazenado nas configurações.
4. Valida o conteúdo da requisição por meio do `WebhookPagamentoSerializer`.
5. O serviço localiza o pagamento pelo identificador da transação.
6. Atualiza o estado do pagamento conforme a notificação.
7. Quando aprovado, confirma a cobrança e a inscrição.
8. Quando aplicável, atualiza a disponibilidade do lote e registra a comunicação.

A validação do segredo utiliza comparação segura por meio de `hmac.compare_digest`.

**Segurança:** se o segredo não estiver configurado, o endpoint retorna erro de serviço indisponível. Se o segredo recebido for inválido, a requisição é rejeitada.

### 5.5. Fluxo de concessão de isenção

A isenção pode ser total ou parcial e depende da autorização de um organizador ou administrador.

**Etapas:**

1. O usuário autorizado solicita a concessão da isenção.
2. A view verifica sua autorização sobre o evento.
3. O serializer valida o tipo, o motivo e os valores do desconto.
4. O serviço verifica se a cobrança pode receber a isenção.
5. O registro de isenção é criado ou atualizado.
6. O desconto é aplicado à cobrança.
7. Se o valor final for zero, a cobrança passa para `PAGA`.
8. No caso de quitação por isenção, a inscrição é confirmada, a disponibilidade do lote é atualizada quando aplicável e o participante é notificado.

```text
Organizador / Administrador
          |
          v
Solicitar isenção
          |
          v
Validar autorização
          |
          v
Validar dados do desconto
          |
          v
Verificar cobrança
          |
          v
Criar ou atualizar isenção
          |
          v
Aplicar desconto
          |
          v
Valor final = 0?
      /       \
    Sim       Não
     |         |
     v         v
Cobrança     Manter valor
   PAGA       restante
     |
     v
Confirmar inscrição
     |
     v
Atualizar lote e notificar
```

### 5.6. Fluxo de solicitação e aprovação de reembolso

O processo de reembolso é dividido em solicitação e análise administrativa.

#### Solicitação

1. O participante solicita o reembolso de um pagamento.
2. A API verifica se o usuário possui acesso ao pagamento.
3. O serviço verifica se o pagamento está aprovado.
4. Verifica se já existe um reembolso associado.
5. Valida o valor solicitado.
6. Cria o registro de reembolso com status `SOLICITADO`.

A solicitação não executa imediatamente o estorno no gateway.

#### Aprovação

1. O organizador ou administrador acessa a solicitação.
2. O sistema verifica sua autorização para analisar o reembolso.
3. O serviço registra o estado `PROCESSANDO`.
4. A operação é enviada ao gateway.
5. O resultado é avaliado.
6. Em caso de sucesso, o reembolso passa para `CONCLUIDO`.
7. O sistema atualiza o pagamento e, conforme o valor reembolsado, mantém ou cancela a cobrança e a inscrição.

#### Reembolso parcial

Quando o reembolso é parcial:
- O pagamento passa para `PARCIALMENTE_REEMBOLSADO`.
- A cobrança permanece preservada.
- A inscrição não é cancelada automaticamente pelo fluxo de reembolso integral.

#### Reembolso integral

Quando o reembolso é integral:
- O pagamento passa para `REEMBOLSADO`.
- A cobrança é cancelada.
- A inscrição é cancelada.
- A disponibilidade do lote é devolvida, quando aplicável.
- O processamento da fila de espera é acionado.
- O participante é notificado.

```text
Participante
     |
     v
Solicitar reembolso
     |
     v
Validar pagamento e valor
     |
     v
Criar reembolso SOLICITADO
     |
     v
Organizador / Administrador
     |
     v
Analisar solicitação
     |
     v
Aprovar
     |
     v
Reembolso PROCESSANDO
     |
     v
Enviar ao gateway
     |
     v
Resultado do gateway
     |
     +----------------------+
     |                      |
     v                      v
 Sucesso                 Falha
     |                      |
     v                      v
 CONCLUIDO              Permanece em
     |                  PROCESSANDO
     v
Reembolso parcial ou integral?
     |
     +----------------------+
     |                      |
     v                      v
  Parcial                Integral
     |                      |
     v                      v
Pagamento              Pagamento
parcialmente            reembolsado
reembolsado                 |
                            v
                      Cancelar cobrança
                      e inscrição
                            |
                            v
                      Liberar vaga e
                      processar fila
```

**Tratamento de falhas:** quando o gateway apresenta uma falha ou ocorre uma exceção durante o processamento, o reembolso permanece em `PROCESSANDO`, com informações que permitem uma reconciliação posterior. O estado não deve ser interpretado automaticamente como uma confirmação de estorno.

### 5.7. Fluxo de recusa de reembolso

A recusa é uma operação administrativa independente da aprovação.

**Etapas:**

1. O organizador ou administrador seleciona uma solicitação.
2. A view verifica a autorização para análise.
3. O serviço registra a recusa.
4. O reembolso passa para `RECUSADO`.
5. O motivo da análise pode ser registrado no campo `motivo_analise`.

A recusa não deve executar uma operação de estorno no gateway.

### 5.8. Fluxo de geração e download de certificados

O módulo disponibiliza funcionalidades para gerar e baixar certificados em PDF.

**Geração:**

1. O organizador ou administrador solicita a geração do certificado.
2. O sistema verifica a autorização.
3. Verifica se o certificado está disponível para emissão.
4. Gera o documento PDF com as informações do participante, evento, carga horária, data e código de autenticação.
5. Salva o arquivo no campo `arquivo`.
6. Disponibiliza o certificado para download.

**Download:**

1. O usuário solicita o download.
2. O sistema verifica a autorização de acesso.
3. Confere se o certificado está disponível e se existe um arquivo associado.
4. Retorna o PDF para o cliente.

A geração do arquivo utiliza a biblioteca ReportLab.

### 5.9. Fluxo de notificações

O serviço `ServicoNotificacao.notificar_participante()` centraliza a criação e o envio das comunicações.

**Etapas:**

1. O serviço recebe o destinatário, o assunto, a mensagem e o canal.
2. Cria um registro na entidade `Comunicacao`.
3. Quando o canal é e-mail e existe um endereço eletrônico disponível, tenta realizar o envio.
4. Se o envio ocorrer normalmente, atualiza o registro como enviado e preenche a data de envio.
5. Em caso de falha no envio de e-mail, a exceção é tratada de forma silenciosa pela configuração `fail_silently=True`.

O modelo também permite registrar os canais SMS e WhatsApp, mas não foi identificada uma integração efetiva de envio para esses canais na implementação analisada.

### 5.10. Fluxo de relatórios financeiros

A classe `RelatorioFinanceiroEventoView` disponibiliza indicadores e exportações financeiras por evento.

**Etapas:**

1. O usuário autenticado solicita o relatório de um evento.
2. A API verifica se o usuário é organizador autorizado ou administrador.
3. O sistema consulta os pagamentos e as informações financeiras relacionadas.
4. Calcula os indicadores do evento.
5. Identifica o formato solicitado.
6. Gera a resposta no formato correspondente.

Os formatos disponíveis são:

| Formato | Resultado |
|---|---|
| JSON | Retorno estruturado com indicadores financeiros. |
| CSV | Arquivo tabular para análise em planilhas. |
| XLSX | Planilha eletrônica do Excel. |

Entre os indicadores disponibilizados estão:
- Valor bruto;
- Valor reembolsado;
- Valor líquido;
- Valor pendente;
- Quantidade de pagamentos;
- Distribuição por método de pagamento;
- Vendas por lote.

O formato é informado pelo parâmetro `formato`, com os valores `json`, `csv` ou `xlsx`.

### 5.11. Fluxo de expiração de cobranças

A expiração de cobranças vencidas é realizada pelo comando de gerenciamento `expirar_cobrancas`.

**Etapas:**

1. O comando é executado pelo ambiente de gerenciamento do Django.
2. O sistema identifica cobranças pendentes cujo vencimento foi alcançado.
3. As cobranças identificadas são atualizadas para `EXPIRADA`.
4. Os registros permanecem armazenados para consulta e histórico.

O comando pode ser executado manualmente ou agendado externamente.

No ambiente Windows, foi criado o arquivo `executar_expiracao_pagamentos.bat`, que executa:

```bat
@echo off
cd /d "%~dp0"

py manage.py expirar_cobrancas
```

Para automatizar a rotina, o arquivo pode ser configurado no Agendador de Tarefas do Windows, com a frequência desejada.

**Importante:** a existência do comando e do arquivo `.bat` não significa que o agendamento automático já esteja ativo. A execução periódica depende da configuração efetiva no ambiente.

## 6. Endpoints e operações disponibilizadas

A tabela apresenta os endpoints relativos ao conjunto de URLs do módulo. O prefixo global depende da configuração de inclusão das rotas no projeto.

| Recurso | Método | Endpoint relativo | Operação |
|---|---|---|---|
| Categorias de preço | GET | `/categorias-preco/` | Listar categorias. |
| Categorias de preço | POST | `/categorias-preco/` | Criar categoria. |
| Categorias de preço | GET | `/categorias-preco/{id}/` | Consultar categoria. |
| Categorias de preço | PUT/PATCH | `/categorias-preco/{id}/` | Atualizar categoria. |
| Categorias de preço | DELETE | `/categorias-preco/{id}/` | Excluir categoria. |
| Lotes | GET | `/lotes/` | Listar lotes. |
| Lotes | POST | `/lotes/` | Criar lote. |
| Lotes | GET | `/lotes/{id}/` | Consultar lote. |
| Lotes | PUT/PATCH | `/lotes/{id}/` | Atualizar lote. |
| Lotes | DELETE | `/lotes/{id}/` | Excluir lote. |
| Cobranças | GET | `/cobrancas/` | Listar cobranças. |
| Cobranças | POST | `/cobrancas/` | Operação de criação exposta pela view; integração pendente de validação técnica. |
| Cobranças | GET | `/cobrancas/{id}/` | Consultar cobrança. |
| Cobranças | POST | `/cobrancas/{id}/pagar/` | Processar pagamento. |
| Cobranças | POST | `/cobrancas/{id}/conceder-isencao/` | Conceder isenção. |
| Pagamentos | GET | `/pagamentos/` | Listar pagamentos. |
| Pagamentos | GET | `/pagamentos/{id}/` | Consultar pagamento. |
| Pagamentos | POST | `/pagamentos/{id}/solicitar-reembolso/` | Solicitar reembolso. |
| Reembolsos | GET | `/reembolsos/` | Listar reembolsos. |
| Reembolsos | GET | `/reembolsos/{id}/` | Consultar reembolso. |
| Reembolsos | POST | `/reembolsos/{id}/aprovar/` | Aprovar reembolso. |
| Reembolsos | POST | `/reembolsos/{id}/recusar/` | Recusar reembolso. |
| Certificados | GET | `/certificados/` | Listar certificados. |
| Certificados | GET | `/certificados/{id}/` | Consultar certificado. |
| Certificados | POST | `/certificados/{id}/gerar-pdf/` | Gerar PDF. |
| Certificados | GET | `/certificados/{id}/download/` | Baixar PDF. |
| Webhook | POST | `/pagamentos/webhook/` | Receber notificação do gateway. |
| Relatórios | GET | `/eventos/{evento_id}/relatorio-financeiro/` | Consultar ou exportar relatório financeiro. |

Para relatórios, os formatos são selecionados pelo parâmetro de consulta `formato`, aceitando `json`, `csv` e `xlsx`.

**Observações sobre as rotas:**
- Os endpoints acima são relativos ao conjunto de URLs do módulo.
- O prefixo completo deve ser confirmado na configuração principal de URLs do projeto.
- O método `validar` identificado na view de certificados não foi encontrado como uma rota pública registrada no arquivo `pagamentos/urls.py` analisado. Por isso, não foi incluído na tabela.
- A operação de criação de cobrança exposta pela `CobrancaViewSet` deve ser revisada junto ao serializer utilizado antes de ser considerada uma integração validada.

## 7. Segurança e integridade operacional

A arquitetura utiliza diferentes mecanismos para proteger as operações e os dados financeiros.

### 7.1. Autorização por evento e propriedade

As permissões verificam se o usuário é proprietário do objeto, representante do evento, organizador autorizado ou administrador.

As operações administrativas de escrita exigem autorização adequada.

### 7.2. Proteção do webhook

O webhook exige um segredo configurado no ambiente do servidor.

A comparação do segredo é realizada com `hmac.compare_digest`, reduzindo riscos associados à comparação direta de valores sensíveis.

### 7.3. Transições de status

O modelo `Pagamento` controla as transições permitidas entre os estados de pagamento, evitando alterações arbitrárias no ciclo de processamento.

### 7.4. Operações transacionais

Os serviços utilizam mecanismos transacionais do Django nas operações que exigem consistência entre diferentes registros.

O processamento de reembolsos separa a alteração inicial do estado e a comunicação com o gateway, permitindo registrar situações em que o resultado externo precisa ser reconciliado.

### 7.5. Integridade dos relacionamentos

As restrições de unicidade e os comportamentos `CASCADE`, `PROTECT` e `SET_NULL` ajudam a preservar a consistência dos dados relacionados às operações financeiras.

## 8. Pontos técnicos que exigem validação

Durante a análise do código, foram identificados pontos que precisam ser conferidos na versão final do repositório:

1. **Criação de cobranças:** a implementação de `CobrancaViewSet.create()` apresenta divergências entre os campos utilizados pela view e os campos definidos no `CobrancaSerializer` e no modelo `Cobranca`. É necessário confirmar a implementação efetivamente utilizada.
2. **Recusa de reembolso:** a view chama `ServicoPagamento.recusar_reembolso()`. A definição desse método precisa ser conferida na versão atual de `services.py`, pois o trecho analisado anteriormente apresentou uma inconsistência de indentação.
3. **Validação de certificados:** o método `validar` aparece na view, mas não foi identificado como ação registrada nas URLs analisadas.
4. **Dependências de exportação:** a geração de arquivos XLSX e PDF depende das bibliotecas correspondentes, que devem estar corretamente declaradas e instaladas no ambiente.
5. **Agendamento de expiração:** o comando existe, mas a execução automática depende da configuração do Agendador de Tarefas ou de outro mecanismo externo.

Esses pontos devem ser resolvidos ou confirmados antes de considerar todas as operações descritas como integralmente validadas em produção.

## 9. Considerações finais

A arquitetura do módulo de pagamentos organiza as responsabilidades em camadas e centraliza as principais regras de negócio nos serviços.

A separação entre views, serializers, permissões, serviços e modelos favorece a manutenção, a reutilização de código e a realização de testes.

Os fluxos de cobrança, pagamento, isenção e reembolso estão relacionados às entidades de inscrição, evento e usuário, enquanto certificados, notificações e relatórios complementam as funcionalidades administrativas e operacionais.

A documentação dos pontos técnicos pendentes também permite orientar as próximas revisões e evitar que comportamentos ainda não confirmados sejam tratados como funcionalidades definitivamente validadas.