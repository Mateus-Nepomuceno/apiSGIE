# Histórico de Alterações e Decisões Técnicas — Módulo de Pagamentos

## 1. Introdução

Este documento registra as principais alterações, correções e decisões técnicas relacionadas ao módulo de Pagamentos do Sistema de Gestão Integrada de Eventos (SGIE), desenvolvido pela Squad 5.

Seu objetivo é preservar o histórico de evolução do módulo, documentar as motivações das decisões adotadas e facilitar a compreensão das mudanças realizadas durante o desenvolvimento e a validação.

O histórico está organizado por funcionalidade e problema tratado. As datas e identificadores específicos de commits devem ser complementados conforme o histórico oficial do repositório.

## 2. Escopo das alterações

As atividades documentadas concentram-se no diretório `pagamentos/` e nos arquivos de configuração e documentação diretamente necessários à execução desse módulo.

As integrações com Eventos, Inscrições e Usuários são descritas do ponto de vista de pagamentos, sem representar alterações nesses módulos.

## 3. Histórico funcional e técnico

### 3.1. Gestão de categorias de preço e lotes

**Objetivo:** permitir a configuração dos valores de inscrição por categoria e lote.

Foram trabalhadas regras para:

- Criar e administrar categorias de preço;
- Associar lotes às categorias;
- Definir preços e períodos de vigência;
- Controlar quantidade total e disponibilidade;
- Validar a relação entre lote, categoria e evento;
- Impedir operações administrativas sem autorização.

**Decisão técnica:** manter categorias e lotes como entidades distintas, permitindo que diferentes lotes sejam associados a uma categoria de preço.

### 3.2. Geração e controle de cobranças

**Objetivo:** registrar os valores devidos pelas inscrições e controlar seus vencimentos.

Foram trabalhadas regras para:

- Gerar cobranças vinculadas às inscrições;
- Calcular valores a partir de eventos e lotes;
- Impedir cobranças para inscrições em lista de espera;
- Impedir cobranças para eventos gratuitos;
- Evitar múltiplas cobranças pendentes para uma mesma inscrição;
- Expirar cobranças vencidas;
- Validar a associação entre categoria, lote e evento.

**Decisão técnica:** utilizar uma restrição condicional no banco de dados para impedir mais de uma cobrança pendente por inscrição.

A restrição é identificada como:

`uniq_cobranca_pendente_por_inscricao`

### 3.3. Expiração de cobranças

**Objetivo:** impedir que cobranças vencidas permaneçam indefinidamente disponíveis para pagamento.

Foi desenvolvido o comando de gerenciamento:

```powershell
py manage.py expirar_cobrancas
```

Também foi criado o arquivo:

`executar_expiracao_pagamentos.bat`

O arquivo permite executar o comando a partir do diretório do projeto.

**Decisão operacional:** utilizar um mecanismo externo de agendamento, como o Agendador de Tarefas do Windows, para executar a rotina periodicamente.

O comando foi testado manualmente. O agendamento automático depende de configuração e validação no ambiente de execução.

### 3.4. Processamento de pagamentos

**Objetivo:** centralizar o processamento financeiro e manter a consistência entre pagamento, cobrança e inscrição.

Foi adotada uma camada de serviços responsável por:

- Validar a situação da cobrança;
- Verificar a elegibilidade da inscrição;
- Encaminhar a operação ao gateway;
- Registrar identificadores e informações da transação;
- Atualizar o estado do pagamento;
- Confirmar a cobrança e a inscrição quando o pagamento é aprovado;
- Atualizar a disponibilidade do lote;
- Acionar notificações relacionadas ao resultado.

**Decisão técnica:** utilizar a interface `GatewayPagamento` para separar as regras de negócio da implementação específica do provedor financeiro.

A implementação `GatewaySimulado` permite validar os fluxos sem realizar transações financeiras reais.

### 3.5. Proteção das transições de pagamento

**Objetivo:** impedir mudanças incompatíveis entre os estados financeiros.

Foi implementado o controle de transições válidas no modelo `Pagamento`.

As mudanças de estado passam pelo método `atualizar_status()`, que verifica se a transição solicitada é permitida.

**Decisão técnica:** centralizar as regras de transição no modelo, evitando que diferentes partes da aplicação alterem livremente o estado financeiro.

