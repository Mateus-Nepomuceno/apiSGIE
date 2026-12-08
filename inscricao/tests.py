from datetime import date, time, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

from django.contrib import admin
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, override_settings
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from eventos.models import CategoriaEvento, Evento, StatusEvento
from pagamentos.models import Cobranca
from usuarios.models import Usuario

from .models import Inscricao
from .admin import InscricaoAdmin
from .services import processar_fila_espera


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

    def test_comprovante_de_inscricao_tem_arquivo_e_url_no_endpoint_do_dono(self):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            inscricao = Inscricao.objects.create(
                usuario=self.participante_1,
                evento=self.evento_gratuito,
                status='confirmada',
                comprovante=SimpleUploadedFile(
                    'vinculo-fixture.pdf',
                    b'%PDF-1.4 fixture sem dados pessoais',
                    content_type='application/pdf',
                ),
            )
            self.client.force_authenticate(user=self.participante_1)

            response = self.client.get('/api/sgie/v1/inscricoes/minhas/')

            self.assertEqual(response.status_code, status.HTTP_200_OK)
            registro = next(item for item in response.data if item['id'] == inscricao.id)
            caminho = urlparse(registro['comprovante']).path
            self.assertIn(f'/inscricoes/{inscricao.id}/comprovante/', caminho)
            self.assertTrue(Path(media_root, inscricao.comprovante.name).is_file())

            resposta_arquivo = self.client.get(caminho)
            self.assertEqual(resposta_arquivo.status_code, status.HTTP_200_OK)
            self.assertIn(b'fixture sem dados pessoais', b''.join(resposta_arquivo.streaming_content))

            self.client.force_authenticate(user=self.organizador)
            resposta_organizador = self.client.get(caminho)
            self.assertEqual(resposta_organizador.status_code, status.HTTP_200_OK)

            self.client.force_authenticate(user=self.participante_2)
            resposta_outro_usuario = self.client.get(caminho)
            self.assertEqual(resposta_outro_usuario.status_code, status.HTTP_404_NOT_FOUND)

            inscricao_sem_arquivo = Inscricao.objects.create(
                usuario=self.participante_2,
                evento=self.evento_pago,
                status='confirmada',
            )
            inscricao_sem_arquivo.comprovante.name = 'comprovantes/fixture-ausente.jpg'
            inscricao_sem_arquivo.save(update_fields=['comprovante'])
            resposta_arquivo_ausente = self.client.get(
                f'/api/sgie/v1/inscricoes/{inscricao_sem_arquivo.id}/comprovante/'
            )
            self.assertEqual(resposta_arquivo_ausente.status_code, status.HTTP_404_NOT_FOUND)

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

    def test_aumentar_capacidade_promove_fila_de_espera(self):
        Inscricao.objects.create(
            usuario=self.participante_1,
            evento=self.evento_gratuito,
            status='confirmada',
        )
        aguardando = Inscricao.objects.create(
            usuario=self.participante_2,
            evento=self.evento_gratuito,
            status='lista_espera',
        )
        Evento.objects.filter(pk=self.evento_gratuito.pk).update(capacidade=2)

        processar_fila_espera(self.evento_gratuito)

        aguardando.refresh_from_db()
        self.assertEqual(aguardando.status, 'confirmada')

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

    def test_criar_inscricao_exige_comprovante_quando_evento_configura(self):
        self.evento_gratuito.necessita_comprovante = True
        self.evento_gratuito.save(update_fields=['necessita_comprovante'])
        self.client.force_authenticate(user=self.participante_1)

        response = self.client.post(
            '/api/sgie/v1/inscricoes/',
            {'evento': self.evento_gratuito.id},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('comprovante', response.data)
        self.assertFalse(Inscricao.objects.filter(usuario=self.participante_1, evento=self.evento_gratuito).exists())

    def test_nao_cria_inscricao_apos_encerramento_do_prazo(self):
        Evento.objects.filter(pk=self.evento_gratuito.pk).update(data=timezone.localdate() - timedelta(days=1))
        self.client.force_authenticate(user=self.participante_1)

        response = self.client.post(
            '/api/sgie/v1/inscricoes/',
            {'evento': self.evento_gratuito.id},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Inscricao.objects.filter(usuario=self.participante_1, evento=self.evento_gratuito).exists())

    def test_busca_admin_de_inscricoes_usa_campos_existentes(self):
        Inscricao.objects.create(usuario=self.participante_1, evento=self.evento_gratuito, status='confirmada')
        model_admin = InscricaoAdmin(Inscricao, admin.site)
        request = RequestFactory().get('/admin/inscricao/inscricao/', {'q': 'Participante Um'})

        resultado, _ = model_admin.get_search_results(request, Inscricao.objects.all(), 'Participante Um')

        self.assertEqual(list(resultado), list(Inscricao.objects.all()))
