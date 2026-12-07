from datetime import date, time, timedelta
from rest_framework import status
from rest_framework.test import APITestCase

from usuarios.models import PerfilOrganizador, Usuario
from eventos.models import EquipeOrganizadora, Evento, RegraSubmissao, StatusEvento
from eventos.services import EventoService
from inscricao.models import Inscricao
from pagamentos.models import Cobranca, StatusCobranca


class PermissoesEventoTestCase(APITestCase):
    def setUp(self):
        # 1. Usuário Dono / Representante (Organizador Homologado)
        self.dono = Usuario.objects.create_user(
            email='organizador@teste.com',
            cpf='11122233344',
            nome_completo='Organizador Dono',
            data_nascimento=date(1990, 5, 10),
            telefone='61988887777',
            password='SenhaSegura123!',
        )
        PerfilOrganizador.objects.create(usuario=self.dono, homologado=True)

        # 2. Usuário Não-Dono (Outro Usuário)
        self.nao_dono = Usuario.objects.create_user(
            email='outro@teste.com',
            cpf='55566677788',
            nome_completo='Outro Usuário',
            data_nascimento=date(1995, 8, 20),
            telefone='61977776666',
            password='SenhaSegura123!',
        )

        self.admin = Usuario.objects.create_user(
            email='admin@teste.com',
            cpf='99988877766',
            nome_completo='Admin',
            data_nascimento=date(1980, 1, 1),
            telefone='61966665555',
            password='SenhaSegura123!',
            is_staff=True,
        )

        # 3. Evento criado pelo dono
        self.evento = Evento.objects.create(
            usuario_representante=self.dono,
            nome='Congresso De Teste De Permissoes',
            descricao='Descrição de teste para validação de permissões de gestão.',
            data=date.today() + timedelta(days=30),
            hora_inicio=time(9, 0),
            hora_fim=time(18, 0),
            local='Campus Universitário',
            capacidade=100,
            status=StatusEvento.PUBLICADO,
        )

    def test_usuario_pode_gerenciar_evento_service(self):
        """Apenas o representante ou organizador contextual pode gerenciar o evento."""
        self.assertTrue(EventoService.usuario_pode_gerenciar_evento(self.dono, self.evento))
        self.assertFalse(EventoService.usuario_pode_gerenciar_evento(self.nao_dono, self.evento))

    def test_usuario_autenticado_nao_homologado_pode_criar_evento(self):
        self.assertFalse(self.nao_dono.is_organizador())
        self.client.force_authenticate(user=self.nao_dono)

        response = self.client.post('/api/sgie/v1/eventos/', {
            'nome': 'Evento Criado Sem Homologacao',
            'descricao': 'Usuário autenticado sem perfil homologado pode criar.',
            'data': (date.today() + timedelta(days=60)).isoformat(),
            'hora_inicio': '09:00',
            'hora_fim': '17:00',
            'local': 'Auditório',
            'capacidade': 40,
            'usuario_representante': self.dono.id,
            'status': StatusEvento.PUBLICADO,
        }, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        evento = Evento.objects.get(pk=response.data['id'])
        self.assertEqual(evento.usuario_representante_id, self.nao_dono.id)
        self.assertEqual(evento.status, StatusEvento.RASCUNHO)

    def test_nao_dono_nao_pode_alterar_informacoes_evento(self):
        """Usuário autenticado que não é dono recebe 403 Forbidden ao tentar atualizar informações."""
        self.client.force_authenticate(user=self.nao_dono)
        url = f'/api/sgie/v1/eventos/{self.evento.id}/'
        resp = self.client.patch(url, {'nome': 'Nome Alterado Ilicitamente'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_nao_dono_nao_pode_mudar_status_evento(self):
        """Usuário autenticado que não é dono recebe 403 Forbidden ao tentar mudar status do evento."""
        self.client.force_authenticate(user=self.nao_dono)

        # Tentar abrir inscrições
        url_abrir = f'/api/sgie/v1/eventos/{self.evento.id}/abrir-inscricoes/'
        resp_abrir = self.client.post(url_abrir)
        self.assertEqual(resp_abrir.status_code, status.HTTP_403_FORBIDDEN)

        # Tentar cancelar
        url_cancelar = f'/api/sgie/v1/eventos/{self.evento.id}/cancelar/'
        resp_cancelar = self.client.post(url_cancelar, {'motivo': 'Motivo indevido'}, format='json')
        self.assertEqual(resp_cancelar.status_code, status.HTTP_403_FORBIDDEN)

        # Tentar finalizar
        url_finalizar = f'/api/sgie/v1/eventos/{self.evento.id}/finalizar/'
        resp_finalizar = self.client.post(url_finalizar)
        self.assertEqual(resp_finalizar.status_code, status.HTTP_403_FORBIDDEN)

    def test_dono_pode_mudar_status_evento(self):
        """Dono do evento consegue realizar as transições regimentais com sucesso."""
        self.client.force_authenticate(user=self.dono)

        # Abrir inscrições
        url_abrir = f'/api/sgie/v1/eventos/{self.evento.id}/abrir-inscricoes/'
        resp_abrir = self.client.post(url_abrir)
        self.assertEqual(resp_abrir.status_code, status.HTTP_200_OK)

        self.evento.refresh_from_db()
        self.assertEqual(self.evento.status, StatusEvento.INSCRICOES_ABERTAS)

    def test_admin_pode_gerenciar_evento_privado_em_rascunho(self):
        self.evento.visibilidade = 'Privado'
        self.evento.status = StatusEvento.RASCUNHO
        self.evento.save()
        self.client.force_authenticate(user=self.admin)

        response = self.client.patch(
            f'/api/sgie/v1/eventos/{self.evento.id}/',
            {'descricao': 'Descrição revisada pelo administrador.'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.evento.refresh_from_db()
        self.assertEqual(self.evento.descricao, 'Descrição revisada pelo administrador.')

    def test_admin_pode_finalizar_evento_privado(self):
        self.evento.visibilidade = 'Privado'
        self.evento.status = StatusEvento.RASCUNHO
        self.evento.save()
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            f'/api/sgie/v1/eventos/{self.evento.id}/finalizar/'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.evento.refresh_from_db()
        self.assertEqual(self.evento.status, StatusEvento.FINALIZADO)

    def test_nao_dono_nao_pode_criar_subrecursos_em_evento_alheio(self):
        self.client.force_authenticate(user=self.nao_dono)

        resposta_equipe = self.client.post(
            '/api/sgie/v1/organizadores-evento/',
            {'evento': self.evento.id, 'nome': 'Terceiro', 'email_publico': 'terceiro@example.com'},
            format='json',
        )
        resposta_regra = self.client.post(
            '/api/sgie/v1/regras-submissao/',
            {'evento': self.evento.id, 'aceita_submissao': False},
            format='json',
        )

        self.assertEqual(resposta_equipe.status_code, status.HTTP_403_FORBIDDEN, resposta_equipe.data)
        self.assertEqual(resposta_regra.status_code, status.HTTP_403_FORBIDDEN, resposta_regra.data)
        self.assertFalse(EquipeOrganizadora.objects.filter(evento=self.evento, nome='Terceiro').exists())
        self.assertFalse(RegraSubmissao.objects.filter(evento=self.evento).exists())

    def test_listas_de_subrecursos_nao_expoem_evento_privado(self):
        self.evento.visibilidade = 'Privado'
        self.evento.save(update_fields=['visibilidade'])
        EquipeOrganizadora.objects.create(
            evento=self.evento,
            nome='Equipe Privada Fixture',
            email_publico='privado-fixture@example.test',
        )
        regra = RegraSubmissao.objects.create(evento=self.evento, aceita_submissao=False)

        self.client.force_authenticate(user=self.nao_dono)
        resposta_equipe = self.client.get('/api/sgie/v1/organizadores-evento/')
        resposta_regras = self.client.get('/api/sgie/v1/regras-submissao/')

        self.assertNotIn('privado-fixture@example.test', str(resposta_equipe.data))
        self.assertNotIn(str(regra.id), str(resposta_regras.data))

    def test_patch_nao_pode_cancelar_evento_fora_do_fluxo_proprio(self):
        self.client.force_authenticate(user=self.dono)

        response = self.client.patch(
            f'/api/sgie/v1/eventos/{self.evento.id}/',
            {'status': StatusEvento.CANCELADO},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.evento.refresh_from_db()
        self.assertEqual(self.evento.status, StatusEvento.PUBLICADO)
        self.assertIsNone(self.evento.cancelado_em)

    def test_criacao_nao_publica_evento_passado_por_status_no_payload(self):
        self.client.force_authenticate(user=self.dono)

        response = self.client.post(
            '/api/sgie/v1/eventos/',
            {
                'nome': 'Evento Passado De Teste',
                'descricao': 'Evento passado deve permanecer em rascunho.',
                'data': (date.today() - timedelta(days=1)).isoformat(),
                'hora_inicio': '09:00',
                'hora_fim': '18:00',
                'local': 'Auditório',
                'capacidade': 50,
                'status': StatusEvento.PUBLICADO,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertNotEqual(response.data['status'], StatusEvento.PUBLICADO)
        self.assertEqual(response.data['status'], StatusEvento.RASCUNHO)

    def _payload_evento(self, **overrides):
        payload = {
            'nome': 'Evento Público De Teste',
            'descricao': 'Evento criado por usuário autenticado sem homologação.',
            'data': (date.today() + timedelta(days=60)).isoformat(),
            'hora_inicio': '09:00',
            'hora_fim': '17:00',
            'local_tipo': 'Auditório',
            'local': 'Auditório Central',
            'modalidade': 'Presencial',
            'capacidade': 40,
            'categoria': 'Congresso',
            'e_gratuito': True,
            'visibilidade': 'Público',
        }
        payload.update(overrides)
        return payload

    def test_usuario_anonimo_nao_pode_criar_evento(self):
        payload = self._payload_evento(
            usuario_representante=self.dono.id,
            status=StatusEvento.PUBLICADO,
        )

        response = self.client.post('/api/sgie/v1/eventos/', payload, format='json')

        self.assertIn(response.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])
        self.assertFalse(Evento.objects.filter(nome=payload['nome']).exists())

    def test_usuario_nao_homologado_define_equipe_e_janela(self):
        self.assertFalse(self.nao_dono.is_organizador())
        self.client.force_authenticate(user=self.nao_dono)
        payload = self._payload_evento(
            organizadores=[{
                'nome': 'Equipe declarada',
                'email_publico': 'equipe@example.test',
                'papel_funcao': 'Coordenação',
            }],
            regra_submissao={
                'aceita_submissao': True,
                'data_hora_inicio': '2027-01-01T09:00:00Z',
                'data_hora_fim': '2027-01-31T17:00:00Z',
            },
        )

        response = self.client.post('/api/sgie/v1/eventos/', payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        evento = Evento.objects.get(pk=response.data['id'])
        self.assertEqual(evento.usuario_representante_id, self.nao_dono.id)
        self.assertEqual(evento.status, StatusEvento.CONFIGURACAO)
        self.assertEqual(evento.organizadores.get().nome, 'Equipe declarada')
        self.assertEqual(evento.organizadores.get().email_publico, 'equipe@example.test')
        self.assertTrue(evento.regra_submissao.aceita_submissao)

    def test_patch_aumento_capacidade_promove_proxima_inscricao_da_fila(self):
        participante_1 = Usuario.objects.create_user(
            email='fila1@teste.com', cpf='52998224725', nome_completo='Fila Um',
            data_nascimento=date(1990, 1, 1), telefone='61911111111', password='SenhaSegura123!',
        )
        participante_2 = Usuario.objects.create_user(
            email='fila2@teste.com', cpf='15350946056', nome_completo='Fila Dois',
            data_nascimento=date(1990, 1, 1), telefone='61911111112', password='SenhaSegura123!',
        )
        Inscricao.objects.create(usuario=participante_1, evento=self.evento, status='confirmada')
        aguardando = Inscricao.objects.create(usuario=participante_2, evento=self.evento, status='lista_espera')
        self.client.force_authenticate(user=self.dono)

        response = self.client.patch(
            f'/api/sgie/v1/eventos/{self.evento.id}/',
            {'capacidade': 101},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        aguardando.refresh_from_db()
        self.assertEqual(aguardando.status, 'confirmada')

    def test_patch_aumento_capacidade_gera_cobranca_para_fila_em_evento_pago(self):
        participante_1 = Usuario.objects.create_user(
            email='fila-paga1@teste.com', cpf='52998224725', nome_completo='Fila Paga Um',
            data_nascimento=date(1990, 1, 1), telefone='61911111111', password='SenhaSegura123!',
        )
        participante_2 = Usuario.objects.create_user(
            email='fila-paga2@teste.com', cpf='15350946056', nome_completo='Fila Paga Dois',
            data_nascimento=date(1990, 1, 1), telefone='61911111112', password='SenhaSegura123!',
        )
        self.evento.e_gratuito = False
        self.evento.preco = 75
        self.evento.save(update_fields=['e_gratuito', 'preco'])
        Inscricao.objects.create(usuario=participante_1, evento=self.evento, status='confirmada')
        aguardando = Inscricao.objects.create(usuario=participante_2, evento=self.evento, status='lista_espera')
        self.client.force_authenticate(user=self.dono)

        response = self.client.patch(
            f'/api/sgie/v1/eventos/{self.evento.id}/',
            {'capacidade': 101},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        aguardando.refresh_from_db()
        self.assertEqual(aguardando.status, 'pendente_pagamento')
        cobranca = Cobranca.objects.get(inscricao=aguardando)
        self.assertEqual(cobranca.status, StatusCobranca.PENDENTE)
        self.assertEqual(cobranca.valor_final, 75)
