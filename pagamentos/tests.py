import csv
import zipfile
from datetime import date, time, timedelta
from decimal import Decimal
from io import BytesIO, StringIO
from unittest.mock import patch

import openpyxl
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from eventos.models import CategoriaEvento, Evento, Modalidade, StatusEvento
from inscricao.models import Inscricao
from pagamentos.models import (
    Canal,
    CategoriaPreco,
    Certificado,
    Cobranca,
    Comunicacao,
    IsencaoPagamento,
    Lote,
    MetodoPagamento,
    Pagamento,
    Reembolso,
    StatusCobranca,
    StatusPagamento,
    StatusReembolso,
    TipoIsencao,
)
from pagamentos.services import (
    ServicoCobranca,
    ServicoPagamento,
)
from pagamentos.validators import (
    limpar_digitos,
    validar_cobranca_elegivel_para_pagamento,
    validar_cvv,
    validar_dados_cartao,
    validar_desconto_isencao,
    validar_intervalo_datas,
    validar_numero_cartao,
    validar_payload_pix,
    validar_quantidade_vagas_lote,
    validar_solicitacao_reembolso,
    validar_transacao_id,
    validar_validade_cartao,
    validar_valor_minimo_positivo,
    validar_valor_reembolso,
)

Usuario = get_user_model()


class PagamentosModelTests(TestCase):
    def setUp(self):
        self.organizador = Usuario.objects.create_user(
            email='organizador@evento.com',
            cpf='11122233344',
            nome_completo='Organizador Geral',
            data_nascimento=date(1990, 1, 1),
            telefone='(71) 99999-0000',
            password='SenhaSegura@123',
        )
        self.participante = Usuario.objects.create_user(
            email='participante@evento.com',
            cpf='99988877766',
            nome_completo='Participante Teste',
            data_nascimento=date(1998, 5, 20),
            telefone='(71) 98888-2222',
            password='SenhaSegura@123',
        )
        data_evento = (timezone.now() + timedelta(days=10)).date()
        self.evento = Evento.objects.create(
            nome='Congresso De Tecnologia',
            descricao='Congresso anual de tecnologia e inovação.',
            usuario_representante=self.organizador,
            data=data_evento,
            hora_inicio=time(14, 0),
            hora_fim=time(18, 0),
            local='Auditório Principal',
            capacidade=100,
            modalidade=Modalidade.PRESENCIAL,
            categoria=CategoriaEvento.CONGRESSO,
            status=StatusEvento.INSCRICOES_ABERTAS,
            e_gratuito=False,
            preco=Decimal('100.00'),
        )
        self.inscricao = Inscricao.objects.create(
            usuario=self.participante,
            evento=self.evento,
            status='pendente_pagamento',
        )

    def test_categoria_preco_e_lote_criacao(self):
        agora = timezone.now()
        categoria = CategoriaPreco.objects.create(
            evento=self.evento,
            nome='Estudante',
            descricao='Válido mediante comprovante estudantil',
        )
        self.assertEqual(str(categoria), f'Estudante ({self.evento.nome})')

        lote = Lote.objects.create(
            categoria_preco=categoria,
            nome='1º Lote',
            numero=1,
            preco=Decimal('50.00'),
            quantidade_total=50,
            data_inicio=agora - timedelta(days=1),
            data_fim=agora + timedelta(days=5),
        )
        self.assertEqual(lote.quantidade_disponivel, 50)
        self.assertTrue(lote.esta_vigente)
        self.assertTrue(lote.tem_vagas)

    def test_lote_validacao_datas_e_vagas(self):
        agora = timezone.now()
        categoria = CategoriaPreco.objects.create(evento=self.evento, nome='Geral')

        with self.assertRaises(ValidationError):
            Lote.objects.create(
                categoria_preco=categoria,
                nome='Lote Inválido',
                preco=Decimal('100.00'),
                quantidade_total=20,
                data_inicio=agora + timedelta(days=5),
                data_fim=agora + timedelta(days=2),
            )

        with self.assertRaises(ValidationError):
            lote = Lote(
                categoria_preco=categoria,
                nome='Lote Excedido',
                preco=Decimal('100.00'),
                quantidade_total=10,
                quantidade_disponivel=15,
                data_inicio=agora,
                data_fim=agora + timedelta(days=2),
            )
            lote.clean()

    def test_cobranca_criacao_e_vencimento(self):
        agora = timezone.now()
        categoria = CategoriaPreco.objects.create(evento=self.evento, nome='Geral')
        lote = Lote.objects.create(
            categoria_preco=categoria,
            nome='1º Lote',
            preco=Decimal('100.00'),
            quantidade_total=10,
            data_inicio=agora - timedelta(days=1),
            data_fim=agora + timedelta(days=2),
        )
        cobranca = Cobranca.objects.create(
            inscricao=self.inscricao,
            lote=lote,
            valor_original=lote.preco,
            valor_final=lote.preco,
            status=StatusCobranca.PENDENTE,
            data_vencimento=agora + timedelta(days=3),
        )
        self.assertFalse(cobranca.esta_vencida)
        cobranca.data_vencimento = agora - timedelta(days=1)
        self.assertTrue(cobranca.esta_vencida)

    def test_isencao_total(self):
        agora = timezone.now()
        cobranca = Cobranca.objects.create(
            inscricao=self.inscricao,
            valor_original=Decimal('100.00'),
            valor_final=Decimal('100.00'),
            status=StatusCobranca.PENDENTE,
            data_vencimento=agora + timedelta(days=3),
        )
        isencao = IsencaoPagamento.objects.create(
            cobranca=cobranca,
            tipo=TipoIsencao.TOTAL,
            motivo='Bolsista de Iniciação Científica',
            aprovado_por=self.organizador,
        )
        isencao.aplicar_a_cobranca()
        cobranca.refresh_from_db()
        self.assertEqual(cobranca.valor_final, Decimal('0.00'))
        self.assertEqual(cobranca.status, StatusCobranca.PAGA)

    def test_isencao_parcial_percentual(self):
        agora = timezone.now()
        cobranca = Cobranca.objects.create(
            inscricao=self.inscricao,
            valor_original=Decimal('200.00'),
            valor_final=Decimal('200.00'),
            status=StatusCobranca.PENDENTE,
            data_vencimento=agora + timedelta(days=3),
        )
        isencao = IsencaoPagamento.objects.create(
            cobranca=cobranca,
            tipo=TipoIsencao.PARCIAL,
            desconto_percentual=Decimal('50.00'),
            motivo='Desconto para afiliados',
            aprovado_por=self.organizador,
        )
        isencao.aplicar_a_cobranca()
        cobranca.refresh_from_db()
        self.assertEqual(cobranca.valor_final, Decimal('100.00'))
        self.assertEqual(cobranca.status, StatusCobranca.PENDENTE)

    def test_ciclo_de_vida_estados_pagamento(self):
        agora = timezone.now()
        cobranca = Cobranca.objects.create(
            inscricao=self.inscricao,
            valor_original=Decimal('80.00'),
            valor_final=Decimal('80.00'),
            status=StatusCobranca.PENDENTE,
            data_vencimento=agora + timedelta(days=3),
        )
        pagamento = Pagamento.objects.create(
            cobranca=cobranca,
            valor=cobranca.valor_final,
            metodo=MetodoPagamento.PIX,
            status=StatusPagamento.PENDENTE,
        )

        # Transição inválida: PENDENTE -> APROVADO sem passar por PROCESSANDO
        with self.assertRaises(ValidationError):
            pagamento.atualizar_status(StatusPagamento.APROVADO)

        # Transições válidas: PENDENTE -> PROCESSANDO -> APROVADO
        pagamento.atualizar_status(StatusPagamento.PROCESSANDO)
        self.assertEqual(pagamento.status, StatusPagamento.PROCESSANDO)

        pagamento.atualizar_status(StatusPagamento.APROVADO, transacao_id='TX-998877')
        self.assertEqual(pagamento.status, StatusPagamento.APROVADO)
        self.assertIsNotNone(pagamento.data_pagamento)
        self.assertEqual(pagamento.transacao_id, 'TX-998877')

        # Transição válida: APROVADO -> REEMBOLSADO
        pagamento.atualizar_status(StatusPagamento.REEMBOLSADO)
        self.assertEqual(pagamento.status, StatusPagamento.REEMBOLSADO)

    def test_reembolso_criacao_e_validacao(self):
        agora = timezone.now()
        cobranca = Cobranca.objects.create(
            inscricao=self.inscricao,
            valor_original=Decimal('100.00'),
            valor_final=Decimal('100.00'),
            status=StatusCobranca.PAGA,
            data_vencimento=agora + timedelta(days=3),
        )
        pagamento = Pagamento.objects.create(
            cobranca=cobranca,
            valor=Decimal('100.00'),
            metodo=MetodoPagamento.CARTAO_CREDITO,
            status=StatusPagamento.APROVADO,
            data_pagamento=agora,
        )

        # Reembolso com valor superior ao pagamento deve falhar
        with self.assertRaises(ValidationError):
            reembolso_invalido = Reembolso(
                pagamento=pagamento,
                valor=Decimal('150.00'),
                motivo='Desistência',
                solicitado_por=self.participante,
            )
            reembolso_invalido.clean()

        reembolso = Reembolso.objects.create(
            pagamento=pagamento,
            valor=Decimal('100.00'),
            motivo='Desistência antes do evento',
            status=StatusReembolso.SOLICITADO,
            solicitado_por=self.participante,
        )
        self.assertEqual(reembolso.pagamento, pagamento)
        self.assertEqual(reembolso.status, StatusReembolso.SOLICITADO)

    def test_certificado_e_comunicacao(self):
        certificado = Certificado.objects.create(
            inscricao=self.inscricao,
            carga_horaria=20,
            disponivel=True,
        )
        self.assertTrue(bool(certificado.codigo_autenticacao))
        self.assertTrue(certificado.disponivel)

        comunicacao = Comunicacao.objects.create(
            destinatario=self.participante,
            certificado=certificado,
            canal=Canal.EMAIL,
            assunto='Seu certificado está disponível',
            mensagem='Parabéns pela participação no evento!',
        )
        self.assertEqual(comunicacao.canal, Canal.EMAIL)
        self.assertEqual(comunicacao.destinatario, self.participante)


