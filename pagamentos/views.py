import csv
import hmac
import logging
from decimal import Decimal
from io import BytesIO
from typing import override
from xml.sax.saxutils import escape

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from eventos.models import Evento
from pagamentos.models import (
    CategoriaPreco,
    Certificado,
    Cobranca,
    Lote,
    Pagamento,
    Reembolso,
    StatusCobranca,
    StatusPagamento,
    StatusReembolso,
)
from pagamentos.permissions import (
    IsDonoDoObjetoOuOrganizador,
    IsOrganizadorDoEventoOuAdmin,
    usuario_e_organizador_ou_admin,
)
from pagamentos.serializers import (
    CategoriaPrecoSerializer,
    CertificadoSerializer,
    CobrancaSerializer,
    ConcederIsencaoInputSerializer,
    CriarCobrancaInputSerializer,
    LoteSerializer,
    PagamentoSerializer,
    ProcessarPagamentoInputSerializer,
    ReembolsoSerializer,
    SolicitarReembolsoInputSerializer,
    WebhookPagamentoSerializer,
)
from pagamentos.services import ServicoCobranca, ServicoPagamento
from usuarios.models import Papel

logger = logging.getLogger(__name__)


def get_eventos_organizados_ids(user) -> list[int]:
    """Retorna a lista de IDs de eventos onde o usuário atua como organizador."""
    if not user or not user.is_authenticated:
        return []
    return list(user.papeis_contextuais.filter(papel=Papel.ORGANIZADOR, ativo=True).values_list('evento_id', flat=True))


class CategoriaPrecoViewSet(viewsets.ModelViewSet):
    """
    CRUD de categorias de preço do evento (UC2).
    Apenas organizadores do evento ou administradores podem criar ou alterar.
    """

    queryset = CategoriaPreco.objects.select_related('evento').all()
    serializer_class = CategoriaPrecoSerializer
    permission_classes = [IsOrganizadorDoEventoOuAdmin]

    @override
    def get_queryset(self):
        queryset = super().get_queryset()
        evento_id = self.request.query_params.get('evento')

        if evento_id:
            queryset = queryset.filter(evento_id=evento_id)

        return queryset

    def _validar_permissao_evento(self, evento):
        if not usuario_e_organizador_ou_admin(
            self.request.user, evento
        ):
            raise PermissionDenied(
                'Você não possui autorização para gerenciar '
                'categorias de preço deste evento.'
            )

    @override
    def perform_create(self, serializer):
        evento = serializer.validated_data['evento']
        self._validar_permissao_evento(evento)
        serializer.save()

    @override
    def perform_update(self, serializer):
        evento = serializer.validated_data.get(
            'evento',
            serializer.instance.evento
        )
        self._validar_permissao_evento(evento)
        serializer.save()


class LoteViewSet(viewsets.ModelViewSet):
    """
    CRUD de lotes e vagas para categorias de preço (UC2).
    Apenas organizadores do evento ou administradores podem criar ou alterar.
    """

    queryset = Lote.objects.select_related(
        'categoria_preco__evento'
    ).all()
    serializer_class = LoteSerializer
    permission_classes = [IsOrganizadorDoEventoOuAdmin]

    @override
    def get_queryset(self):
        queryset = super().get_queryset()
        categoria_id = self.request.query_params.get('categoria')
        evento_id = self.request.query_params.get('evento')

        if categoria_id:
            queryset = queryset.filter(
                categoria_preco_id=categoria_id
            )

        if evento_id:
            queryset = queryset.filter(
                categoria_preco__evento_id=evento_id
            )

        return queryset

    def _validar_permissao_categoria(self, categoria):
        evento = categoria.evento

        if not usuario_e_organizador_ou_admin(
            self.request.user, evento
        ):
            raise PermissionDenied(
                'Você não possui autorização para gerenciar '
                'lotes deste evento.'
            )

    @override
    def perform_create(self, serializer):
        categoria = serializer.validated_data['categoria_preco']
        self._validar_permissao_categoria(categoria)
        serializer.save()

    @override
    def perform_update(self, serializer):
        categoria = serializer.validated_data.get(
            'categoria_preco',
            serializer.instance.categoria_preco
        )
        self._validar_permissao_categoria(categoria)
        serializer.save()