### 3.6. Proteção do webhook

**Objetivo:** impedir que notificações externas não autorizadas alterem o estado dos pagamentos.

Foi implementada a validação de um segredo compartilhado configurado pela variável `WEBHOOK_SECRET`.

A comparação utiliza `hmac.compare_digest`.

O endpoint rejeita requisições quando:
- O segredo não está configurado;
- O segredo enviado é inválido.

**Decisão técnica:** permitir o recebimento de notificações sem autenticação convencional de usuário, mantendo uma validação própria por segredo compartilhado.

### 3.7. Isenções de pagamento

**Objetivo:** permitir a concessão de descontos totais ou parciais.

Foram implementadas regras para:

- Isenção total;
- Desconto percentual;
- Desconto por valor fixo;
- Validação de valores;
- Associação da isenção à cobrança;
- Registro do responsável pela aprovação;
- Confirmação da inscrição quando o valor final é zero.

**Decisão técnica:** manter a isenção como entidade própria, com relacionamento um para um com a cobrança.

### 3.8. Reembolsos

**Objetivo:** permitir a solicitação e análise administrativa de devoluções financeiras.

O fluxo foi estruturado em etapas:

1. Solicitação pelo usuário;
2. Validação do pagamento original;
3. Verificação do valor solicitado;
4. Análise administrativa;
5. Atualização para `PROCESSANDO`;
6. Comunicação com o gateway;
7. Registro da conclusão ou necessidade de reconciliação.

**Decisão técnica:** separar a solicitação do reembolso de sua aprovação e execução financeira.

Essa separação evita que a simples solicitação provoque um estorno automático.

Também foram trabalhadas regras para distinguir reembolsos parciais e integrais.

No reembolso parcial, a inscrição não deve ser cancelada automaticamente pelo fluxo de reembolso integral.

No reembolso integral, a cobrança e a inscrição são canceladas, a disponibilidade do lote é atualizada e a fila de espera pode ser acionada.

### 3.9. Geração de certificados

**Objetivo:** disponibilizar certificados de participação em formato PDF.

Foi implementada a geração de documentos utilizando ReportLab.

O processo considera:
- Participante;
- Evento;
- Carga horária;
- Data de emissão;
- Código de autenticação.

Também foram trabalhadas as operações de geração e download, com validação de disponibilidade e autorização.

**Decisão técnica:** armazenar o arquivo gerado no campo `arquivo` da entidade `Certificado`.

### 3.10. Relatórios financeiros

**Objetivo:** permitir que organizadores e administradores acompanhem os resultados financeiros dos eventos.

Foram trabalhadas métricas como:

- Valor bruto;
- Valores reembolsados;
- Valor líquido;
- Valores pendentes;
- Quantidade de pagamentos;
- Distribuição por método de pagamento;
- Vendas por lote.

Também foi implementada a exportação nos formatos JSON, CSV e XLSX.

**Decisão técnica:** concentrar a geração do relatório em uma operação autorizada por evento, com suporte a diferentes formatos de saída.

### 3.11. Comunicações

**Objetivo:** registrar comunicações relacionadas às operações do módulo.

A entidade `Comunicacao` permite associar destinatários, certificados, canais, assuntos, mensagens e informações de envio.

O serviço de notificação utiliza o mecanismo de e-mail do Django.

**Ponto de atenção:** SMS e WhatsApp aparecem como opções de canal no modelo, mas não foi identificada uma integração efetiva de envio desses canais no código analisado.

## 4. Correções e problemas tratados

Durante a análise e validação do módulo, foram relatadas correções relacionadas aos seguintes problemas:

| Problema identificado | Tratamento realizado ou relatado |
|---|---|
| Permissões de escrita em categorias e lotes | Regras de autorização revisadas |
| Proteção do webhook | Validação de segredo compartilhado |
| Associação de lote e categoria a eventos diferentes | Validações de vínculo entre entidades |
| Inscrição em lista de espera gerando cobrança | Regra de bloqueio no serviço de cobrança |
| Múltiplas cobranças pendentes | Restrição condicional e validação de serviço |
| Reembolso parcial cancelando inscrição integralmente | Separação dos efeitos do reembolso parcial e integral |
| Expiração de cobranças vencidas | Comando de gerenciamento criado |
| Falhas durante aprovação de reembolso | Estado `PROCESSANDO` mantido para reconciliação |

