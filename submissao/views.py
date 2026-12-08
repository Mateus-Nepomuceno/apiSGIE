from typing import override

from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import (
    NotFound,
    PermissionDenied as DRFPermissionDenied,
    ValidationError,
)
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from eventos.models import Evento
from usuarios.models import Papel
from django.core.exceptions import PermissionDenied, ValidationError as DjangoValidationError


from .models import (
    Apresentacao,
    Area,
    AtribuicaoAvaliacao,  # NOVO
    Avaliacao,
    Avaliador,  # já deve estar
    AvaliadorEvento,  # NOVO
    Local,
    Submissao,
    SubmissaoAutor,
    SubmissaoVersao,
    StatusAtribuicao,
)

from .permissions import (
    IsAvaliadorDonoOrReadOnly,
    IsAvaliadorOrReadOnly,
    IsOrganiadorEventoOrReadOnly,
    IsSubmissaoAutorOrReadOnly,
)

from .serializers import (
    ApresentacaoSerializer,
    AprovarSubmissaoSerializer,
    AreaSerializer,
    AtribuicaoAvaliacaoSerializer,  # NOVO
    AvaliacaoSerializer,
    AvaliadorEventoSerializer,  # NOVO
    AvaliadorSerializer,  # já deve estar
    LocalSerializer,
    RejeitarSubmissaoSerializer,
    SolicitarCorrecaoSerializer,
    SubmeterSubmissaoSerializer,
    SubmissaoAutorSerializer,
    SubmissaoCreateUpdateSerializer,
    SubmissaoDetailSerializer,
    SubmissaoListSerializer,
    SubmissaoVersaoSerializer,
)


from .services import SubmissaoService


def _pode_gerir_submissao(usuario, submissao):
    return bool(
        usuario.is_staff
        or usuario.is_superuser
        or submissao.autor_principal_id == usuario.id
        or submissao.evento.usuario_representante_id == usuario.id
        or usuario.has_role(submissao.evento_id, Papel.ORGANIZADOR)
    )


class AreaViewSet(viewsets.ModelViewSet):
    permission_classes = [IsOrganiadorEventoOrReadOnly]
    parser_classes = [JSONParser, FormParser]
    queryset = Area.objects.all()
    serializer_class = AreaSerializer

    @override
    def get_queryset(self):
        return Area.objects.all().order_by('nome')