class CobrancaViewSet(viewsets.ModelViewSet):
    """
    Gestão de Cobranças (UC12, UC8, UC4).
    Participantes visualizam suas cobranças e podem realizar o pagamento.
    Organizadores podem emitir cobranças e conceder isenções.
    """

    serializer_class = CobrancaSerializer
    permission_classes = [IsDonoDoObjetoOuOrganizador]

    @override
    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return Cobranca.objects.none()

        if user.is_staff or user.is_superuser:
            return Cobranca.objects.select_related('inscricao__evento', 'inscricao__usuario', 'lote', 'isencao').all()

        org_eventos_ids = get_eventos_organizados_ids(user)
        return Cobranca.objects.filter(Q(inscricao__usuario=user) | Q(inscricao__evento__usuario_representante=user) | Q(inscricao__evento_id__in=org_eventos_ids)).distinct().select_related('inscricao__evento', 'inscricao__usuario', 'lote', 'isencao')

    @override
    @transaction.atomic
    def create(self, request, *args, **kwargs):
        input_serializer = CriarCobrancaInputSerializer(
            data=request.data,
        )
        input_serializer.is_valid(raise_exception=True)

        dados = input_serializer.validated_data
        inscricao = dados['inscricao']
        lote = dados.get('lote')
        categoria = dados.get('categoria')
        dias_vencimento = dados['dias_vencimento']

        # Verifica se o usuário pode emitir cobrança para esta inscrição.
        if not (
            request.user.is_staff
            or request.user.is_superuser
            or request.user.id in {
                inscricao.usuario_id,
                inscricao.evento.usuario_representante_id,
            }
            or inscricao.evento_id in get_eventos_organizados_ids(request.user)
        ):
            raise PermissionDenied(
                'Você não tem permissão para emitir esta cobrança.'
            )

        try:
            cobranca = ServicoCobranca.gerar_cobranca(
                inscricao=inscricao,
                categoria=categoria,
                lote=lote,
                dias_vencimento=dias_vencimento,
            )
        except DjangoValidationError as exc:
            raise DRFValidationError({
                'cobranca': exc.messages,
            }) from exc

        output_serializer = CobrancaSerializer(cobranca)

        return Response(
            output_serializer.data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['post'], url_path='pagar')
    def pagar(self, request, pk=None):
        """
        Realiza o pagamento de uma cobrança gerando a transação no gateway (UC8, UC7).
        """
        cobranca = self.get_object()
        serializer = ProcessarPagamentoInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        metodo = serializer.validated_data['metodo']
        dados_cartao = serializer.validated_data.get('dados_cartao', {})
        retorno_url = serializer.validated_data.get('retorno_url', '')

        servico = ServicoPagamento()
        try:
            pagamento = servico.processar_pagamento(
                cobranca=cobranca,
                metodo_pagamento=metodo,
                dados_cartao=dados_cartao,
                retorno_url=retorno_url,
            )
        except DjangoValidationError as e:
            raise ValidationError(e.message if hasattr(e, 'message') else str(e))

        output_serializer = PagamentoSerializer(pagamento)
        return Response(output_serializer.data, status=status.HTTP_200_OK)

    @action(
        detail=True,
        methods=['post'],
        url_path='conceder-isencao',
        permission_classes=[permissions.IsAuthenticated],
    )
    def conceder_isencao(self, request, pk=None):
        """
        Concede isenção total ou abatimento parcial em uma cobrança pendente (UC4).
        Exclusivo para organizadores do evento ou administradores.
        """
        cobranca = self.get_object()
        if not usuario_e_organizador_ou_admin(request.user, cobranca.inscricao.evento):
            raise PermissionDenied('Apenas o organizador do evento pode conceder isenções.')

        serializer = ConcederIsencaoInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        tipo = serializer.validated_data['tipo']
        motivo = serializer.validated_data['motivo']
        desconto_percentual = serializer.validated_data.get('desconto_percentual')
        desconto_valor = serializer.validated_data.get('desconto_valor')

        try:
            ServicoCobranca.conceder_isencao(
                cobranca=cobranca,
                tipo=tipo,
                motivo=motivo,
                aprovado_por=request.user,
                desconto_percentual=desconto_percentual,
                desconto_valor=desconto_valor,
            )
        except DjangoValidationError as e:
            raise ValidationError(e.message if hasattr(e, 'message') else str(e))

        cobranca.refresh_from_db()
        return Response(CobrancaSerializer(cobranca).data, status=status.HTTP_200_OK)


class PagamentoViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Consulta de transações de pagamento e solicitação de reembolso (UC9, UC10).
    """

    serializer_class = PagamentoSerializer
    permission_classes = [IsDonoDoObjetoOuOrganizador]

    @override
    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return Pagamento.objects.none()

        if user.is_staff or user.is_superuser:
            return Pagamento.objects.select_related('cobranca__inscricao').all()

        org_eventos_ids = get_eventos_organizados_ids(user)
        return Pagamento.objects.filter(Q(cobranca__inscricao__usuario=user) | Q(cobranca__inscricao__evento__usuario_representante=user) | Q(cobranca__inscricao__evento_id__in=org_eventos_ids)).distinct().select_related('cobranca__inscricao')

    @action(detail=True, methods=['post'], url_path='solicitar-reembolso')
    def solicitar_reembolso(self, request, pk=None):
        """
        Solicita e processa o reembolso de um pagamento aprovado (UC10, UC13).
        """
        pagamento = self.get_object()
        serializer = SolicitarReembolsoInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        motivo = serializer.validated_data['motivo']
        valor = serializer.validated_data.get('valor')

        servico = ServicoPagamento()
        try:
            reembolso = servico.solicitar_reembolso(
                pagamento=pagamento,
                motivo=motivo,
                solicitado_por=request.user,
                valor=valor,
            )
        except DjangoValidationError as e:
            raise ValidationError(e.message if hasattr(e, 'message') else str(e))

        output_serializer = ReembolsoSerializer(reembolso)
        return Response(output_serializer.data, status=status.HTTP_200_OK)


class ReembolsoViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Consulta de processos de reembolso (UC13).
    """

    serializer_class = ReembolsoSerializer
    permission_classes = [IsDonoDoObjetoOuOrganizador]

    @override
    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return Reembolso.objects.none()

        if user.is_staff or user.is_superuser:
            return Reembolso.objects.select_related('pagamento__cobranca__inscricao').all()

        org_eventos_ids = get_eventos_organizados_ids(user)
        return Reembolso.objects.filter(Q(solicitado_por=user) | Q(pagamento__cobranca__inscricao__evento__usuario_representante=user) | Q(pagamento__cobranca__inscricao__evento_id__in=org_eventos_ids)).distinct().select_related('pagamento__cobranca__inscricao')

    @staticmethod
    def _validar_permissao_analise(request, reembolso):
        """
        Somente administradores e organizadores do evento
        podem analisar solicitações de reembolso.
        """
        evento = reembolso.pagamento.cobranca.inscricao.evento

        if not usuario_e_organizador_ou_admin(request.user, evento):
            raise PermissionDenied(
                'Você não possui autorização para analisar '
                'reembolsos deste evento.'
            )

    @action(
        detail=True,
        methods=['post'],
        url_path='aprovar',
        permission_classes=[permissions.IsAuthenticated],
    )
    def aprovar(self, request, pk=None):
        """
        Aprova uma solicitação e executa o reembolso no gateway.
        """
        reembolso = self.get_object()

        self._validar_permissao_analise(request, reembolso)

        motivo_analise = request.data.get('motivo_analise', '')

        if not isinstance(motivo_analise, str):
            raise ValidationError({
                'motivo_analise': 'Informe um texto válido.'
            })

        servico = ServicoPagamento()

        try:
            reembolso = servico.aprovar_reembolso(
                reembolso=reembolso,
                analisado_por=request.user,
                motivo_analise=motivo_analise.strip(),
            )
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.messages
            ) from exc

        return Response(
            ReembolsoSerializer(reembolso).data,
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=['post'],
        url_path='recusar',
        permission_classes=[permissions.IsAuthenticated],
    )
    def recusar(self, request, pk=None):
        """
        Recusa uma solicitação pendente sem executar estorno.
        """
        reembolso = self.get_object()

        self._validar_permissao_analise(request, reembolso)

        motivo_analise = request.data.get('motivo_analise')

        if not isinstance(motivo_analise, str) or not motivo_analise.strip():
            raise ValidationError({
                'motivo_analise': 'Informe o motivo da recusa.'
            })

        servico = ServicoPagamento()

        try:
            reembolso = servico.recusar_reembolso(
                reembolso=reembolso,
                analisado_por=request.user,
                motivo_analise=motivo_analise.strip(),
            )
        except DjangoValidationError as exc:
            raise ValidationError(
                exc.messages
            ) from exc

        return Response(
            ReembolsoSerializer(reembolso).data,
            status=status.HTTP_200_OK,
        )


class CertificadoViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Consulta e validação de certificados (UC11, UC5).
    """

    serializer_class = CertificadoSerializer
    permission_classes = [IsDonoDoObjetoOuOrganizador]

    @override
    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return Certificado.objects.none()

        if user.is_staff or user.is_superuser:
            return Certificado.objects.select_related('inscricao__evento', 'inscricao__usuario').all()

        org_eventos_ids = get_eventos_organizados_ids(user)
        return Certificado.objects.filter((Q(inscricao__usuario=user) & Q(disponivel=True)) | Q(inscricao__evento__usuario_representante=user) | Q(inscricao__evento_id__in=org_eventos_ids)).distinct().select_related('inscricao__evento', 'inscricao__usuario')

    @action(
        detail=True,
        methods=['post'],
        url_path='gerar-pdf',
    )
    def gerar_pdf(self, request, pk=None):
        """
        Gera e armazena o PDF de um certificado disponível.
        Apenas organizadores do evento e administradores podem emitir.
        """
        certificado = self.get_object()

        evento = certificado.inscricao.evento

        if not usuario_e_organizador_ou_admin(request.user, evento):
            return Response(
                {'detail': 'Você não tem permissão para emitir este certificado.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not certificado.disponivel:
            return Response(
                {'detail': 'Este certificado ainda não está disponível para emissão.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        participante = certificado.inscricao.usuario
        data_emissao = timezone.localtime(certificado.emitido_em)

        # Evita que caracteres especiais sejam interpretados como marcação HTML.
        from reportlab.lib import colors  # noqa: PLC0415
        from reportlab.lib.enums import TA_CENTER  # noqa: PLC0415
        from reportlab.lib.pagesizes import A4  # noqa: PLC0415
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: PLC0415
        from reportlab.lib.units import mm  # noqa: PLC0415
        from reportlab.platypus import (  # noqa: PLC0415
            Paragraph,
            SimpleDocTemplate,
            Spacer,
        )

        buffer = BytesIO()

        documento = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=25 * mm,
            leftMargin=25 * mm,
            topMargin=25 * mm,
            bottomMargin=25 * mm,
        )

        estilos = getSampleStyleSheet()

        estilo_titulo = ParagraphStyle(
            'TituloCertificado',
            parent=estilos['Title'],
            alignment=TA_CENTER,
            fontSize=24,
            leading=30,
            textColor=colors.HexColor('#243B64'),
            spaceAfter=25,
        )

        estilo_texto = ParagraphStyle(
            'TextoCertificado',
            parent=estilos['BodyText'],
            alignment=TA_CENTER,
            fontSize=13,
            leading=22,
        )

        estilo_detalhe = ParagraphStyle(
            'DetalheCertificado',
            parent=estilos['BodyText'],
            alignment=TA_CENTER,
            fontSize=10,
            leading=16,
        )

        nome_participante = escape(participante.nome_completo)
        nome_evento = escape(evento.nome)
        codigo = escape(str(certificado.codigo_autenticacao))

        elementos = [
            Spacer(1, 25 * mm),
            Paragraph('CERTIFICADO', estilo_titulo),
            Paragraph(
                'Certificamos que',
                estilo_texto,
            ),
            Spacer(1, 8 * mm),
            Paragraph(
                f'<b>{nome_participante}</b>',
                estilo_titulo,
            ),
            Paragraph(
                f'participou do evento <b>{nome_evento}</b>, '
                f'com carga horária de '
                f'<b>{certificado.carga_horaria} horas</b>.',
                estilo_texto,
            ),
            Spacer(1, 18 * mm),
            Paragraph(
                f'Emitido em {data_emissao.strftime("%d/%m/%Y")}',
                estilo_detalhe,
            ),
            Spacer(1, 12 * mm),
            Paragraph(
                f'Código de autenticação: {codigo}',
                estilo_detalhe,
            ),
            Spacer(1, 5 * mm),
            Paragraph(
                'A autenticidade deste documento pode ser '
                'confirmada pelo código de autenticação.',
                estilo_detalhe,
            ),
        ]

        documento.build(elementos)

        buffer.seek(0)

        nome_arquivo = (
            f'certificado_{certificado.codigo_autenticacao}.pdf'
        )

        certificado.arquivo.save(
            nome_arquivo,
            ContentFile(buffer.getvalue()),
            save=True,
        )

        return Response(
            CertificadoSerializer(
                certificado,
                context={'request': request},
            ).data,
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=['get'],
        url_path='download',
    )
    def download(self, request, pk=None):
        """
        Disponibiliza o PDF do certificado ao participante,
        organizador do evento ou administrador autorizado.
        """
        certificado = self.get_object()

        if not certificado.disponivel:
            return Response(
                {'detail': 'Este certificado não está disponível.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not certificado.arquivo:
            return Response(
                {'detail': 'O PDF deste certificado ainda não foi gerado.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            arquivo = certificado.arquivo.open('rb')
        except (FileNotFoundError, OSError):
            return Response(
                {'detail': 'O arquivo do certificado não foi encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        nome_arquivo = (
            f'certificado_{certificado.codigo_autenticacao}.pdf'
        )

        response = FileResponse(
            arquivo,
            as_attachment=True,
            filename=nome_arquivo,
            content_type='application/pdf',
        )

        return response

    @action(
        detail=False,
        methods=['get'],
        url_path=r'validar/(?P<codigo>[^/.]+)',
        permission_classes=[AllowAny],
    )
    def validar(self, request, codigo=None):
        """
        Validação pública de autenticidade de um certificado via código hash.
        """
        _ = self.request
        certificado = get_object_or_404(
            Certificado.objects.select_related('inscricao__evento', 'inscricao__usuario'),
            codigo_autenticacao=codigo,
            disponivel=True,
        )
        return Response({
            'autentico': True,
            'codigo': certificado.codigo_autenticacao,
            'evento': certificado.inscricao.evento.nome,
            'participante': certificado.inscricao.usuario.nome_completo,
            'carga_horaria': certificado.carga_horaria,
            'emitido_em': certificado.emitido_em,
        })


class WebhookPagamentoView(APIView):
    """
    Endpoint para recepção de webhooks do Gateway/PSP.
    A autenticação é feita por segredo compartilhado.
    """

    permission_classes = [permissions.AllowAny]

    @override
    def post(self, request, *args, **kwargs):
        segredo_configurado = getattr(settings, 'WEBHOOK_SECRET', '')

        # Impede o processamento caso o segredo não esteja configurado.
        if not segredo_configurado:
            logger.error(
                'Webhook de pagamento recusado: segredo não configurado.'
            )
            return Response(
                {'erro': 'Webhook não está configurado no servidor.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        segredo_recebido = request.headers.get('X-Webhook-Secret', '')

        # Compara os segredos sem comparação simples de strings.
        if not hmac.compare_digest(
            segredo_recebido,
            segredo_configurado,
        ):
            logger.warning(
                'Webhook de pagamento recusado: autenticação inválida.'
            )
            return Response(
                {'erro': 'Autenticação do webhook inválida.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = WebhookPagamentoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        transacao_id = serializer.validated_data['transacao_id']
        status_pagamento = serializer.validated_data['status']
        detalhes = serializer.validated_data.get('detalhes', {})

        try:
            pagamento = ServicoPagamento.processar_notificacao_webhook(
                transacao_id=transacao_id,
                novo_status=status_pagamento,
                detalhes=detalhes,
            )
        except DjangoValidationError as e:
            return Response(
                {'erro': str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                'status': 'processado',
                'transacao_id': pagamento.transacao_id,
                'pagamento_status': pagamento.status,
            },
            status=status.HTTP_200_OK,
        )


class RelatorioFinanceiroEventoView(APIView):
    """
    Geração de relatório e métricas financeiras do evento (UC3).
    Exportação em JSON, CSV e XLSX.
    Apenas organizadores ou administradores.
    """

    permission_classes = [permissions.IsAuthenticated]

    @override
    def get(self, request, evento_id: int):
        evento = get_object_or_404(Evento, pk=evento_id)

        if not usuario_e_organizador_ou_admin(request.user, evento):
            raise PermissionDenied(
                'Apenas o organizador do evento pode acessar relatórios financeiros.'
            )

        formato = request.query_params.get('formato', 'json').lower()

        if formato not in {'json', 'csv', 'xlsx'}:
            raise ValidationError({
                'formato': 'Formato inválido. Utilize json, csv ou xlsx.'
            })

        cobrancas = Cobranca.objects.filter(
            inscricao__evento=evento
        ).select_related(
            'inscricao__usuario',
            'inscricao__evento',
            'lote',
        )

        pagamentos = Pagamento.objects.filter(
            cobranca__inscricao__evento=evento
        ).select_related(
            'cobranca__inscricao__usuario',
            'cobranca__inscricao__evento',
            'cobranca__lote',
        ).prefetch_related('reembolso')

        reembolsos = Reembolso.objects.filter(
            pagamento__cobranca__inscricao__evento=evento
        )

        dados_relatorio, pagamentos_confirmados = (
            self._montar_dados_relatorio(
                evento,
                cobrancas,
                pagamentos,
                reembolsos,
            )
        )

        if formato == 'json':
            return Response(dados_relatorio)

        linhas = self._montar_linhas_relatorio(
            evento,
            pagamentos_confirmados,
        )

        cabecalhos = [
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
        ]

        campos = [
            'id_pagamento',
            'id_cobranca',
            'participante',
            'evento',
            'lote',
            'valor_pago',
            'metodo',
            'status',
            'data_pagamento',
            'valor_reembolsado',
            'valor_liquido',
        ]

        if formato == 'csv':
            return self._exportar_csv(
                evento,
                linhas,
                cabecalhos,
                campos,
            )

        return self._exportar_xlsx(
            evento,
            linhas,
            cabecalhos,
            campos,
        )

    @staticmethod
    def _montar_dados_relatorio(evento, cobrancas, pagamentos, reembolsos):
        pagamentos_confirmados = pagamentos.filter(
            status__in=[
                StatusPagamento.APROVADO,
                StatusPagamento.PARCIALMENTE_REEMBOLSADO,
                StatusPagamento.REEMBOLSADO,
            ]
        )

        total_arrecadado = (
            pagamentos_confirmados.aggregate(total=Sum('valor'))['total']
            or Decimal('0.00')
        )

        total_pendente = (
            cobrancas.filter(
                status=StatusCobranca.PENDENTE
            ).aggregate(total=Sum('valor_final'))['total']
            or Decimal('0.00')
        )

        total_reembolsado = (
            reembolsos.filter(
                status=StatusReembolso.CONCLUIDO
            ).aggregate(total=Sum('valor'))['total']
            or Decimal('0.00')
        )

        distribuicao_metodos = list(
            pagamentos_confirmados.values('metodo').annotate(
                quantidade=Count('id'),
                total=Sum('valor'),
            )
        )

        vendas_por_lote = list(
            cobrancas.filter(
                status=StatusCobranca.PAGA,
                lote__isnull=False,
            ).values(
                'lote__nome',
                'lote__numero',
            ).annotate(
                quantidade=Count('id'),
                total=Sum('valor_final'),
            )
        )

        dados_relatorio = {
            'evento_id': evento.id,
            'evento_nome': evento.nome,
            'total_arrecadado_bruto': total_arrecadado,
            'total_reembolsado': total_reembolsado,
            'total_liquido': total_arrecadado - total_reembolsado,
            'total_pendente': total_pendente,
            'total_cobrancas': cobrancas.count(),
            'distribuicao_metodos': distribuicao_metodos,
            'vendas_por_lote': vendas_por_lote,
        }

        return dados_relatorio, pagamentos_confirmados

    @staticmethod
    def _montar_linhas_relatorio(evento, pagamentos_confirmados):
        linhas = []

        for pagamento in pagamentos_confirmados.order_by('data_criacao'):
            reembolso = getattr(pagamento, 'reembolso', None)

            valor_reembolsado = (
                reembolso.valor
                if reembolso and reembolso.status == StatusReembolso.CONCLUIDO
                else Decimal('0.00')
            )

            cobranca = pagamento.cobranca
            inscricao = cobranca.inscricao

            linhas.append({
                'id_pagamento': str(pagamento.id),
                'id_cobranca': str(cobranca.id),
                'participante': inscricao.usuario.nome_completo,
                'evento': evento.nome,
                'lote': cobranca.lote.nome if cobranca.lote else '',
                'valor_pago': pagamento.valor,
                'metodo': pagamento.metodo,
                'status': pagamento.status,
                'data_pagamento': pagamento.data_pagamento,
                'valor_reembolsado': valor_reembolsado,
                'valor_liquido': pagamento.valor - valor_reembolsado,
            })

        return linhas

    @staticmethod
    def _exportar_csv(evento, linhas, cabecalhos, campos):
        response = HttpResponse(
            content_type='text/csv; charset=utf-8-sig'
        )
        response['Content-Disposition'] = (
            f'attachment; filename="relatorio_financeiro_evento_{evento.id}.csv"'
        )

        writer = csv.writer(response, delimiter=';')
        writer.writerow(cabecalhos)

        for linha in linhas:
            writer.writerow([
                linha[campo] if linha[campo] is not None else ''
                for campo in campos
            ])

        return response

    @staticmethod
    def _exportar_xlsx(evento, linhas, cabecalhos, campos):
        from openpyxl import Workbook  # noqa: PLC0415

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = 'Relatório financeiro'

        worksheet.append(cabecalhos)

        for linha in linhas:
            valores = []

            for campo in campos:
                valor = linha[campo]

                if campo == 'data_pagamento' and valor is not None:
                    if timezone.is_aware(valor):
                        valor = timezone.localtime(valor).replace(tzinfo=None)

                valores.append(valor)

            worksheet.append(valores)

        worksheet.freeze_panes = 'A2'
        worksheet.auto_filter.ref = worksheet.dimensions

        for coluna in worksheet.columns:
            largura = max(
                len(str(celula.value or ''))
                for celula in coluna
            )
            worksheet.column_dimensions[
                coluna[0].column_letter
            ].width = min(largura + 2, 45)

        arquivo = BytesIO()
        workbook.save(arquivo)
        arquivo.seek(0)

        response = HttpResponse(
            arquivo.getvalue(),
            content_type=(
                'application/vnd.openxmlformats-officedocument.'
                'spreadsheetml.sheet'
            ),
        )
        response['Content-Disposition'] = (
            f'attachment; filename="relatorio_financeiro_evento_{evento.id}.xlsx"'
        )

        return response