Os tratamentos acima refletem as alterações e resultados relatados durante o processo de revisão. A associação de cada correção a um commit específico deve ser feita com base no histórico do Git.

## 5. Decisões arquiteturais

As principais decisões técnicas identificadas são:

| Decisão | Justificativa |
|---|---|
| Separação entre models, serializers, views, permissions e services | Organizar responsabilidades e facilitar manutenção |
| Centralização das regras financeiras em serviços | Evitar duplicação de lógica nas views |
| Abstração de gateway | Permitir substituir a implementação simulada por um provedor real |
| Controle de transições de pagamento | Preservar a consistência dos estados financeiros |
| Restrição condicional para cobrança pendente | Proteger a integridade mesmo em operações concorrentes |
| Reembolso com análise administrativa | Evitar estornos automáticos sem autorização |
| Certificados em PDF | Disponibilizar comprovantes de participação em formato portátil |
| Exportação em diferentes formatos | Facilitar análise e utilização dos dados financeiros |
| Comando independente de expiração | Permitir execução manual ou agendada |

## 6. Pendências técnicas identificadas

Durante a análise de arquivos do módulo, foram identificados pontos que precisam ser confirmados na versão final do repositório.

### 6.1. Criação de cobranças

Existe uma possível divergência entre a implementação de `CobrancaViewSet.create()` e os campos disponibilizados pelo serializer utilizado.

É necessário confirmar o contrato efetivo da operação e validar a criação da cobrança pela API.

### 6.2. Recusa de reembolso

A estrutura apresentada de `ServicoPagamento.recusar_reembolso()` precisa ser conferida em relação à chamada realizada pela view.

É necessário confirmar a definição do método na classe e validar o fluxo de recusa por teste.

### 6.3. Validação de certificados

Foi identificado um método de validação de certificado, mas não foi localizada uma rota explícita correspondente no arquivo `pagamentos/urls.py` analisado.

A disponibilização dessa funcionalidade precisa ser confirmada.

### 6.4. Dependências de PDF e XLSX

A análise anterior do `requirements.txt` não identificou ReportLab e openpyxl.

É necessário confirmar a inclusão dessas dependências no arquivo de requisitos e suas versões.

### 6.5. Gateway de produção

A implementação analisada utiliza um gateway simulado.

A integração com um provedor financeiro real permanece como etapa necessária antes da realização de transações em produção.

### 6.6. Agendamento automático

O comando de expiração foi testado manualmente e o arquivo `.bat` foi criado.

A configuração e a validação do agendamento automático ainda dependem do ambiente de implantação.

## 7. Histórico de versões

A tabela abaixo oferece um modelo para registrar as versões futuras do módulo.

| Versão | Data | Alteração | Responsável |
|---|---|---|---|
| 1.0.0 | A preencher | Consolidação inicial da documentação e funcionalidades do módulo | Squad 5 |
| — | — | — | — |

As datas e versões devem refletir o histórico real do repositório e não devem ser preenchidas com informações presumidas.

## 8. Relação com o histórico do Git

Para manter a rastreabilidade das alterações, recomenda-se associar cada evolução relevante ao respectivo commit.

Comandos úteis:

Consultar os commits recentes:

```powershell
git log --oneline -20
```

Consultar o histórico de um arquivo:

```powershell
git log --oneline -- pagamentos/
```

Consultar as alterações de um commit:

```powershell
git show --stat ID_DO_COMMIT
```

Consultar o estado atual do repositório:

```powershell
git status
```

Os identificadores dos commits devem ser inseridos neste documento somente após conferência do histórico real.

## 9. Considerações finais

O histórico de alterações e decisões técnicas permite compreender a evolução do módulo de pagamentos e as justificativas das principais escolhas de implementação.

A separação entre regras de negócio, autorização e integração financeira contribui para a organização do código e facilita a manutenção.

As pendências identificadas devem ser acompanhadas até sua resolução ou formalização, garantindo que a documentação represente corretamente o estado do módulo e não confunda funcionalidades implementadas com melhorias futuras.