class SubmissaoViewSet(viewsets.ModelViewSet):
    permission_classes = [IsSubmissaoAutorOrReadOnly]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    @override
    def get_serializer_class(self):
        serializers_map = {
            'list': SubmissaoListSerializer,
            'create': SubmissaoCreateUpdateSerializer,
            'update': SubmissaoCreateUpdateSerializer,
            'partial_update': SubmissaoCreateUpdateSerializer,
            'submeter': SubmeterSubmissaoSerializer,
            'aprovar': AprovarSubmissaoSerializer,
            'rejeitar': RejeitarSubmissaoSerializer,
            'solicitar_correcao': SolicitarCorrecaoSerializer,
        }
        return serializers_map.get(self.action, SubmissaoDetailSerializer)

    def get_queryset(self):
        user = self.request.user
        queryset = (
            Submissao.objects
            .all()
            .select_related(
                'evento',
                'area',
                'autor_principal',
            )
            .prefetch_related(
                'autores',
                'versoes',
                'avaliacoes',
                'apresentacoes',
            )
            .select_related('atribuicao_avaliacao__avaliador__usuario')
        )

        if not (user and user.is_authenticated):
            return queryset.none()

        if not (user.is_staff or user.is_superuser):
            eventos_organizados = user.papeis_contextuais.filter(
                papel=Papel.ORGANIZADOR,
                ativo=True,
            ).values_list('evento_id', flat=True)
            queryset = queryset.filter(
                Q(autor_principal=user)
                | Q(evento__usuario_representante=user)
                | Q(evento_id__in=eventos_organizados)
                | Q(atribuicao_avaliacao__avaliador__usuario=user)
            ).distinct()

        if self.request.query_params.get('minhas_submissoes') == 'true':
            queryset = queryset.filter(autor_principal=user)

        if self.request.query_params.get('minhas_atribuicoes') == 'true':
            queryset = queryset.filter(atribuicao_avaliacao__avaliador__usuario=user)

        evento = self.request.query_params.get('evento') or self.request.query_params.get('evento_id')
        if evento:
            try:
                evento_id = int(evento)
            except (TypeError, ValueError) as exc:
                raise ValidationError({'evento': 'Informe um identificador de evento válido.'}) from exc

            evento_obj = Evento.objects.filter(pk=evento_id).only(
                'id',
                'usuario_representante_id',
            ).first()
            if evento_obj is None:
                raise NotFound('Evento não encontrado.')

            eh_organizador = (
                user.is_staff
                or user.is_superuser
                or evento_obj.usuario_representante_id == user.id
                or user.has_role(evento_obj.id, Papel.ORGANIZADOR)
            )
            if not eh_organizador:
                raise DRFPermissionDenied('Apenas organizadores do evento podem consultar suas submissões.')

            queryset = queryset.filter(evento_id=evento_obj.id)

        return queryset

    def perform_create(self, serializer):
        try:
            submissao = SubmissaoService.criar_submissao(
                usuario=self.request.user,
                evento_id=serializer.validated_data['evento'].id,
                area_id=serializer.validated_data['area'].id,
                dados_submissao=serializer.validated_data,
            )
            serializer.instance = submissao
        except Exception as exc:
            raise ValidationError(str(exc))

    def perform_update(self, serializer):
        try:
            submissao = SubmissaoService.atualizar_submissao(
                submissao=self.get_object(),
                dados_submissao=serializer.validated_data,
                usuario=self.request.user,
            )
            serializer.instance = submissao
        except Exception as exc:
            raise ValidationError(str(exc))

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def submeter(self, request, pk=None):
        """Submeter trabalho com arquivo anexado."""
        submissao = self.get_object()
        serializer = SubmeterSubmissaoSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            versao = SubmissaoService.submeter_trabalho(
                submissao=submissao,
                arquivo=request.FILES['arquivo'],
                usuario=request.user,
            )
            return Response(
                SubmissaoVersaoSerializer(versao).data,
                status=status.HTTP_201_CREATED,
            )
        except Exception as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def aprovar(self, request, pk=None):
        """Aprovar submissão."""
        submissao = self.get_object()
        serializer = AprovarSubmissaoSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            submissao_atualizada = SubmissaoService.aprovar_submissao(
                submissao=submissao,
                usuario=request.user,
                observacoes=serializer.validated_data.get('observacoes', ''),
            )
            return Response(
                SubmissaoDetailSerializer(submissao_atualizada).data,
                status=status.HTTP_200_OK,
            )
        except Exception as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def rejeitar(self, request, pk=None):
        """Rejeitar submissão."""
        submissao = self.get_object()
        serializer = RejeitarSubmissaoSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            submissao_atualizada = SubmissaoService.rejeitar_submissao(
                submissao=submissao,
                usuario=request.user,
                motivo=serializer.validated_data['observacoes'],
            )
            return Response(
                SubmissaoDetailSerializer(submissao_atualizada).data,
                status=status.HTTP_200_OK,
            )
        except Exception as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def solicitar_correcao(self, request, pk=None):
        """Solicitar correção na submissão."""
        submissao = self.get_object()
        serializer = SolicitarCorrecaoSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            submissao_atualizada = SubmissaoService.solicitar_correcao(
                submissao=submissao,
                usuario=request.user,
                observacoes=serializer.validated_data['observacoes'],
            )
            return Response(
                SubmissaoDetailSerializer(submissao_atualizada).data,
                status=status.HTTP_200_OK,
            )
        except Exception as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def sortear_avaliador(self, request, pk=None):
        """Sorteia (ou refaz o sorteio de) um avaliador para esta submissão."""
        submissao = self.get_object()

        # Só organizador/staff pode forçar sorteio
        user = request.user
        if not (user.is_staff or user.is_superuser or submissao.evento.usuario_representante_id == user.id or user.has_role(submissao.evento_id, Papel.ORGANIZADOR)):
            return Response(
                {'detail': 'Apenas organizadores do evento podem sortear avaliadores.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            atribuicao = SubmissaoService.sortear_avaliador(submissao)
        except Exception as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if atribuicao is None:
            return Response(
                {'detail': 'Nenhum avaliador elegível disponível para esta submissão.'},
                status=status.HTTP_200_OK,
            )

        return Response(
            AtribuicaoAvaliacaoSerializer(atribuicao).data,
            status=status.HTTP_200_OK,
        )


class SubmissaoAutorViewSet(viewsets.ModelViewSet):
    permission_classes = [IsSubmissaoAutorOrReadOnly]
    parser_classes = [JSONParser, FormParser]
    serializer_class = SubmissaoAutorSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = SubmissaoAutor.objects.all().select_related('submissao', 'usuario')

        if not (user and user.is_authenticated):
            return queryset.none()

        if user.is_staff or user.is_superuser:
            return queryset

        eventos_organizados = user.papeis_contextuais.filter(
            papel=Papel.ORGANIZADOR,
            ativo=True,
        ).values_list('evento_id', flat=True)
        return queryset.filter(
            Q(submissao__autor_principal=user)
            | Q(submissao__evento__usuario_representante=user)
            | Q(submissao__evento_id__in=eventos_organizados)
        ).distinct()

    def perform_create(self, serializer):
        submissao = serializer.validated_data.get('submissao')
        if submissao is None or not _pode_gerir_submissao(self.request.user, submissao):
            raise DRFPermissionDenied('Apenas o autor principal ou a organização do evento pode gerenciar os autores.')
        serializer.save()

    def perform_update(self, serializer):
        submissao_atual = serializer.instance.submissao
        submissao_final = serializer.validated_data.get('submissao', submissao_atual)
        if not _pode_gerir_submissao(self.request.user, submissao_final):
            raise DRFPermissionDenied('Apenas o autor principal ou a organização do evento pode gerenciar os autores.')
        serializer.save()


class SubmissaoVersaoViewSet(viewsets.ReadOnlyModelViewSet):
    parser_classes = [JSONParser, FormParser]
    serializer_class = SubmissaoVersaoSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = SubmissaoVersao.objects.all().select_related('submissao')

        if not (user and user.is_authenticated):
            return queryset.none()

        if user.is_staff or user.is_superuser:
            return queryset

        return queryset.filter(Q(submissao__autor_principal=user) | Q(submissao__evento__usuario_representante=user)).distinct()


class AvaliacaoViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAvaliadorOrReadOnly]
    parser_classes = [JSONParser, FormParser]
    serializer_class = AvaliacaoSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = Avaliacao.objects.all().select_related('submissao', 'avaliador')

        if not (user and user.is_authenticated):
            return queryset.none()

        if user.is_staff or user.is_superuser:
            return queryset

        return queryset.filter(Q(submissao__evento__usuario_representante=user) | Q(avaliador=user)).distinct()

    def perform_create(self, serializer):
        submissao = serializer.validated_data['submissao']
        atribuicao = getattr(submissao, 'atribuicao_avaliacao', None)
        if not atribuicao or atribuicao.avaliador.usuario_id != self.request.user.id:
            raise DRFPermissionDenied('Somente o avaliador atribuído pode avaliar esta submissão.')
        if atribuicao.status != StatusAtribuicao.PENDENTE:
            raise ValidationError({'detail': 'Esta atribuição já foi concluída ou cancelada.'})
        if Avaliacao.objects.filter(submissao=submissao, avaliador=self.request.user).exists():
            raise ValidationError({'detail': 'Você já enviou um parecer para esta submissão.'})

        try:
            serializer.instance = SubmissaoService.criar_avaliacao(
                submissao=submissao,
                avaliador=self.request.user,
                status_parecer=serializer.validated_data['status_parecer'],
                observacoes=serializer.validated_data['observacoes'],
                pontuacao=serializer.validated_data.get('pontuacao'),
            )
        except PermissionDenied as exc:
            raise DRFPermissionDenied(str(exc)) from exc
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, 'message_dict') else exc.messages
            raise ValidationError(detail) from exc


