from django.db import migrations, models


def normalize_kind_values(apps, schema_editor):
    InventoryItem = apps.get_model('inventory', 'InventoryItem')

    mapping = {
        'ski': 'ski',
        'skis': 'ski',
        'лыжи': 'ski',
        'boot': 'boots',
        'boots': 'boots',
        'ботинки': 'boots',
        'pole': 'poles',
        'poles': 'poles',
        'палки': 'poles',
        'helmet': 'helmet',
        'шлем': 'helmet',
        'goggles': 'goggles',
        'маска': 'goggles',
        'snowboard': 'snowboard',
        'сноуборд': 'snowboard',
        'snowboard_boots': 'snowboard_boots',
        'ботинки сноубордические': 'snowboard_boots',
    }

    for item in InventoryItem.objects.all():
        raw = (item.kind or '').strip().lower()
        normalized = mapping.get(raw)
        if normalized is None:
            normalized = 'ski'
        item.kind = normalized
        item.save(update_fields=['kind'])


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0002_inventoryitem_price_day_inventoryitem_price_evening'),
    ]

    operations = [
        migrations.AddField(
            model_name='inventoryitem',
            name='model',
            field=models.CharField(default='Без модели', max_length=100),
            preserve_default=False,
        ),
        migrations.RunPython(normalize_kind_values, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='inventoryitem',
            name='kind',
            field=models.CharField(
                choices=[
                    ('ski', 'Лыжи'),
                    ('boots', 'Ботинки'),
                    ('poles', 'Палки'),
                    ('helmet', 'Шлем'),
                    ('goggles', 'Маска'),
                    ('snowboard', 'Сноуборд'),
                    ('snowboard_boots', 'Ботинки сноубордические'),
                ],
                max_length=30,
            ),
        ),
    ]
