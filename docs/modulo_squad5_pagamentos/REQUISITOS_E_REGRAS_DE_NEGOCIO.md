# Requisitos e Regras de Negócio — Módulo de Pagamentos (Squad 5)

## 1. Introdução

Este documento apresenta os requisitos funcionais, requisitos não funcionais e regras de negócio do módulo de Pagamentos do Sistema de Gestão Integrada de Eventos (SGIE), desenvolvido pela Squad 5.

O objetivo é especificar as funcionalidades disponibilizadas pelo módulo, as condições que orientam seu funcionamento e as restrições aplicáveis às operações financeiras relacionadas aos eventos e às inscrições.

A especificação considera a implementação atual do módulo, distinguindo recursos existentes de integrações que ainda dependem de serviços externos.

## 2. Requisitos Funcionais

### RF01 — Gerenciar categorias de preço

O sistema deve permitir o cadastro, a consulta, a atualização e a exclusão de categorias de preço vinculadas aos eventos.

Cada categoria deve possuir nome, descrição e situação de atividade.

### RF02 — Gerenciar lotes

O sistema deve permitir o cadastro, a consulta, a atualização e a exclusão de lotes associados às categorias de preço.

Cada lote deve possuir nome, número, preço, quantidade total, disponibilidade, período de vigência e situação de atividade.

### RF03 — Consultar vigência e disponibilidade dos lotes

O sistema deve disponibilizar informações calculadas sobre a vigência dos lotes e a existência de vagas disponíveis.

### RF04 — Gerar cobranças

O sistema deve permitir a geração de cobranças associadas às inscrições, considerando o evento, a categoria de preço, o lote selecionado e as regras de disponibilidade.

### RF05 — Controlar vencimento de cobranças

O sistema deve registrar a data de vencimento das cobranças e identificar aquelas que ultrapassaram o prazo estabelecido.

### RF06 — Expirar cobranças vencidas

O sistema deve disponibilizar um comando de gerenciamento para expirar cobranças pendentes cujo vencimento tenha sido atingido.

Quando aplicável, a expiração também deve cancelar a inscrição pendente de pagamento e permitir o reprocessamento da fila de espera do evento.

### RF07 — Processar pagamentos

O sistema deve permitir iniciar o processamento de pagamentos utilizando os métodos disponibilizados:

- PIX;
- Cartão de crédito;
- Cartão de débito;
- Boleto.

### RF08 — Registrar informações de pagamento

O sistema deve armazenar o método utilizado, o valor, o estado da operação, o identificador da transação e os dados retornados pelo gateway de pagamento.

### RF09 — Receber notificações de pagamento

O sistema deve disponibilizar um endpoint para receber notificações de atualização de pagamentos por webhook, validando o segredo de autenticação configurado.

### RF10 — Conceder isenções

O sistema deve permitir que usuários autorizados concedam isenções totais ou parciais sobre cobranças, registrando o motivo e os dados do desconto aplicado.

### RF11 — Solicitar reembolsos

O sistema deve permitir que o participante solicite reembolso de um pagamento aprovado, informando o motivo e, opcionalmente, o valor desejado.

### RF12 — Analisar reembolsos

O sistema deve permitir que organizadores autorizados e administradores aprovem ou recusem solicitações de reembolso.

A análise deve registrar o responsável e, quando aplicável, o motivo da decisão.

### RF13 — Processar reembolsos

O sistema deve encaminhar reembolsos aprovados ao gateway de pagamento e registrar o resultado do processamento.

### RF14 — Gerar certificados

O sistema deve permitir a geração de certificados em formato PDF associados às inscrições, contendo os dados do participante, do evento, da carga horária, da emissão e do código de autenticação.

### RF15 — Disponibilizar certificados

O sistema deve permitir que participantes autorizados acessem seus próprios certificados e que organizadores e administradores autorizados realizem o download dos arquivos.

### RF16 — Registrar comunicações

O sistema deve permitir o registro de comunicações destinadas aos participantes, armazenando destinatário, canal, assunto, mensagem e situação de envio.

### RF17 — Enviar comunicações por e-mail

O sistema deve permitir o envio de comunicações por e-mail quando o canal selecionado for EMAIL e houver endereço eletrônico disponível para o destinatário.

### RF18 — Consultar relatórios financeiros

