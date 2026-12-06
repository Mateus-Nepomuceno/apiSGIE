# Testes e Validação — Módulo de Pagamentos

## 1. Introdução

Este documento apresenta a estratégia de testes e validação do módulo de Pagamentos do Sistema de Gestão Integrada de Eventos (SGIE), desenvolvido pela Squad 5.

O objetivo é registrar os principais cenários de teste, os comportamentos esperados, os critérios de aceitação e os pontos que precisam de validação antes da disponibilização do módulo em ambiente de produção.

A validação considera as regras de negócio, as permissões de acesso, a integridade dos dados, o processamento financeiro e as integrações com os demais módulos do SGIE.

## 2. Objetivos dos testes

Os testes têm como objetivos:

- Verificar se as funcionalidades do módulo atendem aos requisitos definidos;
- Validar as regras de negócio de cobranças, pagamentos e reembolsos;
- Garantir o isolamento dos dados entre participantes e eventos;
- Verificar as permissões de participantes, organizadores e administradores;
- Validar o processamento de notificações externas;
- Identificar inconsistências em operações financeiras;
- Verificar a geração e o acesso a relatórios e certificados;
- Reduzir o risco de regressões após alterações no código.

## 3. Estratégia de testes

A validação do módulo deve contemplar diferentes níveis de teste.

### 3.1. Testes unitários

Verificam métodos e regras de negócio isoladamente.

Exemplos:
- Validação de transições de status;
- Cálculo de descontos e isenções;
- Validação de valores de reembolso;
- Verificação de vencimento de cobranças;
- Cálculo de valores financeiros.

### 3.2. Testes de integração

Verificam a interação entre serviços, modelos e módulos relacionados.

Exemplos:
- Geração de cobrança vinculada a uma inscrição;
- Confirmação de inscrição após pagamento aprovado;
- Atualização de disponibilidade de lote;
- Processamento de reembolso e cancelamento de inscrição;
- Acionamento da fila de espera após liberação de vaga.

### 3.3. Testes de API

Verificam os endpoints disponibilizados pelo Django REST Framework.

Exemplos:
- Criação e consulta de categorias e lotes;
- Consulta de cobranças;
- Processamento de pagamentos;
- Solicitação e análise de reembolsos;
- Recebimento de webhook;
- Geração e download de certificados;
- Exportação de relatórios financeiros.

### 3.4. Testes de autorização

Verificam se cada perfil pode executar apenas as operações permitidas.

Exemplos:
- Participante acessando apenas os próprios registros;
- Organizador administrando os recursos do evento autorizado;
- Organizador sem acesso administrativo a outro evento;
- Administrador executando operações administrativas.

## 4. Cenários de teste por funcionalidade

### 4.1. Categorias de preço e lotes

| ID | Cenário | Resultado esperado |
|---|---|---|
| CAT-01 | Criar categoria para evento autorizado | Categoria criada |
| CAT-02 | Criar categoria sem autorização | Operação negada |
| CAT-03 | Consultar categorias por evento | Apenas registros correspondentes ao filtro |
| CAT-04 | Criar lote com dados válidos | Lote criado |
| CAT-05 | Criar lote com data final anterior à inicial | Validação rejeitada |
| CAT-06 | Definir disponibilidade superior à quantidade total | Validação rejeitada |
| CAT-07 | Associar lote a categoria de outro evento | Operação rejeitada |
| CAT-08 | Alterar lote sem autorização | Operação negada |

### 4.2. Cobranças

| ID | Cenário | Resultado esperado |
|---|---|---|
| COB-01 | Gerar cobrança para inscrição elegível | Cobrança criada |
| COB-02 | Gerar cobrança para inscrição em lista de espera | Operação rejeitada |
| COB-03 | Gerar cobrança para evento gratuito | Operação rejeitada |
| COB-04 | Gerar segunda cobrança pendente para a mesma inscrição | Operação rejeitada |
| COB-05 | Gerar cobrança com lote indisponível | Operação rejeitada |
| COB-06 | Gerar cobrança com categoria de outro evento | Operação rejeitada |
| COB-07 | Gerar cobrança após vencimento da anterior | Cobrança anterior tratada conforme regra de expiração |
| COB-08 | Consultar cobrança de outro participante | Acesso negado |
| COB-09 | Tentar excluir lote utilizado por cobrança | Exclusão protegida pela integridade referencial |

