from django.db import transaction

from .models import Inscricao
from .validators import validar_inscricao_duplicada, validar_periodo_inscricao


@transaction.atomic
def criar_inscricao_servico(usuario, evento, comprovante=None, dados_adicionais=None):
    validar_periodo_inscricao(evento)
    validar_inscricao_duplicada(usuario, evento, Inscricao)

    inscricoes_ocupadas = Inscricao.objects.filter(evento=evento, status__in=['confirmada', 'pendente_pagamento']).count()

    status_inscricao = 'confirmada'

    if inscricoes_ocupadas >= evento.capacidade:
        status_inscricao = 'lista_espera'
    elif not getattr(evento, 'e_gratuito'):
        status_inscricao = 'pendente_pagamento'

    inscricao = Inscricao(usuario=usuario, evento=evento, status=status_inscricao, dados_adicionais=dados_adicionais or {})

    if comprovante:
        inscricao.comprovante = comprovante

    inscricao.save()
    return inscricao


@transaction.atomic
def processar_fila_espera(evento):
    # Re-read capacity so callers that changed the event first cannot pass a stale instance.
    evento.refresh_from_db(fields=['capacidade', 'e_gratuito'])
    vagas_ocupadas = Inscricao.objects.filter(evento=evento, status__in=['confirmada', 'pendente_pagamento']).count()

    vagas_livres = evento.capacidade - vagas_ocupadas

    if vagas_livres > 0:
        proximos = list(
            Inscricao.objects.select_for_update()
            .filter(evento=evento, status='lista_espera')
            .order_by('data_inscricao')[:vagas_livres]
        )

        for inscricao in proximos:
            inscricao.status = 'confirmada' if getattr(evento, 'e_gratuito') else 'pendente_pagamento'
            inscricao.save()
            if not evento.e_gratuito:
                # Import lazily: pagamentos.services imports this module to refill the queue.
                from pagamentos.services import ServicoCobranca

                ServicoCobranca.gerar_cobranca(inscricao=inscricao)
