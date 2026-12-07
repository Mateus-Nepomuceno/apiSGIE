from datetime import date, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from eventos.models import CategoriaEvento, Evento, StatusEvento
from pagamentos.models import Cobranca
from usuarios.models import Usuario

from .models import Inscricao


class InscricaoViewSetTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.organizador = Usuario.objects.create_user(
            email='org.inscricao@example.com',
            cpf='11144477735',
            nome_completo='Organizador Teste',
            data_nascimento=date(1990, 1, 1),
            telefone='71999990001',
            password='SenhaForte123!',
        )
        self.participante_1 = Usuario.objects.create_user(
            email='part1.inscricao@example.com',
            cpf='52998224725',
            nome_completo='Participante Um',
            data_nascimento=date(1995, 5, 10),
            telefone='71999990002',
            password='SenhaForte123!',
        )
        self.participante_2 = Usuario.objects.create_user(
            email='part2.inscricao@example.com',
            cpf='15350946056',
            nome_completo='Participante Dois',
            data_nascimento=date(1996, 6, 15),
            telefone='71999990003',
            password='SenhaForte123!',
        )

        data_futura = timezone.now().date() + timedelta(days=30)
        self.evento_gratuito = Evento.objects.create(
            usuario_representante=self.organizador,
            nome='Workshop De Python Gratuito',
            descricao='Evento gratuito com 1 vaga.',
            data=data_futura,
            hora_inicio=time(9, 0),
            hora_fim=time(12, 0),
            local='Auditório Central',
            capacidade=1,
            categoria=CategoriaEvento.WORKSHOP,
            status=StatusEvento.INSCRICOES_ABERTAS,
            e_gratuito=True,
            preco=Decimal('0.00'),
        )
        self.evento_pago = Evento.objects.create(
            usuario_representante=self.organizador,
            nome='Congresso De Engenharia Pago',
            descricao='Evento pago com cobrança automática.',
            data=data_futura + timedelta(days=5),
            hora_inicio=time(14, 0),
            hora_fim=time(18, 0),
            local='Auditório Principal',
            capacidade=50,
            categoria=CategoriaEvento.CONGRESSO,
            status=StatusEvento.INSCRICOES_ABERTAS,
            e_gratuito=False,
            preco=Decimal('120.00'),
        )

    def test_endpoint_minhas_inscricoes_retorna_200_e_filtra(self):
        Inscricao.objects.create(
            usuario=self.participante_1,
            evento=self.evento_gratuito,
            status='confirmada',
        )
        Inscricao.objects.create(
            usuario=self.participante_2,
            evento=self.evento_pago,
            status='pendente_pagamento',
        )

        self.client.force_authenticate(user=self.participante_1)
        response = self.client.get('/api/sgie/v1/inscricoes/minhas/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['evento_nome'], self.evento_gratuito.nome)
        self.assertIsNotNone(response.data[0]['codigo_ingresso'])

        response_busca = self.client.get('/api/sgie/v1/inscricoes/minhas/?busca=Inexistente')
        self.assertEqual(response_busca.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response_busca.data), 0)

    def test_cancelar_inscricao_faz_soft_cancel_e_promove_lista_espera(self):
        inscricao_1 = Inscricao.objects.create(
            usuario=self.participante_1,
            evento=self.evento_gratuito,
            status='confirmada',
        )
        inscricao_2 = Inscricao.objects.create(
            usuario=self.participante_2,
            evento=self.evento_gratuito,
            status='lista_espera',
        )

        self.client.force_authenticate(user=self.participante_1)
        response = self.client.delete(f'/api/sgie/v1/inscricoes/{inscricao_1.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        inscricao_1.refresh_from_db()
        inscricao_2.refresh_from_db()
        self.assertEqual(inscricao_1.status, 'cancelada')
        self.assertEqual(inscricao_2.status, 'confirmada')

    def test_criar_inscricao_em_evento_pago_gera_cobranca(self):
        self.client.force_authenticate(user=self.participante_1)
        response = self.client.post(
            '/api/sgie/v1/inscricoes/',
            {'evento': self.evento_pago.id},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['status'], 'pendente_pagamento')
        self.assertIsNotNone(response.data['cobranca_id'])
        self.assertTrue(Cobranca.objects.filter(pk=response.data['cobranca_id']).exists())