class LocalViewSet(viewsets.ModelViewSet):
    permission_classes = [IsOrganiadorEventoOrReadOnly]
    parser_classes = [JSONParser, FormParser]
    serializer_class = LocalSerializer

    @override
    def get_queryset(self):
        return Local.objects.all().select_related('evento')


class ApresentacaoViewSet(viewsets.ModelViewSet):
    permission_classes = [IsOrganiadorEventoOrReadOnly]
    parser_classes = [JSONParser, FormParser]
    serializer_class = ApresentacaoSerializer

    def get_queryset(self):
        user = self.request.user
        queryset = Apresentacao.objects.all().select_related('submissao', 'local')

        if not (user and user.is_authenticated):
            return queryset.none()

        if user.is_staff or user.is_superuser:
            return queryset

        return queryset.filter(Q(submissao__autor_principal=user) | Q(submissao__evento__usuario_representante=user)).distinct()


class AvaliadorViewSet(viewsets.ModelViewSet):
    serializer_class = AvaliadorSerializer
    parser_classes = [JSONParser, FormParser]
    permission_classes = [IsAvaliadorDonoOrReadOnly]

    def get_queryset(self):
        user = self.request.user
        queryset = Avaliador.objects.all().select_related('usuario').prefetch_related('areas')

        if not (user and user.is_authenticated):
            return queryset.none()

        if user.is_staff or user.is_superuser:
            return queryset

        # Qualquer autenticado pode ver a lista (organizador precisa listar candidatos),
        # mas só vê o próprio perfil + os ativos.
        return queryset.filter(Q(ativo=True) | Q(usuario=user)).distinct()

    def perform_create(self, serializer):
        serializer.save(usuario=self.request.user)