class PagamentosServiceTests(TestCase):
    def setUp(self):
        self.organizador = Usuario.objects.create_user(
            email='organizador@evento.com',
            cpf='11122233344',
            nome_completo='Organizador Geral',
            data_nascimento=date(1990, 1, 1),
            telefone='(71) 99999-0000',
            password='SenhaSegura@123',
        )
        self.participante = Usuario.objects.create_user(
            email='participante@evento.com',
            cpf='99988877766',
            nome_completo='Participante Teste',
            data_nascimento=date(1998, 5, 20),
            telefone='(71) 98888-2222',
            password='SenhaSegura@123',
        )
        data_evento = (timezone.now() + timedelta(days=10)).date()
        self.evento = Evento.objects.create(
            nome='Congresso De Inteligencia Artificial',
            descricao='Congresso anual de IA.',
            usuario_representante=self.organizador,
            data=data_evento,
            hora_inicio=time(9, 0),
            hora_fim=time(18, 0),
            local='Auditório Principal',
            capacidade=50,
            modalidade=Modalidade.PRESENCIAL,
            categoria=CategoriaEvento.CONGRESSO,
            status=StatusEvento.INSCRICOES_ABERTAS,
            e_gratuito=False,
            preco=Decimal('120.00'),
        )
        self.inscricao = Inscricao.objects.create(
            usuario=self.participante,
            evento=self.evento,
            status='pendente_pagamento',
        )
        self.categoria = CategoriaPreco.objects.create(
            evento=self.evento,
            nome='Profissional',
        )
        agora = timezone.now()
        self.lote = Lote.objects.create(
            categoria_preco=self.categoria,
            nome='Lote Regular',
            preco=Decimal('150.00'),
            quantidade_total=10,
            data_inicio=agora - timedelta(days=1),
            data_fim=agora + timedelta(days=5),
        )
        self.servico_pagamento = ServicoPagamento()

    def test_gerar_cobranca_sucesso(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            categoria=self.categoria,
            lote=self.lote,
        )
        self.assertEqual(cobranca.valor_original, Decimal('150.00'))
        self.assertEqual(cobranca.valor_final, Decimal('150.00'))
        self.assertEqual(cobranca.status, StatusCobranca.PENDENTE)
        self.assertEqual(cobranca.lote, self.lote)

    def test_gerar_cobranca_evento_gratuito_falha(self):
        self.evento.e_gratuito = True
        self.evento.save(update_fields=['e_gratuito'])

        with self.assertRaises(ValidationError):
            ServicoCobranca.gerar_cobranca(inscricao=self.inscricao)

    def test_gerar_cobranca_lote_sem_vagas_falha(self):
        self.lote.quantidade_disponivel = 0
        self.lote.save(update_fields=['quantidade_disponivel'])

        with self.assertRaises(ValidationError):
            ServicoCobranca.gerar_cobranca(
                inscricao=self.inscricao,
                lote=self.lote,
            )

    def test_conceder_isencao_total_confirma_inscricao(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )
        vagas_iniciais = self.lote.quantidade_disponivel

        isencao = ServicoCobranca.conceder_isencao(
            cobranca=cobranca,
            tipo=TipoIsencao.TOTAL,
            motivo='Isenção concedida para palestrante convidado',
            aprovado_por=self.organizador,
        )
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()
        self.lote.refresh_from_db()

        self.assertEqual(cobranca.status, StatusCobranca.PAGA)
        self.assertEqual(cobranca.valor_final, Decimal('0.00'))
        self.assertEqual(self.inscricao.status, 'confirmada')
        self.assertEqual(self.lote.quantidade_disponivel, vagas_iniciais - 1)
        self.assertEqual(isencao.tipo, TipoIsencao.TOTAL)

    def test_processar_pagamento_pix(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )
        pagamento = self.servico_pagamento.processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.PIX,
        )
        self.assertEqual(pagamento.status, StatusPagamento.PROCESSANDO)
        self.assertTrue(bool(pagamento.qr_code_pix))
        self.assertTrue(pagamento.transacao_id.startswith('SIM-'))

    def test_nao_processa_pagamento_de_cobranca_em_estado_terminal(self):
        for estado in (StatusCobranca.CANCELADA, StatusCobranca.EXPIRADA):
            with self.subTest(estado=estado):
                cobranca = ServicoCobranca.gerar_cobranca(
                    inscricao=self.inscricao,
                    lote=self.lote,
                )
                cobranca.status = estado
                cobranca.save(update_fields=['status'])
                quantidade_inicial = Pagamento.objects.count()

                with self.assertRaises(ValidationError):
                    self.servico_pagamento.processar_pagamento(
                        cobranca=cobranca,
                        metodo_pagamento=MetodoPagamento.PIX,
                    )

                self.assertEqual(Pagamento.objects.count(), quantidade_inicial)
                cobranca.refresh_from_db()
                self.assertEqual(cobranca.status, estado)

    def test_nao_processa_pagamento_de_inscricao_cancelada_com_cobranca_pendente(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )
        self.inscricao.status = 'cancelada'
        self.inscricao.save(update_fields=['status'])
        quantidade_inicial = Pagamento.objects.count()

        with self.assertRaises(ValidationError):
            self.servico_pagamento.processar_pagamento(
                cobranca=cobranca,
                metodo_pagamento=MetodoPagamento.PIX,
            )

        self.assertEqual(Pagamento.objects.count(), quantidade_inicial)

    def test_nao_gera_cobranca_para_inscricao_em_lista_de_espera(self):
        self.inscricao.status = 'lista_espera'
        self.inscricao.save(update_fields=['status'])

        quantidade_inicial = Cobranca.objects.count()

        with self.assertRaises(ValidationError):
            ServicoCobranca.gerar_cobranca(
                inscricao=self.inscricao,
                lote=self.lote,
            )

        self.assertEqual(
            Cobranca.objects.count(),
            quantidade_inicial,
        )

    def test_nao_processa_pagamento_de_inscricao_em_lista_de_espera(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        self.inscricao.status = 'lista_espera'
        self.inscricao.save(update_fields=['status'])

        quantidade_inicial = Pagamento.objects.count()

        with self.assertRaises(ValidationError):
            self.servico_pagamento.processar_pagamento(
                cobranca=cobranca,
                metodo_pagamento=MetodoPagamento.PIX,
            )

        self.assertEqual(
            Pagamento.objects.count(),
            quantidade_inicial,
        )

    def test_processar_pagamento_cartao_aprovado(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )
        vagas_iniciais = self.lote.quantidade_disponivel

        pagamento = self.servico_pagamento.processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.CARTAO_CREDITO,
            dados_cartao={'numero_cartao': '4111111111111234'},
        )
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()
        self.lote.refresh_from_db()

        self.assertEqual(pagamento.status, StatusPagamento.APROVADO)
        self.assertEqual(cobranca.status, StatusCobranca.PAGA)
        self.assertEqual(self.inscricao.status, 'confirmada')
        self.assertEqual(self.lote.quantidade_disponivel, vagas_iniciais - 1)

        # Verifica comunicação enviada
        comunicacao = Comunicacao.objects.filter(destinatario=self.participante).first()
        self.assertIsNotNone(comunicacao)
        self.assertIn('Pagamento Aprovado', comunicacao.assunto)

    def test_processar_pagamento_cartao_recusado(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )
        pagamento = self.servico_pagamento.processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.CARTAO_CREDITO,
            dados_cartao={'numero_cartao': '4111111111110000'},
        )
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()

        self.assertEqual(pagamento.status, StatusPagamento.RECUSADO)
        self.assertEqual(cobranca.status, StatusCobranca.PENDENTE)
        self.assertEqual(self.inscricao.status, 'pendente_pagamento')

        # Verifica comunicação de falha
        comunicacao = Comunicacao.objects.filter(destinatario=self.participante).first()
        self.assertIsNotNone(comunicacao)
        self.assertIn('Falha no Pagamento', comunicacao.assunto)

    def test_processar_notificacao_webhook_aprovacao(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )
        pagamento = self.servico_pagamento.processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.PIX,
        )
        self.assertEqual(pagamento.status, StatusPagamento.PROCESSANDO)

        pagamento_atualizado = ServicoPagamento.processar_notificacao_webhook(
            transacao_id=pagamento.transacao_id,
            novo_status=StatusPagamento.APROVADO,
            detalhes={'webhook_recebido': True},
        )
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()

        self.assertEqual(pagamento_atualizado.status, StatusPagamento.APROVADO)
        self.assertEqual(cobranca.status, StatusCobranca.PAGA)
        self.assertEqual(self.inscricao.status, 'confirmada')

    def test_webhook_aprovado_nao_reabre_cobranca_terminal_ou_inscricao_cancelada(self):
        for estado in (StatusCobranca.CANCELADA, StatusCobranca.EXPIRADA):
            with self.subTest(estado=estado):
                self.inscricao.status = 'pendente_pagamento'
                self.inscricao.save(update_fields=['status'])
                cobranca = ServicoCobranca.gerar_cobranca(
                    inscricao=self.inscricao,
                    lote=self.lote,
                )
                pagamento = self.servico_pagamento.processar_pagamento(
                    cobranca=cobranca,
                    metodo_pagamento=MetodoPagamento.PIX,
                )
                self.assertEqual(pagamento.status, StatusPagamento.PROCESSANDO)
                cobranca.status = estado
                cobranca.save(update_fields=['status'])
                self.inscricao.status = 'cancelada'
                self.inscricao.save(update_fields=['status'])

                pagamento_atualizado = ServicoPagamento.processar_notificacao_webhook(
                    transacao_id=pagamento.transacao_id,
                    novo_status=StatusPagamento.APROVADO,
                    detalhes={'webhook_recebido': True},
                )

                pagamento_atualizado.refresh_from_db()
                cobranca.refresh_from_db()
                self.inscricao.refresh_from_db()
                self.assertEqual(pagamento_atualizado.status, StatusPagamento.APROVADO)
                self.assertEqual(cobranca.status, estado)
                self.assertEqual(self.inscricao.status, 'cancelada')

    def test_solicitar_reembolso_sucesso(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = self.servico_pagamento.processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.CARTAO_CREDITO,
        )

        self.assertEqual(
            pagamento.status,
            StatusPagamento.APROVADO,
        )

        vagas_apos_pagamento = self.lote.quantidade_disponivel

        # 1. Participante solicita o reembolso.
        reembolso = self.servico_pagamento.solicitar_reembolso(
            pagamento=pagamento,
            motivo='Imprevisto de agenda pessoal',
            solicitado_por=self.participante,
        )

        pagamento.refresh_from_db()
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()
        self.lote.refresh_from_db()

        # A solicitação não deve executar o estorno.
        self.assertEqual(reembolso.status, StatusReembolso.SOLICITADO)
        self.assertEqual(pagamento.status, StatusPagamento.APROVADO)
        self.assertEqual(cobranca.status, StatusCobranca.PAGA)
        self.assertEqual(self.inscricao.status, 'confirmada')
        self.assertEqual(
            self.lote.quantidade_disponivel,
            vagas_apos_pagamento,
        )

        # 2. Organizador aprova a solicitação.
        reembolso = self.servico_pagamento.aprovar_reembolso(
            reembolso=reembolso,
            analisado_por=self.organizador,
            motivo_analise='Solicitação aprovada.',
        )

        pagamento.refresh_from_db()
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()
        self.lote.refresh_from_db()

        self.assertEqual(reembolso.status, StatusReembolso.CONCLUIDO)
        self.assertEqual(reembolso.analisado_por, self.organizador)
        self.assertEqual(pagamento.status, StatusPagamento.REEMBOLSADO)
        self.assertEqual(cobranca.status, StatusCobranca.CANCELADA)
        self.assertEqual(self.inscricao.status, 'cancelada')

        # A vaga deve ser devolvida ao lote.
        self.assertEqual(
            self.lote.quantidade_disponivel,
            vagas_apos_pagamento + 1,
        )

    def test_solicitar_reembolso_pagamento_nao_aprovado_falha(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )
        pagamento = self.servico_pagamento.processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.PIX,
        )
        # Status está PROCESSANDO, não APROVADO
        with self.assertRaises(ValidationError):
            self.servico_pagamento.solicitar_reembolso(
                pagamento=pagamento,
                motivo='Desistência',
                solicitado_por=self.participante,
            )

    def test_nao_permite_duas_cobrancas_pendentes_para_mesma_inscricao(self):
        ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        quantidade_inicial = Cobranca.objects.filter(
            inscricao=self.inscricao,
            status=StatusCobranca.PENDENTE,
        ).count()

        with self.assertRaises(ValidationError):
            ServicoCobranca.gerar_cobranca(
                inscricao=self.inscricao,
                lote=self.lote,
            )

        quantidade_final = Cobranca.objects.filter(
            inscricao=self.inscricao,
            status=StatusCobranca.PENDENTE,
        ).count()

        self.assertEqual(quantidade_inicial, 1)
        self.assertEqual(quantidade_final, 1)

    def test_reembolso_parcial_nao_cancela_inscricao(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = self.servico_pagamento.processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.CARTAO_CREDITO,
        )

        self.assertEqual(
            pagamento.status,
            StatusPagamento.APROVADO,
        )

        vagas_antes_reembolso = self.lote.quantidade_disponivel

        # Solicitação de reembolso parcial.
        reembolso = self.servico_pagamento.solicitar_reembolso(
            pagamento=pagamento,
            motivo='Solicitação de devolução parcial.',
            solicitado_por=self.participante,
            valor=Decimal('30.00'),
        )

        # A solicitação ainda não altera o pagamento.
        self.assertEqual(
            reembolso.status,
            StatusReembolso.SOLICITADO,
        )

        self.assertEqual(
            pagamento.status,
            StatusPagamento.APROVADO,
        )

        # Aprovação pelo organizador.
        reembolso = self.servico_pagamento.aprovar_reembolso(
            reembolso=reembolso,
            analisado_por=self.organizador,
            motivo_analise='Reembolso parcial autorizado.',
        )

        pagamento.refresh_from_db()
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()
        self.lote.refresh_from_db()

        self.assertEqual(reembolso.status, StatusReembolso.CONCLUIDO)
        self.assertEqual(reembolso.valor, Decimal('30.00'))

        self.assertEqual(
            pagamento.status,
            StatusPagamento.PARCIALMENTE_REEMBOLSADO,
        )

        self.assertEqual(cobranca.status, StatusCobranca.PAGA)
        self.assertEqual(self.inscricao.status, 'confirmada')

        # Não deve devolver a vaga nem processar a lista de espera.
        self.assertEqual(
            self.lote.quantidade_disponivel,
            vagas_antes_reembolso,
        )

    @patch(
        'pagamentos.services.GatewaySimulado.enviar_reembolso'
    )
    def test_falha_gateway_mantem_reembolso_em_processamento(
        self,
        mock_enviar_reembolso,
    ):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = self.servico_pagamento.processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.CARTAO_CREDITO,
        )

        # Participante solicita o reembolso.
        reembolso = self.servico_pagamento.solicitar_reembolso(
            pagamento=pagamento,
            motivo='Solicitação para testar falha no gateway.',
            solicitado_por=self.participante,
        )

        # Simula uma falha técnica no gateway.
        mock_enviar_reembolso.return_value = type(
            'ResultadoSimulado',
            (),
            {
                'sucesso': False,
                'mensagem_erro': 'Falha de comunicação com o gateway.',
            },
        )()

        # Organizador tenta aprovar a solicitação.
        reembolso = self.servico_pagamento.aprovar_reembolso(
            reembolso=reembolso,
            analisado_por=self.organizador,
            motivo_analise='Aprovação administrativa.',
        )

        # Atualiza os objetos com os dados persistidos.
        reembolso.refresh_from_db()
        pagamento.refresh_from_db()
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()

        # O reembolso não deve ser marcado como recusado.
        self.assertEqual(
            reembolso.status,
            StatusReembolso.PROCESSANDO,
        )

        # O motivo da falha deve ficar registrado.
        self.assertEqual(
            reembolso.motivo_analise,
            'Falha de comunicação com o gateway.',
        )

        self.assertEqual(
            reembolso.analisado_por,
            self.organizador,
        )

        # O pagamento e a cobrança não podem ser alterados.
        self.assertEqual(
            pagamento.status,
            StatusPagamento.APROVADO,
        )

        self.assertEqual(
            cobranca.status,
            StatusCobranca.PAGA,
        )

        # A inscrição deve continuar confirmada.
        self.assertEqual(
            self.inscricao.status,
            'confirmada',
        )

        # O gateway deve ter sido acionado uma única vez.
        mock_enviar_reembolso.assert_called_once_with(reembolso)

    @patch(
        'pagamentos.services.GatewaySimulado.enviar_reembolso'
    )
    def test_excecao_gateway_mantem_reembolso_em_processamento(
        self,
        mock_enviar_reembolso,
    ):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = self.servico_pagamento.processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.CARTAO_CREDITO,
        )

        reembolso = self.servico_pagamento.solicitar_reembolso(
            pagamento=pagamento,
            motivo='Teste de timeout do gateway.',
            solicitado_por=self.participante,
        )

        # Simula uma exceção durante a comunicação com o gateway.
        mock_enviar_reembolso.side_effect = TimeoutError(
            'Tempo limite de comunicação excedido.'
        )

        reembolso = self.servico_pagamento.aprovar_reembolso(
            reembolso=reembolso,
            analisado_por=self.organizador,
            motivo_analise='Aprovação administrativa.',
        )

        # Recupera os dados persistidos.
        reembolso.refresh_from_db()
        pagamento.refresh_from_db()
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()

        # A exceção não pode transformar o reembolso em recusado.
        self.assertEqual(
            reembolso.status,
            StatusReembolso.PROCESSANDO,
        )

        # A mensagem da exceção deve ficar registrada.
        self.assertIn(
            'Tempo limite de comunicação excedido.',
            reembolso.motivo_analise,
        )

        # O responsável pela análise deve continuar registrado.
        self.assertEqual(
            reembolso.analisado_por,
            self.organizador,
        )

        # O pagamento e a cobrança devem permanecer inalterados.
        self.assertEqual(
            pagamento.status,
            StatusPagamento.APROVADO,
        )

        self.assertEqual(
            cobranca.status,
            StatusCobranca.PAGA,
        )

        # A inscrição continua confirmada.
        self.assertEqual(
            self.inscricao.status,
            'confirmada',
        )

        # Não deve ocorrer uma segunda tentativa automática.
        mock_enviar_reembolso.assert_called_once_with(reembolso)