### 4.3. Isenções

| ID | Cenário | Resultado esperado |
|---|---|---|
| ISE-01 | Conceder isenção total | Valor final da cobrança igual a zero |
| ISE-02 | Conceder isenção parcial por percentual | Desconto calculado corretamente |
| ISE-03 | Conceder isenção parcial por valor fixo | Desconto aplicado corretamente |
| ISE-04 | Conceder isenção parcial sem valor ou percentual positivo | Validação rejeitada |
| ISE-05 | Conceder isenção em cobrança já paga | Operação rejeitada |
| ISE-06 | Conceder isenção sem autorização administrativa | Operação negada |
| ISE-07 | Conceder isenção que zera a cobrança | Inscrição confirmada conforme regra do serviço |

### 4.4. Pagamentos

| ID | Cenário | Resultado esperado |
|---|---|---|
| PAG-01 | Processar pagamento com dados válidos | Pagamento encaminhado ao gateway |
| PAG-02 | Processar pagamento de cobrança já paga | Operação rejeitada |
| PAG-03 | Processar pagamento de cobrança vencida | Cobrança expirada e pagamento não processado |
| PAG-04 | Processar pagamento de inscrição em lista de espera | Operação rejeitada |
| PAG-05 | Processar pagamento com cartão recusado pelo gateway simulado | Pagamento marcado como recusado |
| PAG-06 | Processar pagamento aprovado | Cobrança paga e inscrição confirmada |
| PAG-07 | Processar pagamento PIX no gateway simulado | Pagamento permanece em processamento |
| PAG-08 | Processar pagamento por boleto no gateway simulado | Pagamento permanece em processamento |
| PAG-09 | Atualizar status com transição inválida | Operação rejeitada |
| PAG-10 | Processar duas tentativas incompatíveis para uma cobrança | Regras de negócio devem impedir inconsistência |

### 4.5. Webhook

| ID | Cenário | Resultado esperado |
|---|---|---|
| WEB-01 | Enviar webhook com segredo válido | Requisição validada |
| WEB-02 | Enviar webhook com segredo inválido | HTTP 403 |
| WEB-03 | Enviar webhook sem segredo | Requisição rejeitada |
| WEB-04 | Executar webhook sem segredo configurado no servidor | HTTP 503 |
| WEB-05 | Enviar identificador de transação inexistente | Operação rejeitada |
| WEB-06 | Reenviar notificação com o mesmo status já registrado | Não deve duplicar efeitos |
| WEB-07 | Enviar notificação com transição incompatível | Operação deve ser tratada conforme as regras de status |

### 4.6. Reembolsos

| ID | Cenário | Resultado esperado |
|---|---|---|
| REE-01 | Solicitar reembolso de pagamento aprovado | Solicitação criada |
| REE-02 | Solicitar reembolso de pagamento não aprovado | Operação rejeitada |
| REE-03 | Solicitar reembolso com valor superior ao pagamento | Validação rejeitada |
| REE-04 | Solicitar segundo reembolso para o mesmo pagamento | Operação rejeitada |
| REE-05 | Aprovar reembolso sem autorização | Operação negada |
| REE-06 | Aprovar reembolso com sucesso no gateway | Reembolso concluído |
| REE-07 | Gateway retornar falha no estorno | Reembolso permanece em processamento para reconciliação |
| REE-08 | Gateway gerar exceção durante o estorno | Reembolso permanece em processamento para reconciliação |
| REE-09 | Concluir reembolso parcial | Pagamento marcado como parcialmente reembolsado |
| REE-10 | Concluir reembolso integral | Cobrança e inscrição canceladas conforme regra do serviço |
| REE-11 | Concluir reembolso integral com lote associado | Disponibilidade do lote atualizada e fila de espera acionada |

