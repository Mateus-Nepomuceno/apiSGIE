# Visão Geral do Módulo de Pagamentos — Squad 5

## 1. Introdução

O módulo de Pagamentos, desenvolvido pela Squad 5, é responsável pelo gerenciamento das operações financeiras relacionadas à participação em eventos no Sistema de Gestão Integrada de Eventos (SGIE).

O módulo centraliza funcionalidades de gerenciamento de categorias de preço e lotes, geração e acompanhamento de cobranças, processamento de pagamentos, concessão de isenções, solicitação e análise de reembolsos, emissão de certificados e comunicação com participantes.

Seu desenvolvimento busca garantir a integridade das operações financeiras, o controle dos valores envolvidos e a rastreabilidade das movimentações realizadas no sistema.

## 2. Objetivo do módulo

O objetivo principal do módulo é disponibilizar os recursos necessários para administrar o ciclo financeiro associado às inscrições em eventos, desde a definição dos preços e geração das cobranças até a confirmação dos pagamentos e o tratamento de eventuais reembolsos.

Também contempla a geração de certificados em formato PDF e o registro de comunicações relacionadas às operações do módulo.

## 3. Responsabilidades

São responsabilidades do módulo:

- Gerenciar categorias de preço vinculadas aos eventos.
- Administrar lotes, valores, períodos de vigência e disponibilidade de vagas.
- Gerar e acompanhar cobranças associadas às inscrições.
- Controlar vencimentos e expiração de cobranças pendentes.
- Processar pagamentos por diferentes métodos.
- Receber e validar notificações de atualização de pagamentos por webhook.
- Conceder isenções totais ou parciais, conforme as regras estabelecidas.
- Registrar solicitações de reembolso e permitir sua aprovação ou recusa.
- Controlar os estados dos pagamentos e reembolsos.
- Gerar e disponibilizar certificados em PDF.
- Registrar comunicações destinadas aos participantes.
- Disponibilizar relatórios financeiros em formato JSON, CSV e XLSX.

## 4. Funcionalidades principais

### 4.1. Categorias de preço e lotes

Permite organizar os preços de inscrição por categorias e lotes vinculados aos eventos.

O gerenciamento de lotes contempla valores, quantidade total, disponibilidade, datas de início e término e situação de atividade.

O sistema verifica a vigência e a disponibilidade dos lotes durante a geração de cobranças.

### 4.2. Cobranças

Permite gerar e acompanhar cobranças vinculadas às inscrições.

As cobranças possuem valor original, valor final, situação e data de vencimento.

O módulo também contempla a expiração de cobranças pendentes vencidas, liberando a vaga associada à inscrição e permitindo o reprocessamento da fila de espera.

### 4.3. Processamento de pagamentos

Permite iniciar pagamentos utilizando os métodos disponibilizados pelo sistema:

- PIX;
- Cartão de crédito;
- Cartão de débito;
- Boleto.

O processamento é realizado por meio de uma interface de gateway de pagamento. A implementação atual utiliza um gateway simulado para representar os resultados das operações.

O sistema registra informações da transação, método utilizado, situação do pagamento e dados de processamento.

### 4.4. Isenções

Permite conceder isenções totais ou parciais sobre cobranças.

As isenções registram o motivo, o responsável pela aprovação e os valores ou percentuais de desconto aplicados.

Quando uma isenção resulta em valor final igual a zero, a cobrança pode ser marcada como paga e a inscrição é confirmada conforme as regras do serviço.

### 4.5. Reembolsos

Permite registrar solicitações de reembolso relacionadas aos pagamentos aprovados.

O fluxo contempla solicitação, análise administrativa, aprovação ou recusa e registro do resultado da operação.

São suportados reembolsos parciais e integrais, com atualização dos estados financeiros correspondentes.

### 4.6. Certificados

Permite gerar certificados em PDF associados às inscrições.