class PagamentosAPITests(TestCase):  # noqa: PLR0904
    def setUp(self):
        self.client = APIClient()
        self.organizador = Usuario.objects.create_user(
            email='organizador@evento.com',
            cpf='11122233344',
            nome_completo='Organizador Geral',
            data_nascimento=date(1990, 1, 1),
            telefone='(71) 99999-0000',
            password='SenhaSegura@123',
        )
        self.participante = Usuario.objects.create_user(
            email='participante@evento.com',
            cpf='99988877766',
            nome_completo='Participante Teste',
            data_nascimento=date(1998, 5, 20),
            telefone='(71) 98888-2222',
            password='SenhaSegura@123',
        )
        data_evento = (timezone.now() + timedelta(days=10)).date()
        self.evento = Evento.objects.create(
            nome='Seminario De Cloud Computing',
            descricao='Seminário de computação em nuvem.',
            usuario_representante=self.organizador,
            data=data_evento,
            hora_inicio=time(8, 0),
            hora_fim=time(17, 0),
            local='Auditório Principal',
            capacidade=100,
            modalidade=Modalidade.PRESENCIAL,
            categoria=CategoriaEvento.SEMINARIO,
            status=StatusEvento.INSCRICOES_ABERTAS,
            e_gratuito=False,
            preco=Decimal('80.00'),
        )
        self.inscricao = Inscricao.objects.create(
            usuario=self.participante,
            evento=self.evento,
            status='pendente_pagamento',
        )
        self.categoria = CategoriaPreco.objects.create(
            evento=self.evento,
            nome='Geral',
        )
        agora = timezone.now()
        self.lote = Lote.objects.create(
            categoria_preco=self.categoria,
            nome='1º Lote',
            preco=Decimal('80.00'),
            quantidade_total=20,
            data_inicio=agora - timedelta(days=1),
            data_fim=agora + timedelta(days=5),
        )

    def test_participante_nao_pode_criar_categoria_preco(self):
        self.client.force_authenticate(user=self.participante)

        response = self.client.post(
            '/api/sgie/v1/categorias-preco/',
            {
                'evento': self.evento.id,
                'nome': 'Categoria Indevida',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.assertFalse(
            CategoriaPreco.objects.filter(
                evento=self.evento,
                nome='Categoria Indevida',
            ).exists()
        )

    def test_participante_nao_pode_criar_lote(self):
        self.client.force_authenticate(user=self.participante)

        agora = timezone.now()

        response = self.client.post(
            '/api/sgie/v1/lotes/',
            {
                'categoria_preco': self.categoria.id,
                'nome': 'Lote Indevido',
                'numero': 2,
                'preco': '20.00',
                'quantidade_total': 10,
                'data_inicio': (
                    agora - timedelta(days=1)
                ).isoformat(),
                'data_fim': (
                    agora + timedelta(days=5)
                ).isoformat(),
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.assertFalse(
            Lote.objects.filter(
                categoria_preco=self.categoria,
                nome='Lote Indevido',
            ).exists()
        )

    def test_organizador_nao_pode_transferir_categoria_para_evento_alheio(self):
        outro_organizador = Usuario.objects.create_user(
            email='outro.organizador@evento.com',
            cpf='12345678901',
            nome_completo='Outro Organizador',
            data_nascimento=date(1990, 1, 1),
            telefone='(71) 97777-0000',
            password='SenhaSegura@123',
        )

        outro_evento = Evento.objects.create(
            nome='Outro Evento De Tecnologia',
            descricao='Evento de teste.',
            usuario_representante=outro_organizador,
            data=(timezone.now() + timedelta(days=15)).date(),
            hora_inicio=time(14, 0),
            hora_fim=time(18, 0),
            local='Auditório Secundário',
            capacidade=100,
            modalidade=Modalidade.PRESENCIAL,
            categoria=CategoriaEvento.SEMINARIO,
            status=StatusEvento.INSCRICOES_ABERTAS,
            e_gratuito=False,
            preco=Decimal('100.00'),
        )

        self.client.force_authenticate(user=self.organizador)

        response = self.client.patch(
            f'/api/sgie/v1/categorias-preco/{self.categoria.id}/',
            {'evento': outro_evento.id},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.categoria.refresh_from_db()
        self.assertEqual(self.categoria.evento_id, self.evento.id)

    def test_gerenciar_categoria_preco_e_lote_endpoints(self):
        self.client.force_authenticate(user=self.organizador)

        # Criação de categoria
        resp_cat = self.client.post(
            '/api/sgie/v1/categorias-preco/',
            {
                'evento': self.evento.id,
                'nome': 'Estudante',
                'descricao': 'Válido com carteirinha',
            },
            format='json',
        )
        self.assertEqual(resp_cat.status_code, status.HTTP_201_CREATED)
        cat_id = resp_cat.data['id']

        # Criação de lote
        agora = timezone.now()
        resp_lote = self.client.post(
            '/api/sgie/v1/lotes/',
            {
                'categoria_preco': cat_id,
                'nome': 'Lote Meia Entrada',
                'numero': 1,
                'preco': '40.00',
                'quantidade_total': 15,
                'data_inicio': (agora - timedelta(days=1)).isoformat(),
                'data_fim': (agora + timedelta(days=4)).isoformat(),
            },
            format='json',
        )
        self.assertEqual(resp_lote.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp_lote.data['preco'], '40.00')

    def test_pagamento_exige_aceite_explicito_dos_termos(self):
        self.client.force_authenticate(user=self.participante)
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        for payload in (
            {'metodo': MetodoPagamento.PIX},
            {'metodo': MetodoPagamento.PIX, 'aceite_termos': False},
        ):
            with self.subTest(payload=payload):
                response = self.client.post(
                    f'/api/sgie/v1/cobrancas/{cobranca.id}/pagar/',
                    payload,
                    format='json',
                )

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertFalse(Pagamento.objects.filter(cobranca=cobranca).exists())

        cobranca.refresh_from_db()
        self.assertEqual(cobranca.status, StatusCobranca.PENDENTE)

    def test_fluxo_completo_cobranca_pagamento_e_reembolso_api(self):
        # 1. Participante emite cobrança.
        self.client.force_authenticate(user=self.participante)

        resp_cobranca = self.client.post(
            '/api/sgie/v1/cobrancas/',
            {
                'inscricao_id': self.inscricao.id,
                'lote_id': self.lote.id,
                'dias_vencimento': 2,
            },
            format='json',
        )

        self.assertEqual(resp_cobranca.status_code, status.HTTP_201_CREATED)
        cobranca_id = resp_cobranca.data['id']

        # 2. Participante realiza o pagamento.
        resp_pagar = self.client.post(
            f'/api/sgie/v1/cobrancas/{cobranca_id}/pagar/',
            {
                'metodo': MetodoPagamento.CARTAO_CREDITO,
                'dados_cartao': {'numero_cartao': '4111111111111111'},
                'aceite_termos': True,
            },
            format='json',
        )

        self.assertEqual(resp_pagar.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_pagar.data['status'], 'APROVADO')

        pagamento_id = resp_pagar.data['id']

        self.inscricao.refresh_from_db()
        self.assertEqual(self.inscricao.status, 'confirmada')

        # 3. Participante solicita reembolso.
        resp_reembolso = self.client.post(
            f'/api/sgie/v1/pagamentos/{pagamento_id}/solicitar-reembolso/',
            {'motivo': 'Conflito com prova da faculdade'},
            format='json',
        )

        self.assertEqual(resp_reembolso.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_reembolso.data['status'], 'SOLICITADO')

        reembolso_id = resp_reembolso.data['id']

        # A solicitação não altera o pagamento nem a inscrição.
        pagamento = Pagamento.objects.get(pk=pagamento_id)
        cobranca = Cobranca.objects.get(pk=cobranca_id)

        self.assertEqual(pagamento.status, StatusPagamento.APROVADO)
        self.assertEqual(cobranca.status, StatusCobranca.PAGA)

        self.inscricao.refresh_from_db()
        self.assertEqual(self.inscricao.status, 'confirmada')

        # 4. Organizador aprova o reembolso.
        self.client.force_authenticate(user=self.organizador)

        resp_aprovar = self.client.post(
            f'/api/sgie/v1/reembolsos/{reembolso_id}/aprovar/',
            {'motivo_analise': 'Solicitação aprovada.'},
            format='json',
        )

        self.assertEqual(resp_aprovar.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_aprovar.data['status'], 'CONCLUIDO')

        pagamento.refresh_from_db()
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()

        self.assertEqual(pagamento.status, StatusPagamento.REEMBOLSADO)
        self.assertEqual(cobranca.status, StatusCobranca.CANCELADA)
        self.assertEqual(self.inscricao.status, 'cancelada')

    def test_conceder_isencao_via_endpoint(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        # Participante comum não pode conceder isenção
        self.client.force_authenticate(user=self.participante)
        resp_proibida = self.client.post(
            f'/api/sgie/v1/cobrancas/{cobranca.id}/conceder-isencao/',
            {
                'tipo': TipoIsencao.TOTAL,
                'motivo': 'Tentativa indevida',
            },
            format='json',
        )
        self.assertEqual(resp_proibida.status_code, status.HTTP_403_FORBIDDEN)

        # Organizador do evento pode conceder isenção
        self.client.force_authenticate(user=self.organizador)
        resp_ok = self.client.post(
            f'/api/sgie/v1/cobrancas/{cobranca.id}/conceder-isencao/',
            {
                'tipo': TipoIsencao.TOTAL,
                'motivo': 'Isenção docente',
            },
            format='json',
        )
        self.assertEqual(resp_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_ok.data['status'], 'PAGA')
        self.assertEqual(resp_ok.data['valor_final'], '0.00')

    @override_settings(WEBHOOK_SECRET='segredo-teste-sgie')
    def test_webhook_pagamento_endpoint(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = ServicoPagamento().processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.PIX,
        )

        self.assertEqual(pagamento.status, 'PROCESSANDO')

        self.client.force_authenticate(user=None)

        resp_webhook = self.client.post(
            '/api/sgie/v1/pagamentos/webhook/',
            {
                'transacao_id': pagamento.transacao_id,
                'status': StatusPagamento.APROVADO,
                'detalhes': {'webhook': 'simulado'},
            },
            format='json',
            HTTP_X_WEBHOOK_SECRET='segredo-teste-sgie',
        )

        self.assertEqual(
            resp_webhook.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            resp_webhook.data['pagamento_status'],
            'APROVADO',
        )

        self.inscricao.refresh_from_db()
        self.assertEqual(self.inscricao.status, 'confirmada')

    @override_settings(WEBHOOK_SECRET='segredo-teste-sgie')
    def test_webhook_recusa_segredo_invalido(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = ServicoPagamento().processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.PIX,
        )

        self.client.force_authenticate(user=None)

        response = self.client.post(
            '/api/sgie/v1/pagamentos/webhook/',
            {
                'transacao_id': pagamento.transacao_id,
                'status': StatusPagamento.APROVADO,
                'detalhes': {},
            },
            format='json',
            HTTP_X_WEBHOOK_SECRET='segredo-incorreto',
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        pagamento.refresh_from_db()
        self.assertEqual(
            pagamento.status,
            StatusPagamento.PROCESSANDO,
        )

        self.inscricao.refresh_from_db()
        self.assertEqual(
            self.inscricao.status,
            'pendente_pagamento',
        )

    @override_settings(WEBHOOK_SECRET='')
    def test_webhook_recusa_quando_segredo_nao_configurado(self):
        response = self.client.post(
            '/api/sgie/v1/pagamentos/webhook/',
            {},
            format='json',
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    def test_validar_certificado_publico_endpoint(self):
        certificado = Certificado.objects.create(
            inscricao=self.inscricao,
            carga_horaria=30,
            disponivel=True,
        )
        self.client.force_authenticate(user=None)
        resp = self.client.get(f'/api/sgie/v1/certificados/validar/{certificado.codigo_autenticacao}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data['autentico'])
        self.assertEqual(resp.data['codigo'], str(certificado.codigo_autenticacao))
        self.assertEqual(resp.data['evento'], self.evento.nome)

    def test_relatorio_financeiro_evento_endpoint(self):
        # Gera cobrança e pagamento aprovado
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )
        ServicoPagamento().processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.PIX,
        )
        ServicoPagamento.processar_notificacao_webhook(
            transacao_id=cobranca.pagamentos.first().transacao_id,
            novo_status=StatusPagamento.APROVADO,
        )

        # Participante não pode ver relatório financeiro
        self.client.force_authenticate(user=self.participante)
        resp_part = self.client.get(f'/api/sgie/v1/eventos/{self.evento.id}/relatorio-financeiro/')
        self.assertEqual(resp_part.status_code, status.HTTP_403_FORBIDDEN)

        # Organizador pode consultar o relatório
        self.client.force_authenticate(user=self.organizador)
        resp_org = self.client.get(f'/api/sgie/v1/eventos/{self.evento.id}/relatorio-financeiro/')
        self.assertEqual(resp_org.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_org.data['evento_id'], self.evento.id)
        self.assertEqual(Decimal(str(resp_org.data['total_arrecadado_bruto'])), Decimal('80.00'))
        self.assertEqual(Decimal(str(resp_org.data['total_liquido'])), Decimal('80.00'))

    def _criar_pagamento_aprovado_para_relatorio(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = ServicoPagamento().processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.PIX,
        )

        ServicoPagamento.processar_notificacao_webhook(
            transacao_id=pagamento.transacao_id,
            novo_status=StatusPagamento.APROVADO,
        )

        pagamento.refresh_from_db()
        return pagamento

    def test_relatorio_financeiro_exporta_csv(self):
        self._criar_pagamento_aprovado_para_relatorio()

        self.client.force_authenticate(user=self.organizador)

        response = self.client.get(
            f'/api/sgie/v1/eventos/{self.evento.id}/relatorio-financeiro/?formato=csv'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('text/csv', response['Content-Type'])
        self.assertIn('.csv', response['Content-Disposition'])

        conteudo = response.content.decode('utf-8-sig')
        leitor = csv.reader(StringIO(conteudo), delimiter=';')
        linhas = list(leitor)

        self.assertEqual(
            linhas[0],
            [
                'ID do pagamento',
                'ID da cobrança',
                'Participante',
                'Evento',
                'Lote',
                'Valor pago',
                'Método',
                'Status',
                'Data do pagamento',
                'Valor reembolsado',
                'Valor líquido',
            ],
        )

        self.assertEqual(len(linhas), 2)
        self.assertEqual(linhas[1][2], 'Participante Teste')
        self.assertEqual(linhas[1][3], self.evento.nome)
        self.assertEqual(linhas[1][5], '80.00')
        self.assertEqual(linhas[1][7], StatusPagamento.APROVADO)

    def test_relatorio_financeiro_exporta_xlsx(self):
        self._criar_pagamento_aprovado_para_relatorio()

        self.client.force_authenticate(user=self.organizador)

        response = self.client.get(
            f'/api/sgie/v1/eventos/{self.evento.id}/relatorio-financeiro/?formato=xlsx'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn(
            'spreadsheetml.sheet',
            response['Content-Type'],
        )
        self.assertIn('.xlsx', response['Content-Disposition'])

        arquivo = BytesIO(response.content)

        self.assertTrue(zipfile.is_zipfile(arquivo))

        arquivo.seek(0)

        with zipfile.ZipFile(arquivo) as planilha:
            self.assertIn('xl/workbook.xml', planilha.namelist())
            self.assertIn('xl/worksheets/sheet1.xml', planilha.namelist())

    def test_relatorio_financeiro_rejeita_formato_invalido(self):
        self.client.force_authenticate(user=self.organizador)

        response = self.client.get(
            f'/api/sgie/v1/eventos/{self.evento.id}/relatorio-financeiro/?formato=pdf'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_participante_nao_pode_exportar_relatorio_financeiro(self):
        self.client.force_authenticate(user=self.participante)

        response = self.client.get(
            f'/api/sgie/v1/eventos/{self.evento.id}/relatorio-financeiro/?formato=csv'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_nao_permite_cobranca_com_lote_de_outro_evento(self):
        outro_evento = Evento.objects.create(
            nome='Outro Evento de Tecnologia',
            descricao='Evento para teste de isolamento.',
            usuario_representante=self.organizador,
            data=(timezone.now() + timedelta(days=20)).date(),
            hora_inicio=time(14, 0),
            hora_fim=time(18, 0),
            local='Auditório Secundário',
            capacidade=100,
            modalidade=Modalidade.PRESENCIAL,
            categoria=CategoriaEvento.SEMINARIO,
            status=StatusEvento.INSCRICOES_ABERTAS,
            e_gratuito=False,
            preco=Decimal('100.00'),
        )

        outra_categoria = CategoriaPreco.objects.create(
            evento=outro_evento,
            nome='Categoria de Outro Evento',
        )

        agora = timezone.now()

        outro_lote = Lote.objects.create(
            categoria_preco=outra_categoria,
            nome='Lote de Outro Evento',
            preco=Decimal('150.00'),
            quantidade_total=20,
            data_inicio=agora - timedelta(days=1),
            data_fim=agora + timedelta(days=5),
        )

        quantidade_inicial = Cobranca.objects.count()

        with self.assertRaises(ValidationError):
            ServicoCobranca.gerar_cobranca(
                inscricao=self.inscricao,
                lote=outro_lote,
            )

        self.assertEqual(Cobranca.objects.count(), quantidade_inicial)

    def test_criacao_inscricao_paga_gera_cobranca_automaticamente(self):
        novo_evento = Evento.objects.create(
            nome='Workshop De Inteligencia Artificial',
            descricao='Evento para testar geração automática de cobrança.',
            usuario_representante=self.organizador,
            data=(timezone.now() + timedelta(days=20)).date(),
            hora_inicio=time(14, 0),
            hora_fim=time(18, 0),
            local='Auditório Secundário',
            capacidade=50,
            modalidade=Modalidade.PRESENCIAL,
            categoria=CategoriaEvento.WORKSHOP,
            status=StatusEvento.INSCRICOES_ABERTAS,
            e_gratuito=False,
            preco=Decimal('120.00'),
        )

        self.client.force_authenticate(user=self.participante)

        resposta = self.client.post(
            '/api/sgie/v1/inscricoes/',
            {
                'evento': novo_evento.id,
            },
            format='json',
        )

        self.assertEqual(
            resposta.status_code,
            status.HTTP_201_CREATED,
        )

        inscricao_id = resposta.data['inscricao_id']

        inscricao = Inscricao.objects.get(id=inscricao_id)

        cobranca = Cobranca.objects.get(
            inscricao=inscricao,
        )

        self.assertEqual(
            inscricao.status,
            'pendente_pagamento',
        )

        self.assertEqual(
            cobranca.status,
            StatusCobranca.PENDENTE,
        )

        self.assertEqual(
            cobranca.valor_original,
            Decimal('120.00'),
        )

        self.assertEqual(
            resposta.data['cobranca_id'],
            cobranca.id,
        )

    @override_settings(WEBHOOK_SECRET='segredo-teste-sgie')
    @patch(
        'pagamentos.views.ServicoPagamento.processar_notificacao_webhook'
    )
    def test_webhook_recusa_sem_cabecalho_segredo(
        self,
        mock_processar,
    ):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = ServicoPagamento().processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.PIX,
        )

        response = self.client.post(
            '/api/sgie/v1/pagamentos/webhook/',
            {
                'transacao_id': pagamento.transacao_id,
                'status': StatusPagamento.APROVADO,
                'detalhes': {},
            },
            format='json',
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        mock_processar.assert_not_called()

        pagamento.refresh_from_db()
        self.assertEqual(
            pagamento.status,
            StatusPagamento.PROCESSANDO,
        )

    @override_settings(WEBHOOK_SECRET='segredo-teste-sgie')
    @patch(
        'pagamentos.views.ServicoPagamento.processar_notificacao_webhook'
    )
    def test_webhook_rejeita_payload_invalido(
        self,
        mock_processar,
    ):
        response = self.client.post(
            '/api/sgie/v1/pagamentos/webhook/',
            {
                'status': StatusPagamento.APROVADO,
            },
            format='json',
            HTTP_X_WEBHOOK_SECRET='segredo-teste-sgie',
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        mock_processar.assert_not_called()

    def test_organizador_pode_recusar_reembolso(self):
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = ServicoPagamento().processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.CARTAO_CREDITO,
        )

        self.client.force_authenticate(user=self.participante)

        resp_solicitacao = self.client.post(
            f'/api/sgie/v1/pagamentos/{pagamento.id}/solicitar-reembolso/',
            {'motivo': 'Solicitação de teste.'},
            format='json',
        )

        self.assertEqual(resp_solicitacao.status_code, status.HTTP_200_OK)

        reembolso_id = resp_solicitacao.data['id']

        # Organizador recusa a solicitação.
        self.client.force_authenticate(user=self.organizador)

        response = self.client.post(
            f'/api/sgie/v1/reembolsos/{reembolso_id}/recusar/',
            {'motivo_analise': 'Solicitação fora da política de reembolso.'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'RECUSADO')

        reembolso = Reembolso.objects.get(pk=reembolso_id)
        pagamento.refresh_from_db()
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()

        self.assertEqual(reembolso.analisado_por, self.organizador)
        self.assertEqual(
            reembolso.motivo_analise,
            'Solicitação fora da política de reembolso.',
        )

        # A recusa não deve alterar o estado financeiro.
        self.assertEqual(pagamento.status, StatusPagamento.APROVADO)
        self.assertEqual(cobranca.status, StatusCobranca.PAGA)
        self.assertEqual(self.inscricao.status, 'confirmada')

    def test_organizador_de_outro_evento_nao_pode_analisar_reembolso(self):
        outro_organizador = Usuario.objects.create_user(
            email='outro.organizador@evento.com',
            cpf='12345678901',
            nome_completo='Outro Organizador',
            data_nascimento=date(1990, 1, 1),
            telefone='(71) 97777-0000',
            password='SenhaSegura@123',
        )

        # Cria o pagamento e a solicitação no evento original.
        cobranca = ServicoCobranca.gerar_cobranca(
            inscricao=self.inscricao,
            lote=self.lote,
        )

        pagamento = ServicoPagamento().processar_pagamento(
            cobranca=cobranca,
            metodo_pagamento=MetodoPagamento.CARTAO_CREDITO,
        )

        self.client.force_authenticate(user=self.participante)

        resposta_solicitacao = self.client.post(
            f'/api/sgie/v1/pagamentos/{pagamento.id}/solicitar-reembolso/',
            {'motivo': 'Solicitação para teste de autorização.'},
            format='json',
        )

        self.assertEqual(
            resposta_solicitacao.status_code,
            status.HTTP_200_OK,
        )

        reembolso_id = resposta_solicitacao.data['id']

        # O organizador de outro evento tenta aprovar e recusar.
        self.client.force_authenticate(user=outro_organizador)

        resposta_aprovar = self.client.post(
            f'/api/sgie/v1/reembolsos/{reembolso_id}/aprovar/',
            {'motivo_analise': 'Tentativa de aprovação indevida.'},
            format='json',
        )

        resposta_recusar = self.client.post(
            f'/api/sgie/v1/reembolsos/{reembolso_id}/recusar/',
            {'motivo_analise': 'Tentativa de recusa indevida.'},
            format='json',
        )

        self.assertEqual(
            resposta_aprovar.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            resposta_recusar.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # A solicitação e os dados financeiros devem permanecer intactos.
        reembolso = Reembolso.objects.get(pk=reembolso_id)
        pagamento.refresh_from_db()
        cobranca.refresh_from_db()
        self.inscricao.refresh_from_db()

        self.assertEqual(
            reembolso.status,
            StatusReembolso.SOLICITADO,
        )
        self.assertIsNone(reembolso.analisado_por)
        self.assertEqual(
            pagamento.status,
            StatusPagamento.APROVADO,
        )
        self.assertEqual(
            cobranca.status,
            StatusCobranca.PAGA,
        )
        self.assertEqual(
            self.inscricao.status,
            'confirmada',
        )

    def test_organizador_pode_gerar_pdf_certificado(self):
        certificado = Certificado.objects.create(
            inscricao=self.inscricao,
            carga_horaria=30,
            disponivel=True,
        )

        self.client.force_authenticate(user=self.organizador)

        response = self.client.post(
            f'/api/sgie/v1/certificados/{certificado.id}/gerar-pdf/',
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        certificado.refresh_from_db()
        self.assertTrue(bool(certificado.arquivo))

        try:
            with certificado.arquivo.open('rb') as arquivo:
                self.assertTrue(arquivo.read().startswith(b'%PDF-'))
        finally:
            certificado.arquivo.delete(save=True)

    def test_participante_nao_pode_gerar_proprio_certificado(self):
        certificado = Certificado.objects.create(
            inscricao=self.inscricao,
            carga_horaria=30,
            disponivel=True,
        )

        self.client.force_authenticate(user=self.participante)

        response = self.client.post(
            f'/api/sgie/v1/certificados/{certificado.id}/gerar-pdf/',
            format='json',
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        certificado.refresh_from_db()
        self.assertFalse(bool(certificado.arquivo))

    def test_nao_pode_gerar_pdf_de_certificado_indisponivel(self):
        certificado = Certificado.objects.create(
            inscricao=self.inscricao,
            carga_horaria=30,
            disponivel=False,
        )

        self.client.force_authenticate(user=self.organizador)

        response = self.client.post(
            f'/api/sgie/v1/certificados/{certificado.id}/gerar-pdf/',
            format='json',
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        certificado.refresh_from_db()
        self.assertFalse(bool(certificado.arquivo))

    def test_participante_pode_baixar_proprio_certificado(self):
        certificado = Certificado.objects.create(
            inscricao=self.inscricao,
            carga_horaria=30,
            disponivel=True,
        )

        certificado.arquivo.save(
            'certificado_teste.pdf',
            ContentFile(b'%PDF-1.4 certificado de teste'),
            save=True,
        )

        self.client.force_authenticate(user=self.participante)

        response = self.client.get(
            f'/api/sgie/v1/certificados/{certificado.id}/download/'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response['Content-Type'],
            'application/pdf',
        )
        self.assertIn('.pdf', response['Content-Disposition'])

        response.close()
        certificado.arquivo.delete(save=True)

    def test_outro_participante_nao_pode_baixar_certificado(self):
        certificado = Certificado.objects.create(
            inscricao=self.inscricao,
            carga_horaria=30,
            disponivel=True,
        )

        certificado.arquivo.save(
            'certificado_teste.pdf',
            ContentFile(b'%PDF-1.4 certificado de teste'),
            save=True,
        )

        outro_participante = Usuario.objects.create_user(
            email='outro.participante@evento.com',
            cpf='22233344455',
            nome_completo='Outro Participante',
            data_nascimento=date(1995, 3, 10),
            telefone='(71) 97777-1111',
            password='SenhaSegura@123',
        )

        self.client.force_authenticate(user=outro_participante)

        response = self.client.get(
            f'/api/sgie/v1/certificados/{certificado.id}/download/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        certificado.arquivo.delete(save=True)

    def test_organizador_pode_baixar_certificado(self):
        certificado = Certificado.objects.create(
            inscricao=self.inscricao,
            carga_horaria=30,
            disponivel=True,
        )

        certificado.arquivo.save(
            'certificado_teste.pdf',
            ContentFile(b'%PDF-1.4 certificado de teste'),
            save=True,
        )

        self.client.force_authenticate(user=self.organizador)

        response = self.client.get(
            f'/api/sgie/v1/certificados/{certificado.id}/download/'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response['Content-Type'],
            'application/pdf',
        )

        response.close()
        certificado.arquivo.delete(save=True)

    def test_relatorio_csv_exibe_valores_do_reembolso_parcial(self):
        pagamento = self._criar_pagamento_aprovado_para_relatorio()

        servico = ServicoPagamento()

        reembolso = servico.solicitar_reembolso(
            pagamento=pagamento,
            motivo='Solicitação de reembolso parcial',
            solicitado_por=self.participante,
            valor=Decimal('30.00'),
        )

        servico.aprovar_reembolso(
            reembolso=reembolso,
            analisado_por=self.organizador,
            motivo_analise='Reembolso parcial aprovado',
        )

        self.client.force_authenticate(user=self.organizador)

        response = self.client.get(
            f'/api/sgie/v1/eventos/{self.evento.id}/relatorio-financeiro/?formato=csv'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        conteudo = response.content.decode('utf-8-sig')
        leitor = csv.reader(StringIO(conteudo), delimiter=';')
        linhas = list(leitor)

        self.assertEqual(len(linhas), 2)

        self.assertEqual(linhas[1][5], '80.00')
        self.assertEqual(linhas[1][9], '30.00')
        self.assertEqual(linhas[1][10], '50.00')

    def test_relatorio_xlsx_exibe_valores_do_reembolso_parcial(self):
        pagamento = self._criar_pagamento_aprovado_para_relatorio()

        servico = ServicoPagamento()

        reembolso = servico.solicitar_reembolso(
            pagamento=pagamento,
            motivo='Solicitação de reembolso parcial',
            solicitado_por=self.participante,
            valor=Decimal('30.00'),
        )

        servico.aprovar_reembolso(
            reembolso=reembolso,
            analisado_por=self.organizador,
            motivo_analise='Reembolso parcial aprovado',
        )

        self.client.force_authenticate(user=self.organizador)

        response = self.client.get(
            f'/api/sgie/v1/eventos/{self.evento.id}/relatorio-financeiro/?formato=xlsx'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        arquivo = BytesIO(response.content)
        workbook = openpyxl.load_workbook(arquivo, data_only=True)

        worksheet = workbook['Relatório financeiro']

        self.assertEqual(worksheet.max_row, 2)

        self.assertEqual(worksheet.cell(row=2, column=6).value, 80)
        self.assertEqual(worksheet.cell(row=2, column=10).value, 30)
        self.assertEqual(worksheet.cell(row=2, column=11).value, 50)

    def test_relatorio_financeiro_considera_reembolso_parcial(self):
        pagamento = self._criar_pagamento_aprovado_para_relatorio()

        servico = ServicoPagamento()

        # O participante solicita o reembolso de R$ 30,00.
        reembolso = servico.solicitar_reembolso(
            pagamento=pagamento,
            motivo='Solicitação de reembolso parcial',
            solicitado_por=self.participante,
            valor=Decimal('30.00'),
        )

        # O organizador aprova a solicitação.
        reembolso = servico.aprovar_reembolso(
            reembolso=reembolso,
            analisado_por=self.organizador,
            motivo_analise='Reembolso parcial aprovado',
        )

        self.assertEqual(
            reembolso.status,
            StatusReembolso.CONCLUIDO,
        )

        pagamento.refresh_from_db()

        self.assertEqual(
            pagamento.status,
            StatusPagamento.PARCIALMENTE_REEMBOLSADO,
        )

        self.client.force_authenticate(user=self.organizador)

        response = self.client.get(
            f'/api/sgie/v1/eventos/{self.evento.id}/relatorio-financeiro/'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(
            Decimal(str(response.data['total_arrecadado_bruto'])),
            Decimal('80.00'),
        )

        self.assertEqual(
            Decimal(str(response.data['total_reembolsado'])),
            Decimal('30.00'),
        )

        self.assertEqual(
            Decimal(str(response.data['total_liquido'])),
            Decimal('50.00'),
        )


class PagamentosValidatorsTests(TestCase):
    """
    Suíte de testes dedicada aos validadores puros e regras de negócio do app pagamentos.
    """

    def setUp(self):
        self.limpar_digitos = staticmethod(limpar_digitos)
        self.validar_valor_minimo_positivo = staticmethod(validar_valor_minimo_positivo)
        self.validar_intervalo_datas = staticmethod(validar_intervalo_datas)
        self.validar_quantidade_vagas_lote = staticmethod(validar_quantidade_vagas_lote)
        self.validar_desconto_isencao = staticmethod(validar_desconto_isencao)
        self.validar_valor_reembolso = staticmethod(validar_valor_reembolso)
        self.validar_numero_cartao = staticmethod(validar_numero_cartao)
        self.validar_cvv = staticmethod(validar_cvv)
        self.validar_validade_cartao = staticmethod(validar_validade_cartao)
        self.validar_dados_cartao = staticmethod(validar_dados_cartao)
        self.validar_payload_pix = staticmethod(validar_payload_pix)
        self.validar_transacao_id = staticmethod(validar_transacao_id)
        self.validar_cobranca_elegivel_para_pagamento = staticmethod(validar_cobranca_elegivel_para_pagamento)
        self.validar_solicitacao_reembolso = staticmethod(validar_solicitacao_reembolso)

    def test_limpar_digitos(self):
        self.assertEqual(self.limpar_digitos('123.456-78'), '12345678')
        self.assertEqual(self.limpar_digitos(None), '')
        self.assertEqual(self.limpar_digitos('abc'), '')
        self.assertEqual(self.limpar_digitos('4111 1111'), '41111111')

    def test_validar_valor_minimo_positivo(self):
        # Válido
        self.validar_valor_minimo_positivo(Decimal('0.01'))
        self.validar_valor_minimo_positivo(Decimal('100.50'))

        # Inválidos
        with self.assertRaises(ValidationError):
            self.validar_valor_minimo_positivo(None)
        with self.assertRaises(ValidationError):
            self.validar_valor_minimo_positivo(Decimal('0.00'))
        with self.assertRaises(ValidationError):
            self.validar_valor_minimo_positivo(Decimal('-5.00'))

    def test_validar_intervalo_datas(self):
        agora = timezone.now()
        depois = agora + timedelta(days=2)
        # Válido
        self.validar_intervalo_datas(agora, depois)

        # Inválidos
        with self.assertRaises(ValidationError):
            self.validar_intervalo_datas(depois, agora)
        with self.assertRaises(ValidationError):
            self.validar_intervalo_datas(agora, agora)

    def test_validar_quantidade_vagas_lote(self):
        # Válido
        self.validar_quantidade_vagas_lote(quantidade_total=50, quantidade_disponivel=30)
        self.validar_quantidade_vagas_lote(quantidade_total=50, quantidade_disponivel=50)

        # Inválidos
        with self.assertRaises(ValidationError):
            self.validar_quantidade_vagas_lote(quantidade_total=0, quantidade_disponivel=0)
        with self.assertRaises(ValidationError):
            self.validar_quantidade_vagas_lote(quantidade_total=10, quantidade_disponivel=15)

    def test_validar_desconto_isencao(self):
        # Total não requer validação de percentual/valor
        self.validar_desconto_isencao(tipo='TOTAL', desconto_percentual=None, desconto_valor=None)

        # Parcial válido por percentual
        self.validar_desconto_isencao(
            tipo='PARCIAL',
            desconto_percentual=Decimal('50.00'),
            desconto_valor=Decimal('0.00'),
            valor_original=Decimal('100.00'),
        )

        # Parcial válido por valor fixo
        self.validar_desconto_isencao(
            tipo='PARCIAL',
            desconto_percentual=Decimal('0.00'),
            desconto_valor=Decimal('30.00'),
            valor_original=Decimal('100.00'),
        )

        # Parcial sem desconto informado
        with self.assertRaises(ValidationError):
            self.validar_desconto_isencao(
                tipo='PARCIAL',
                desconto_percentual=Decimal('0.00'),
                desconto_valor=Decimal('0.00'),
            )

        # Parcial com percentual inválido (> 100)
        with self.assertRaises(ValidationError):
            self.validar_desconto_isencao(
                tipo='PARCIAL',
                desconto_percentual=Decimal('110.00'),
                desconto_valor=Decimal('0.00'),
            )

        # Parcial com valor superior ao original
        with self.assertRaises(ValidationError):
            self.validar_desconto_isencao(
                tipo='PARCIAL',
                desconto_percentual=Decimal('0.00'),
                desconto_valor=Decimal('150.00'),
                valor_original=Decimal('100.00'),
            )

    def test_validar_valor_reembolso(self):
        # Válido
        self.validar_valor_reembolso(Decimal('50.00'), Decimal('100.00'))
        self.validar_valor_reembolso(Decimal('100.00'), Decimal('100.00'))

        # Superior ao pago
        with self.assertRaises(ValidationError):
            self.validar_valor_reembolso(Decimal('100.01'), Decimal('100.00'))

        # Zerado
        with self.assertRaises(ValidationError):
            self.validar_valor_reembolso(Decimal('0.00'), Decimal('100.00'))

    def test_validar_numero_cartao_luhn(self):
        # Número válido gerado pelo algoritmo de Luhn (16 dígitos)
        self.validar_numero_cartao('4000000000000002')
        self.validar_numero_cartao('4532 0151 1283 0366')

        # Comprimento inválido
        with self.assertRaises(ValidationError):
            self.validar_numero_cartao('1234')
        with self.assertRaises(ValidationError):
            self.validar_numero_cartao('123456789012345678901')

        # Dígito verificador de Luhn incorreto
        with self.assertRaises(ValidationError):
            self.validar_numero_cartao('4000000000000003')

    def test_validar_cvv(self):
        self.validar_cvv('123')
        self.validar_cvv('1234')

        with self.assertRaises(ValidationError):
            self.validar_cvv('12')
        with self.assertRaises(ValidationError):
            self.validar_cvv('12345')
        with self.assertRaises(ValidationError):
            self.validar_cvv('abc')

    def test_validar_validade_cartao(self):
        hoje = timezone.now().date()
        ano_futuro = hoje.year + 2

        # Válido futuro
        self.validar_validade_cartao(mes=12, ano=ano_futuro)
        # Válido ano 2 dígitos
        self.validar_validade_cartao(mes=12, ano=str(ano_futuro)[-2:])

        # Mês inválido
        with self.assertRaises(ValidationError):
            self.validar_validade_cartao(mes=13, ano=ano_futuro)
        with self.assertRaises(ValidationError):
            self.validar_validade_cartao(mes=0, ano=ano_futuro)

        # Cartão expirado (ano passado)
        with self.assertRaises(ValidationError):
            self.validar_validade_cartao(mes=1, ano=hoje.year - 1)

    def test_validar_dados_cartao(self):
        hoje = timezone.now().date()
        dados_validos = {
            'numero_cartao': '4000000000000002',
            'cvv': '123',
            'mes_expiracao': 12,
            'ano_expiracao': hoje.year + 2,
            'nome_titular': 'Maria Silva',
        }
        self.validar_dados_cartao(dados_validos, exigir_completo=True)

        # Nome titular curto
        dados_nome_curto = {**dados_validos, 'nome_titular': 'Al'}
        with self.assertRaises(ValidationError):
            self.validar_dados_cartao(dados_nome_curto, exigir_completo=True)

        # Sem dados
        with self.assertRaises(ValidationError):
            self.validar_dados_cartao(None)

    def test_validar_payload_pix(self):
        pix_valido = '00020126580014BR.GOV.BCB.PIX0136123e4567-e89b-12d3-a456-4266141740005204000053039865802BR5913SGIE6008SALVADOR62070503***6304ABCD'
        self.validar_payload_pix(pix_valido)

        with self.assertRaises(ValidationError):
            self.validar_payload_pix('')
        with self.assertRaises(ValidationError):
            self.validar_payload_pix('payload_invalido_sem_emvco')

    def test_validar_transacao_id(self):
        self.validar_transacao_id('TX-123456789')

        with self.assertRaises(ValidationError):
            self.validar_transacao_id('')
        with self.assertRaises(ValidationError):
            self.validar_transacao_id(' ' * 10)
        with self.assertRaises(ValidationError):
            self.validar_transacao_id('A' * 256)

    def test_validar_cobranca_elegivel_para_pagamento(self):
        class MockCobranca:
            status = 'PENDENTE'
            esta_vencida = False

        cobranca = MockCobranca()
        self.validar_cobranca_elegivel_para_pagamento(cobranca)

        cobranca.status = 'PAGA'
        with self.assertRaises(ValidationError):
            self.validar_cobranca_elegivel_para_pagamento(cobranca)

        cobranca.status = 'PENDENTE'
        cobranca.esta_vencida = True
        with self.assertRaises(ValidationError):
            self.validar_cobranca_elegivel_para_pagamento(cobranca)

    def test_validar_solicitacao_reembolso(self):
        class MockPagamento:
            status = 'APROVADO'
            data_pagamento = timezone.now()

        pagamento = MockPagamento()
        self.validar_solicitacao_reembolso(pagamento, limite_dias=7)

        # Não aprovado
        pagamento.status = 'PROCESSANDO'
        with self.assertRaises(ValidationError):
            self.validar_solicitacao_reembolso(pagamento)

        # Já possui reembolso
        pagamento.status = 'APROVADO'
        pagamento.reembolso = object()
        with self.assertRaises(ValidationError):
            self.validar_solicitacao_reembolso(pagamento)

        # Fora do prazo
        delattr(pagamento, 'reembolso')
        pagamento.data_pagamento = timezone.now() - timedelta(days=10)
        with self.assertRaises(ValidationError):
            self.validar_solicitacao_reembolso(pagamento, limite_dias=7)
