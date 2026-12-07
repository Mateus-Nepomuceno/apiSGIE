import logging
import secrets
from datetime import timedelta
from typing import Any, Dict, Optional, Union

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from rest_framework.exceptions import ValidationError as DRFValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import (
    MAX_TENTATIVAS_CODIGO,
    CodigoRecuperacao,
    PapelContextual,
    PerfilOrganizador,
    Usuario,
)

logger = logging.getLogger(__name__)


class UsuarioService:
    """
    Camada de Serviços do Módulo de Usuários.
    Isola a lógica de negócio, integrações externas e RBAC contextual para consumo interno e por outras Squads.
    """

    @staticmethod
    def cadastrar_usuario(  # noqa: PLR0913, PLR0917
        nome_completo: str,
        email: str,
        cpf: str,
        data_nascimento,
        telefone: str,
        password: str,
        **extra_fields,
    ) -> Usuario:
        """Cria e persiste um novo usuário no banco de dados com senha criptografada (RF01, RN01)."""
        return Usuario.objects.create_user(
            email=email,
            cpf=cpf,
            nome_completo=nome_completo,
            data_nascimento=data_nascimento,
            telefone=telefone,
            password=password,
            **extra_fields,
        )

    @staticmethod
    def autenticar_usuario(request, identificador: str, senha: str) -> Optional[Usuario]:
        """Autentica usuário utilizando o backend híbrido por e-mail ou CPF (RF02)."""
        return authenticate(request, identificador=identificador, password=senha)

    @staticmethod
    def gerar_codigo_recuperacao(email: str) -> bool:
        """
        Gera um código aleatório seguro de 6 dígitos com expiração de 15 minutos (RF03).
        Retorna True mesmo se o e-mail não existir para evitar enumeração de contas.
        """
        email_limpo = str(email).lower().strip()
        usuario = Usuario.objects.filter(email__iexact=email_limpo, is_active=True).first()

        if not usuario:
            return True

        codigo_gerado = f'{secrets.randbelow(900000) + 100000}'
        expira_em = timezone.now() + timedelta(minutes=15)

        with transaction.atomic():
            # Invalida códigos anteriores não utilizados deste usuário
            CodigoRecuperacao.objects.filter(usuario=usuario, utilizado=False).update(utilizado=True)
            CodigoRecuperacao.objects.create(
                usuario=usuario,
                codigo=codigo_gerado,
                canal='EMAIL',
                expira_em=expira_em,
            )

        assunto = 'SGIE - Código para Recuperação de Senha'
        mensagem = f'Olá, {usuario.nome_completo}.\n\nSeu código de verificação para redefinição de senha no SGIE é: {codigo_gerado}\n\nEste código possui validade de 15 minutos e consumo único.\nCaso você não tenha solicitado esta alteração, ignore esta mensagem.'
        remetente = getattr(settings, 'DEFAULT_FROM_EMAIL', 'sgie@universidade.edu.br')

        try:
            send_mail(
                subject=assunto,
                message=mensagem,
                from_email=remetente,
                recipient_list=[usuario.email],
                fail_silently=False,
            )
        except Exception as exc:
            logger.exception('Falha no envio de e-mail de recuperação para %s: %s', usuario.email, exc)
            raise DRFValidationError(
                _('Não foi possível enviar o e-mail de recuperação no momento. Tente novamente mais tarde.'),
                code='erro_envio_email',
            ) from exc

        return True

    @staticmethod
    def redefinir_senha_com_codigo(email: str, codigo: str, nova_senha: str) -> bool:
        """Valida o código de 6 dígitos e aplica a nova senha criptografada (RF03)."""
        email_limpo = str(email).lower().strip()
        usuario = Usuario.objects.filter(email__iexact=email_limpo, is_active=True).first()

        if not usuario:
            raise ValidationError(_('Código de verificação inválido ou expirado.'), code='codigo_invalido')

        codigo_registro = (
            CodigoRecuperacao.objects
            .filter(
                usuario=usuario,
                utilizado=False,
            )
            .order_by('-criado_em')
            .first()
        )

        if not codigo_registro or not codigo_registro.is_valido():
            raise ValidationError(_('Código de verificação inválido ou expirado.'), code='codigo_invalido')

        if codigo_registro.codigo != str(codigo).strip():
            codigo_registro.tentativas += 1
            if codigo_registro.tentativas >= MAX_TENTATIVAS_CODIGO:
                codigo_registro.utilizado = True
                codigo_registro.save(update_fields=['tentativas', 'utilizado'])
                raise ValidationError(_('Código de verificação bloqueado por excesso de tentativas.'), code='codigo_bloqueado')
            codigo_registro.save(update_fields=['tentativas'])
            raise ValidationError(_('Código de verificação inválido ou expirado.'), code='codigo_invalido')

        with transaction.atomic():
            usuario.set_password(nova_senha)
            usuario.save(update_fields=['password'])
            codigo_registro.marcar_como_usado()

        return True

    @staticmethod
    def atualizar_perfil_organizador(
        usuario: Usuario,
        foto_de_perfil=None,
        banner=None,
        bio_do_organizador: Optional[str] = None,
        homologado: Optional[bool] = None,
    ) -> PerfilOrganizador:
        """Atualiza ou cria o perfil estendido para qualificá-lo a Organizador (RF04, RN04)."""
        perfil, criado = PerfilOrganizador.objects.get_or_create(usuario=usuario)

        campos_atualizados = []
        if foto_de_perfil is not None:
            perfil.foto_de_perfil = foto_de_perfil
            campos_atualizados.append('foto_de_perfil')
        if banner is not None:
            perfil.banner = banner
            campos_atualizados.append('banner')
        if bio_do_organizador is not None:
            perfil.bio_do_organizador = bio_do_organizador.strip()
            campos_atualizados.append('bio_do_organizador')
        if homologado is not None:
            perfil.homologado = homologado
            campos_atualizados.append('homologado')

        if campos_atualizados and not criado:
            perfil.save(update_fields=campos_atualizados + ['atualizado_em'])
        else:
            perfil.save()
        return perfil

    @staticmethod
    def obter_dados_cadastrais(usuario_id: Union[int, str, Any]) -> Optional[Dict[str, Any]]:
        """
        Contrato público de fornecimento de dados para outros módulos (RN06).
        Consumido por Gestão de Eventos, Inscrições, Certificados e Financeiro.
        """
        try:
            usuario = Usuario.objects.filter(pk=usuario_id, is_active=True).first()
        except (ValidationError, ValueError):
            return None

        if not usuario:
            return None

        return {
            'id': str(usuario.id),
            'nome_completo': usuario.nome_completo,
            'email': usuario.email,
            'cpf': usuario.cpf_formatado,
            'cpf_limpo': usuario.cpf,
            'data_nascimento': usuario.data_nascimento.isoformat() if usuario.data_nascimento else None,
            'telefone': usuario.telefone,
            'is_organizador': usuario.is_organizador(),
        }

    @staticmethod
    def verificar_papel_evento(
        usuario_ou_id: Union[Usuario, int, str, Any],
        evento_id: int,
        papel_esperado: Optional[str] = None,
        papel: Optional[str] = None,
    ) -> bool:
        """
        Verifica se o usuário possui determinado papel em um evento específico (RN03, RN05).
        Utilizado pelos módulos de Submissão (Autor) e Avaliação (Avaliador).
        """
        papel_alvo = papel_esperado or papel
        if not papel_alvo:
            return False

        try:
            ev_id = int(evento_id)
        except (ValueError, TypeError):
            return False

        if isinstance(usuario_ou_id, Usuario):
            if not usuario_ou_id.is_active:
                return False
            usuario_id = usuario_ou_id.id
        else:
            usuario_id = usuario_ou_id

        try:
            return PapelContextual.objects.filter(
                usuario_id=usuario_id,
                usuario__is_active=True,
                evento_id=ev_id,
                papel=papel_alvo,
                ativo=True,
            ).exists()
        except (ValidationError, ValueError):
            return False

    @staticmethod
    def atribuir_papel_evento(
        usuario_ou_id: Union[Usuario, int, str, Any],
        evento_id: int,
        papel: str,
        ativo: bool = True,
    ) -> PapelContextual:
        """Concede ou atualiza papel contextual de um usuário em determinado evento (RN02, RN03)."""
        try:
            ev_id = int(evento_id)
        except (ValueError, TypeError) as exc:
            raise ValidationError(_('Identificador do evento inválido.')) from exc

        if isinstance(usuario_ou_id, Usuario):
            usuario = usuario_ou_id
        else:
            try:
                usuario = Usuario.objects.get(pk=usuario_ou_id)
            except (Usuario.DoesNotExist, ValidationError, ValueError) as exc:
                raise ValidationError(_('Usuário inválido ou não encontrado.')) from exc

        papel_obj, _criado = PapelContextual.objects.update_or_create(
            usuario=usuario,
            evento_id=ev_id,
            papel=papel,
            defaults={'ativo': ativo},
        )
        return papel_obj

    @staticmethod
    def is_organizador_homologado(usuario_ou_id: Union[Usuario, int, str, Any]) -> bool:
        """Verifica se o usuário tem permissão para criar e gerir novos eventos (RF05, RN04)."""
        if isinstance(usuario_ou_id, Usuario):
            return usuario_ou_id.is_organizador()
        try:
            usuario = Usuario.objects.filter(pk=usuario_ou_id).first()
        except (ValidationError, ValueError):
            return False
        if not usuario:
            return False
        return usuario.is_organizador()