### 4.7. Certificados

| ID | Cenário | Resultado esperado |
|---|---|---|
| CER-01 | Gerar PDF de certificado disponível | Arquivo PDF gerado |
| CER-02 | Gerar certificado sem autorização administrativa | Operação negada |
| CER-03 | Gerar PDF para certificado indisponível | Operação rejeitada |
| CER-04 | Baixar certificado próprio disponível | Arquivo disponibilizado |
| CER-05 | Baixar certificado de outro participante | Acesso negado |
| CER-06 | Baixar certificado sem arquivo associado | Resposta de erro adequada |
| CER-07 | Validar código de autenticação | Resultado conforme a implementação da validação |

### 4.8. Relatórios financeiros

| ID | Cenário | Resultado esperado |
|---|---|---|
| REL-01 | Consultar relatório como organizador autorizado | Dados financeiros do evento apresentados |
| REL-02 | Consultar relatório como participante | Acesso negado |
| REL-03 | Consultar relatório de evento sem autorização | Acesso negado |
| REL-04 | Exportar relatório em JSON | Arquivo ou resposta JSON válida |
| REL-05 | Exportar relatório em CSV | Arquivo CSV válido |
| REL-06 | Exportar relatório em XLSX | Arquivo XLSX válido |
| REL-07 | Comparar métricas com os registros financeiros | Valores consistentes |

### 4.9. Expiração de cobranças

| ID | Cenário | Resultado esperado |
|---|---|---|
| EXP-01 | Executar comando com cobranças vencidas | Cobranças pendentes vencidas são expiradas |
| EXP-02 | Executar comando sem cobranças vencidas | Nenhuma cobrança indevida é alterada |
| EXP-03 | Executar comando novamente | Operação não deve causar efeitos indevidos |
| EXP-04 | Executar comando por meio do arquivo `.bat` | Comando Django é iniciado a partir do diretório do projeto |

## 5. Testes de autorização e isolamento

Além dos testes específicos por funcionalidade, o módulo deve ser validado quanto ao isolamento de informações.

Os principais critérios são:

- Um participante não pode consultar cobranças de outro participante;
- Um participante não pode consultar pagamentos de outro participante;
- Um participante não pode consultar reembolsos de outro participante;
- Um participante não pode baixar certificados pertencentes a outro participante;
- Um organizador só pode administrar os eventos para os quais possui autorização;
- Um usuário sem autenticação não pode acessar endpoints protegidos;
- Um participante não pode executar operações administrativas de pagamento ou reembolso.

Esses testes são importantes para identificar falhas de autorização tanto nas consultas individuais quanto nas listagens.

## 6. Testes já relatados durante a validação

Durante a análise e correção do módulo, foram relatados resultados positivos em diferentes funcionalidades.

| Área | Resultado relatado |
|---|---|
| Comando de expiração de cobranças | Execução manual testada |
| Fluxo de aprovação de reembolso | Testes de serviço e API relatados como aprovados |
| Falha durante processamento de reembolso | Comportamento de permanência em PROCESSANDO validado conforme relato |
| Exportação de relatórios | Classe de API testada como aprovada |
| Geração e download de certificados | Classe de API testada como aprovada |
| Isolamento e permissões de operações do módulo | Correções e testes relatados como aprovados em etapas anteriores |

**Importante:** esta seção registra os resultados informados durante a análise. Ela não substitui um relatório automatizado de execução nem representa uma execução independente de todos os cenários listados neste documento.

## 7. Pontos que ainda exigem validação

A análise do código identificou divergências e dependências que precisam ser conferidas antes de considerar o módulo completamente validado.

### 7.1. Criação de cobrança pela API