Os certificados possuem código de autenticação, carga horária, data de emissão e arquivo armazenado no sistema.

A geração e o download são disponibilizados conforme as permissões estabelecidas para participantes, organizadores e administradores.

### 4.7. Comunicações

Permite registrar comunicações destinadas aos participantes, incluindo assunto, mensagem, canal utilizado e situação de envio.

A implementação contempla o registro das comunicações e o envio de e-mail quando configurado e aplicável.

### 4.8. Relatórios financeiros

Disponibiliza informações financeiras consolidadas por evento, incluindo valores arrecadados, reembolsados e líquidos, além de informações sobre pagamentos, métodos utilizados e vendas por lote.

Os relatórios podem ser consultados em JSON ou exportados nos formatos CSV e XLSX.

## 5. Entidades principais

O módulo possui oito entidades principais:

| Entidade | Responsabilidade |
|---|---|
| CategoriaPreco | Define categorias de preço vinculadas a eventos. |
| Lote | Representa lotes de venda, com preço, período e disponibilidade. |
| Cobranca | Registra os valores devidos por uma inscrição. |
| IsencaoPagamento | Registra descontos e isenções aplicados às cobranças. |
| Pagamento | Armazena as operações de pagamento e seus estados. |
| Reembolso | Registra solicitações e resultados de reembolsos. |
| Certificado | Armazena os dados e arquivos dos certificados emitidos. |
| Comunicacao | Registra mensagens destinadas aos participantes. |

As entidades utilizam identificadores UUID por meio da classe base `ModeloUUID`, conforme a implementação dos modelos.

## 6. Integração com outros módulos

O módulo de Pagamentos mantém integração com outros componentes do SGIE para executar suas responsabilidades.

### 6.1. Módulo de Eventos

Utiliza informações dos eventos para associar categorias de preço, administrar lotes e verificar as regras relacionadas à disponibilidade e organização das operações financeiras.

### 6.2. Módulo de Inscrições

Utiliza os dados das inscrições para associar cobranças e certificados aos participantes.

Também interage com o processamento da fila de espera quando a expiração de cobranças ou o reembolso integral libera vagas.

### 6.3. Módulo de Usuários e Autenticação

Utiliza os dados dos usuários para identificar participantes, organizadores e administradores, além de controlar permissões e registrar os responsáveis por operações administrativas.

## 7. Tecnologias e recursos utilizados

O módulo utiliza os seguintes recursos tecnológicos:

- **Python:** linguagem de programação.
- **Django:** framework principal da aplicação.
- **Django REST Framework:** implementação dos endpoints da API.
- **PostgreSQL:** banco de dados utilizado pelo projeto.
- **ReportLab:** geração de certificados em PDF.
- **OpenPyXL:** geração de relatórios financeiros em XLSX.
- **CSV:** exportação de relatórios financeiros em formato tabular.
- **Gateway de pagamento:** interface de integração com o processamento financeiro, atualmente representada por uma implementação simulada.

## 8. Segurança e controle de acesso

As operações do módulo são protegidas por autenticação e permissões específicas.

O acesso aos recursos considera a relação do usuário com o objeto solicitado, permitindo distinguir participantes, organizadores de eventos e administradores.

As notificações recebidas pelo webhook de pagamentos exigem validação de um segredo compartilhado configurado no ambiente da aplicação.

As operações administrativas de análise de reembolsos e concessão de isenções possuem verificações específicas de autorização.

## 9. Considerações finais

O módulo de Pagamentos concentra as funcionalidades financeiras relacionadas à participação em eventos no SGIE.

Sua estrutura contempla gerenciamento de preços, cobranças, pagamentos, isenções, reembolsos, certificados, comunicações e relatórios, mantendo integração com os módulos responsáveis por eventos, inscrições e usuários.

A organização dessas responsabilidades busca proporcionar maior controle, rastreabilidade e consistência às operações financeiras do sistema.