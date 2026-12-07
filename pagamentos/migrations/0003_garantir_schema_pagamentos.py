from django.db import migrations, models


def garantir_schema_pagamentos(apps, schema_editor):
    """
    Garante idempotentemente que o schema introduzido em pagamentos.0002 exista
    mesmo em bancos onde o nome histórico 0002_alter_isencaopagamento_options_and_more
    já havia sido registrado antes da recriação da migration.
    """
    connection = schema_editor.connection
    introspection = connection.introspection

    Cobranca = apps.get_model('pagamentos', 'Cobranca')
    Pagamento = apps.get_model('pagamentos', 'Pagamento')
    Reembolso = apps.get_model('pagamentos', 'Reembolso')

    with connection.cursor() as cursor:
        reembolso_cols = {
            col.name: col
            for col in introspection.get_table_description(cursor, Reembolso._meta.db_table)
        }
        cobranca_cols = {
            col.name: col
            for col in introspection.get_table_description(cursor, Cobranca._meta.db_table)
        }
        pagamento_cols = {
            col.name: col
            for col in introspection.get_table_description(cursor, Pagamento._meta.db_table)
        }
        cobranca_constraints = introspection.get_constraints(cursor, Cobranca._meta.db_table)

    # 1. Reembolso.motivo_analise
    if 'motivo_analise' not in reembolso_cols:
        field = Reembolso._meta.get_field('motivo_analise')
        schema_editor.add_field(Reembolso, field)

    # 2. Cobranca.status max_length=30
    cobranca_status_col = cobranca_cols.get('status')
    if cobranca_status_col and cobranca_status_col.internal_size is not None and cobranca_status_col.internal_size < 30:
        old_field = models.CharField(max_length=cobranca_status_col.internal_size, default='PENDENTE')
        old_field.set_attributes_from_name('status')
        new_field = Cobranca._meta.get_field('status')
        schema_editor.alter_field(Cobranca, old_field, new_field)

    # 3. Pagamento.status max_length=24
    pagamento_status_col = pagamento_cols.get('status')
    if pagamento_status_col and pagamento_status_col.internal_size is not None and pagamento_status_col.internal_size < 24:
        old_field = models.CharField(max_length=pagamento_status_col.internal_size, default='PENDENTE')
        old_field.set_attributes_from_name('status')
        new_field = Pagamento._meta.get_field('status')
        schema_editor.alter_field(Pagamento, old_field, new_field)

    # 4. Deduplicar cobranças pendentes e garantir constraint única parcial
    constraint_name = 'uniq_cobranca_pendente_por_inscricao'
    if constraint_name not in cobranca_constraints:
        inscricoes_vistas = set()
        ids_para_expirar = []
        pendentes = Cobranca.objects.filter(status='PENDENTE').order_by('inscricao_id', '-criado_em', '-id')
        for cobranca in pendentes.only('id', 'inscricao_id'):
            if cobranca.inscricao_id in inscricoes_vistas:
                ids_para_expirar.append(cobranca.id)
            else:
                inscricoes_vistas.add(cobranca.inscricao_id)
        if ids_para_expirar:
            Cobranca.objects.filter(id__in=ids_para_expirar).update(status='EXPIRADA')

        constraint = models.UniqueConstraint(
            condition=models.Q(('status', 'PENDENTE')),
            fields=('inscricao',),
            name=constraint_name,
        )
        schema_editor.add_constraint(Cobranca, constraint)


class Migration(migrations.Migration):

    dependencies = [
        ('pagamentos', '0002_alter_isencaopagamento_options_and_more'),
    ]

    operations = [
        migrations.RunPython(garantir_schema_pagamentos, migrations.RunPython.noop),
    ]