Foi identificada uma possível inconsistência entre `CobrancaViewSet.create()` e os campos disponibilizados pelo `CobrancaSerializer`.

O método da view acessa informações e atributos que não correspondem claramente ao serializer e ao modelo `Cobranca` analisados.

É necessário confirmar:
- Qual serializer deve ser utilizado na criação;
- Se a criação da inscrição faz parte do fluxo esperado;
- Se a geração da cobrança deve ocorrer nessa mesma operação;
- Se os campos enviados pela API correspondem ao contrato documentado.

### 7.2. Recusa de reembolso

Foi identificada uma divergência na estrutura apresentada de `ServicoPagamento.recusar_reembolso()` em relação à chamada realizada pela view.

É necessário conferir a versão atual do arquivo `services.py` e garantir que o método esteja definido corretamente na classe e que o teste da operação de recusa esteja aprovado.

### 7.3. Validação pública de certificado

Foi identificado um método de validação de certificado na view, mas não foi localizada uma rota explícita correspondente no arquivo `pagamentos/urls.py` analisado.

É necessário confirmar se a funcionalidade deve ser disponibilizada externamente e, nesse caso, validar sua rota, permissões e comportamento.

### 7.4. Dependências de exportação e PDF

A análise anterior do `requirements.txt` não identificou `reportlab` nem `openpyxl`.

É necessário confirmar se essas dependências foram adicionadas e se estão disponíveis no ambiente de instalação do projeto.

### 7.5. Gateway de pagamento

O serviço analisado utiliza `GatewaySimulado`.

Esse gateway permite testar os fluxos de processamento, aprovação e recusa, mas não representa uma integração financeira real.

Antes da produção, é necessário validar:
- Integração com o provedor financeiro escolhido;
- Credenciais e configurações do ambiente;
- Confirmação de pagamentos;
- Tratamento de falhas e indisponibilidade;
- Processamento de estornos;
- Reconciliação de transações.

### 7.6. Configuração de notificações

O envio de e-mail depende das configurações do ambiente Django.

É necessário validar o backend de e-mail utilizado, a entrega das mensagens e o registro de falhas.

Também deve ser confirmada a disponibilidade de integrações reais para SMS e WhatsApp, caso esses canais façam parte do escopo de entrega.

### 7.7. Agendamento da expiração

O comando `expirar_cobrancas` foi testado manualmente.

O arquivo `executar_expiracao_pagamentos.bat` foi criado para facilitar sua execução no Windows.

Ainda é necessário confirmar o agendamento efetivo no Agendador de Tarefas do Windows ou em mecanismo equivalente no ambiente de implantação.

## 8. Critérios de aceitação

O módulo poderá ser considerado validado quando:

1. Os requisitos funcionais estiverem cobertos por testes;
2. As regras de negócio forem respeitadas;
3. As operações financeiras mantiverem consistência entre cobrança, pagamento e inscrição;
4. As permissões impedirem acesso indevido;
5. O webhook rejeitar notificações inválidas;
6. As transições de status forem respeitadas;
7. Os reembolsos parciais e integrais produzirem os efeitos esperados;
8. Os relatórios apresentarem valores consistentes;
9. Os certificados forem gerados e disponibilizados somente a usuários autorizados;
10. As dependências e configurações necessárias estiverem disponíveis no ambiente;
11. As divergências técnicas identificadas forem resolvidas ou formalmente registradas;
12. O processo de expiração estiver operacional no ambiente de execução.

## 9. Considerações finais

A estratégia de testes do módulo de pagamentos deve priorizar a integridade financeira, a autorização de acesso e a consistência dos dados entre os módulos envolvidos.

Os cenários apresentados servem como referência para testes unitários, de integração, de API e de segurança.

Os resultados já relatados devem ser mantidos separados dos cenários ainda pendentes, garantindo transparência sobre o estágio real de validação do módulo.

A conclusão da validação depende da confirmação dos pontos técnicos identificados e da execução dos testes no ambiente de destino.