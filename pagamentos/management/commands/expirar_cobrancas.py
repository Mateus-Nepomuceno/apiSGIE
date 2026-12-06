
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from inscricao.services import processar_fila_espera
from pagamentos.models import Cobranca, StatusCobranca


class Command(BaseCommand):
    help = 'Expira cobranças pendentes que ultrapassaram a data de vencimento.'

    @transaction.atomic
    def handle(self, *args, **options):
        agora = timezone.now()

        cobrancas_vencidas = (
            Cobranca.objects
            .select_for_update()
            .select_related('inscricao__evento')
            .filter(
                status=StatusCobranca.PENDENTE,
                data_vencimento__lte=agora,
            )
        )

        quantidade_expirada = 0
        eventos_afetados = {}

        for cobranca in cobrancas_vencidas:
            inscricao = cobranca.inscricao

            cobranca.status = StatusCobranca.EXPIRADA
            cobranca.save(update_fields=['status'])

            # A inscrição pendente deixa de ocupar uma vaga no evento.
            if inscricao.status == 'pendente_pagamento':
                inscricao.status = 'cancelada'
                inscricao.save(update_fields=['status'])

                eventos_afetados[inscricao.evento_id] = inscricao.evento

            quantidade_expirada += 1

        # Reprocessa a fila dos eventos que tiveram vagas liberadas.
        for evento in eventos_afetados.values():
            processar_fila_espera(evento)

        self.stdout.write(
            self.style.SUCCESS(
                f'{quantidade_expirada} cobrança(s) expirada(s).'
            )
        )