O sistema deve disponibilizar relatórios financeiros por evento, apresentando informações sobre arrecadação, reembolsos, valores líquidos, pagamentos, métodos utilizados e vendas por lote.

### RF19 — Exportar relatórios financeiros

O sistema deve permitir a exportação dos relatórios financeiros nos formatos CSV e XLSX, além da consulta em JSON.

## 3. Requisitos Não Funcionais

### RNF01 — Segurança de acesso

O acesso aos recursos protegidos do módulo deve exigir autenticação, respeitando as permissões atribuídas aos participantes, organizadores e administradores.

### RNF02 — Controle de autorização

As operações administrativas devem verificar a relação do usuário com o evento e sua autorização para executar a operação solicitada.

### RNF03 — Proteção do webhook

O endpoint de webhook deve validar o segredo compartilhado recebido no cabeçalho `X-Webhook-Secret`, utilizando comparação segura de valores.

### RNF04 — Integridade dos dados financeiros

As operações financeiras devem respeitar as validações de valores, estados e relacionamentos definidos nos modelos e serviços do módulo.

### RNF05 — Consistência transacional

Operações que alterem cobranças, pagamentos, inscrições ou reembolsos devem utilizar mecanismos transacionais para preservar a consistência dos dados.

### RNF06 — Rastreabilidade

O sistema deve registrar informações que permitam identificar as operações realizadas, seus responsáveis, datas e estados resultantes.

### RNF07 — Armazenamento de arquivos

Os certificados gerados devem ser armazenados por meio do sistema de arquivos configurado no Django, utilizando o diretório de mídia da aplicação.

### RNF08 — Exportação de dados

Os relatórios exportados devem apresentar os dados financeiros em formatos estruturados, preservando os valores e as informações correspondentes às operações registradas.

### RNF09 — Configuração por ambiente

Informações sensíveis, como o segredo do webhook, devem ser obtidas por configuração de ambiente, evitando valores secretos fixados diretamente no código.

### RNF10 — Manutenibilidade

A implementação deve manter separação entre modelos, serializers, views, permissões e serviços, favorecendo a organização e a evolução do módulo.

## 4. Regras de Negócio

### 4.1. Categorias de preço e lotes

**RN01.** Toda categoria de preço deve estar vinculada a um evento.

**RN02.** Todo lote deve estar vinculado a uma categoria de preço.

**RN03.** O preço de um lote não pode ser negativo.

**RN04.** A quantidade total de um lote deve ser maior que zero.

**RN05.** A quantidade disponível não pode ser superior à quantidade total.

**RN06.** A data de término do lote deve ser posterior à data de início.

**RN07.** Um lote somente é considerado vigente quando está ativo e o momento atual está dentro de seu período de vigência.

**RN08.** Um lote somente possui vagas quando sua quantidade disponível é maior que zero.

### 4.2. Cobranças

**RN09.** Uma cobrança deve estar associada a uma inscrição.

**RN10.** A categoria e o lote utilizados na geração de uma cobrança devem pertencer ao evento correspondente à inscrição.

**RN11.** Quando uma categoria é informada, o lote selecionado deve pertencer a essa categoria.

**RN12.** A geração de cobrança deve considerar a vigência e a disponibilidade do lote.

**RN13.** Inscrições em lista de espera não podem gerar cobranças pelo serviço de geração de cobrança.

**RN14.** Eventos gratuitos não devem gerar cobranças por meio do serviço de geração de cobrança.

**RN15.** O sistema não deve manter mais de uma cobrança com status PENDENTE para a mesma inscrição.

**RN16.** Uma cobrança pendente vencida deve ser marcada como EXPIRADA antes de uma nova cobrança ser gerada para a mesma inscrição.

**RN17.** A cobrança deve possuir data de vencimento definida. O serviço de geração utiliza três dias como prazo padrão quando nenhum prazo diferente é informado.

### 4.3. Expiração de cobranças

**RN18.** Uma cobrança pendente deve ser considerada vencida quando sua data de vencimento for menor ou igual ao momento atual.

**RN19.** Ao expirar uma cobrança, o sistema deve atualizar seu estado para EXPIRADA.

**RN20.** Quando a inscrição relacionada estiver em pendente_pagamento, seu estado deve ser alterado para cancelada.

**RN21.** Os eventos afetados pela liberação de vagas devem ter suas filas de espera reprocessadas.