class AvaliadorEventoViewSet(viewsets.ModelViewSet):
    serializer_class = AvaliadorEventoSerializer
    parser_classes = [JSONParser, FormParser]
    permission_classes = [IsOrganiadorEventoOrReadOnly]

    def get_queryset(self):
        user = self.request.user
        queryset = AvaliadorEvento.objects.all().select_related('evento', 'avaliador__usuario').prefetch_related('avaliador__areas')

        if not (user and user.is_authenticated):
            return queryset.none()

        if not (user.is_staff or user.is_superuser):
            queryset = queryset.filter(Q(evento__usuario_representante=user) | Q(evento__submissoes__autor_principal=user)).distinct()

        evento = self.request.query_params.get('evento') or self.request.query_params.get('evento_id')
        if evento:
            queryset = queryset.filter(evento_id=evento)

        return queryset

    def perform_create(self, serializer):
        evento = serializer.validated_data.get('evento')
        avaliador = serializer.validated_data.get('avaliador')

        if not evento:
            raise ValidationError({'evento': 'Informe o evento.'})
        if not avaliador:
            raise ValidationError({'avaliador': 'Informe o avaliador.'})

        # Só o organizador do evento (ou staff) pode vincular
        user = self.request.user
        if not (user.is_staff or user.is_superuser or evento.usuario_representante_id == user.id or user.has_role(evento.id, Papel.ORGANIZADOR)):
            raise PermissionDenied('Apenas organizadores do evento podem vincular avaliadores.')

        serializer.save()