**RN22.** O comando de expiração deve executar as alterações dentro de uma transação e bloquear os registros de cobrança selecionados durante o processamento.

### 4.4. Pagamentos

**RN23.** Um pagamento deve estar associado a uma cobrança.

**RN24.** O valor de um pagamento deve ser maior que zero.

**RN25.** O sistema deve respeitar as transições de estado permitidas para os pagamentos.

**RN26.** Um pagamento aprovado deve registrar a data de confirmação.

**RN27.** Quando um pagamento é aprovado, a cobrança correspondente deve ser marcada como PAGA e a inscrição deve ser confirmada.

**RN28.** Quando aplicável, a aprovação do pagamento deve reduzir a disponibilidade do lote correspondente.

**RN29.** O processamento de pagamento não deve ocorrer para cobranças já pagas, vencidas ou associadas a inscrições em lista de espera.

**RN30.** As notificações de webhook devem localizar o pagamento pelo identificador da transação e atualizar seu estado conforme as validações do serviço.

### 4.5. Isenções

**RN31.** Uma cobrança pode possuir somente uma isenção associada.

**RN32.** A isenção pode ser TOTAL ou PARCIAL.

**RN33.** Uma isenção parcial deve possuir percentual de desconto ou valor de desconto maior que zero.

**RN34.** Uma isenção total deve resultar em valor final igual a zero.

**RN35.** Na isenção parcial, quando informado um valor fixo de desconto, ele tem preferência sobre o percentual.

**RN36.** O valor final da cobrança não pode ser negativo.

**RN37.** Uma cobrança já paga não pode receber nova isenção pelo serviço de concessão.

**RN38.** Quando a isenção resulta em valor final igual a zero, a cobrança pode ser marcada como PAGA, a inscrição confirmada e a disponibilidade do lote atualizada, quando aplicável.

### 4.6. Reembolsos

**RN39.** Somente pagamentos com status APROVADO podem receber solicitações de reembolso.

**RN40.** Cada pagamento pode possuir no máximo um registro de reembolso.

**RN41.** O valor solicitado deve ser maior que zero e não pode ultrapassar o valor original do pagamento.

**RN42.** A solicitação de reembolso deve ser registrada inicialmente com status SOLICITADO, sem executar imediatamente o estorno no gateway.

**RN43.** Somente organizadores autorizados e administradores podem aprovar ou recusar solicitações.

**RN44.** O solicitante não pode analisar seu próprio reembolso.

**RN45.** A recusa de um reembolso deve exigir um motivo e não deve produzir efeitos financeiros sobre o pagamento ou a cobrança.

**RN46.** A aprovação deve registrar o estado PROCESSANDO antes da chamada ao gateway.

**RN47.** Em caso de falha ou exceção durante a comunicação com o gateway, o reembolso deve permanecer em PROCESSANDO para permitir conciliação posterior.

**RN48.** O reembolso deve ser marcado como CONCLUIDO somente após a confirmação de sucesso do gateway.

**RN49.** Um reembolso parcial deve atualizar o pagamento para PARCIALMENTE_REEMBOLSADO, preservando a cobrança e a inscrição.

**RN50.** Um reembolso integral deve atualizar o pagamento para REEMBOLSADO, cancelar a cobrança e a inscrição e devolver a vaga ao lote, quando aplicável.

**RN51.** Após o reembolso integral, a fila de espera do evento deve ser reprocessada.

### 4.7. Certificados

**RN52.** Cada certificado deve estar associado a uma única inscrição.

**RN53.** O código de autenticação do certificado deve ser único.

**RN54.** A geração do PDF deve ser permitida somente para organizadores autorizados e administradores.

**RN55.** Certificados indisponíveis não podem ser gerados ou baixados.

**RN56.** O participante pode baixar somente o certificado de sua própria inscrição.

### 4.8. Comunicações

**RN57.** Toda comunicação deve possuir um destinatário, assunto, mensagem e canal.

**RN58.** Uma comunicação pode estar associada a um certificado, mas essa associação não é obrigatória.

**RN59.** O envio por e-mail depende da existência de endereço eletrônico para o destinatário e da configuração de envio da aplicação.

**RN60.** Os canais SMS e WhatsApp estão representados no modelo de dados, mas não há integração de envio demonstrada na implementação analisada.

### 4.9. Relatórios financeiros

**RN61.** A consulta e exportação de relatórios financeiros deve ser restrita a organizadores autorizados e administradores.

**RN62.** O relatório deve considerar pagamentos aprovados, parcialmente reembolsados e reembolsados nas métricas de pagamentos confirmados.

**RN63.** O valor total reembolsado deve considerar somente reembolsos com status CONCLUIDO.

**RN64.** O valor líquido deve corresponder à diferença entre o valor arrecadado e o valor efetivamente reembolsado.

**RN65.** A exportação deve disponibilizar os formatos CSV e XLSX, mantendo JSON como formato padrão da consulta.

## 5. Estados das operações

### 5.1. Estados das cobranças

| Estado | Significado |
|---|---|
| PENDENTE | Cobrança aguardando pagamento. |
| PAGA | Cobrança quitada ou satisfeita por isenção. |
| CANCELADA | Cobrança cancelada. |
| EXPIRADA | Cobrança cujo prazo de vencimento foi ultrapassado. |

### 5.2. Estados dos pagamentos

| Estado | Significado |
|---|---|
| PENDENTE | Pagamento registrado, aguardando processamento. |
| PROCESSANDO | Pagamento em processamento. |
| APROVADO | Pagamento confirmado. |
| RECUSADO | Pagamento recusado. |
| CANCELADO | Pagamento cancelado. |
| PARCIALMENTE_REEMBOLSADO | Pagamento com reembolso parcial concluído. |
| REEMBOLSADO | Pagamento integralmente reembolsado. |

### 5.3. Estados dos reembolsos

| Estado | Significado |
|---|---|
| SOLICITADO | Reembolso solicitado e aguardando análise. |
| PROCESSANDO | Reembolso aprovado e em processamento ou aguardando conciliação. |
| CONCLUIDO | Reembolso confirmado pelo gateway. |
| RECUSADO | Solicitação recusada pela análise administrativa. |

## 6. Restrições e integrações externas

### 6.1. Gateway de pagamento

A implementação analisada utiliza `GatewaySimulado`, que representa o processamento de pagamentos e reembolsos.

O módulo possui uma interface de gateway que permite organizar a comunicação com uma implementação de processamento financeiro. Entretanto, não se deve considerar que existe integração operacional com uma instituição financeira ou provedor externo enquanto essa integração não estiver implementada e configurada.

### 6.2. Webhook

O recebimento de notificações depende da configuração da variável de ambiente `WEBHOOK_SECRET`.

Quando o segredo não está configurado, o endpoint não processa as notificações e retorna erro de serviço indisponível.

### 6.3. Expiração automática

A expiração das cobranças depende da execução do comando de gerenciamento `expirar_cobrancas`.

A execução periódica deve ser configurada externamente, por exemplo, por meio do Agendador de Tarefas do Windows ou de um mecanismo equivalente no ambiente de produção.

### 6.4. Arquivos e relatórios

A geração de certificados depende da biblioteca ReportLab e a exportação XLSX depende da biblioteca OpenPyXL.

Os arquivos de certificados são armazenados utilizando a configuração de mídia do Django.

## 7. Pontos técnicos que exigem validação

Os seguintes pontos foram identificados durante a análise do código e devem ser conferidos antes de considerar os respectivos contratos totalmente consolidados:

1. **Criação de cobrança:** existe divergência entre o serializer utilizado no método `create()` de `CobrancaViewSet` e os campos acessados pela view. O contrato efetivo dessa operação precisa ser confirmado.
2. **Validação pública de certificados:** o método de validação foi identificado na view, mas não foi localizada uma rota explícita correspondente no arquivo `pagamentos/urls.py` analisado.
3. **Dados de análise de reembolso:** o modelo possui o campo `motivo_analise`, mas ele não está incluído no `ReembolsoSerializer` analisado.

Esses pontos não devem ser interpretados como funcionalidades inexistentes no projeto inteiro, mas como divergências que precisam de conferência na implementação e no roteamento atuais.

## 8. Considerações finais

Os requisitos e regras apresentados descrevem as responsabilidades e restrições do módulo de Pagamentos conforme a implementação analisada.

A especificação deve servir como referência para desenvolvimento, manutenção, testes e integração com os demais componentes do SGIE, mantendo a distinção entre recursos implementados, dependências externas e pontos técnicos que ainda necessitam de validação.