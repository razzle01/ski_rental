from django.db import migrations


BUILTIN_CONFIGS = [
    {'code': 'ski',             'label': 'Лыжи',                      'field_brand': True, 'field_model': True, 'field_size': False, 'field_length': True,  'field_width': True},
    {'code': 'boots',           'label': 'Ботинки',                   'field_brand': True, 'field_model': True, 'field_size': True,  'field_length': False, 'field_width': False},
    {'code': 'poles',           'label': 'Палки',                     'field_brand': True, 'field_model': True, 'field_size': True,  'field_length': False, 'field_width': False},
    {'code': 'helmet',          'label': 'Шлем',                      'field_brand': True, 'field_model': True, 'field_size': True,  'field_length': False, 'field_width': False},
    {'code': 'goggles',         'label': 'Маска',                     'field_brand': True, 'field_model': True, 'field_size': True,  'field_length': False, 'field_width': False},
    {'code': 'snowboard',       'label': 'Сноуборд',                  'field_brand': True, 'field_model': True, 'field_size': False, 'field_length': True,  'field_width': True},
    {'code': 'snowboard_boots', 'label': 'Ботинки сноубордические',   'field_brand': True, 'field_model': True, 'field_size': True,  'field_length': False, 'field_width': False},
]


def migrate_builtin_to_db(apps, schema_editor):
    InventoryCategory = apps.get_model('inventory', 'InventoryCategory')
    CategoryCover = apps.get_model('inventory', 'CategoryCover')
    InventoryItem = apps.get_model('inventory', 'InventoryItem')

    covers = {c.kind: c.image for c in CategoryCover.objects.all()}

    for cfg in BUILTIN_CONFIGS:
        cat = InventoryCategory(
            code=cfg['code'],
            label=cfg['label'],
            field_brand=cfg['field_brand'],
            field_model=cfg['field_model'],
            field_size=cfg['field_size'],
            field_length=cfg['field_length'],
            field_width=cfg['field_width'],
        )
        cat.save()
        # Копируем обложку если есть
        image_name = covers.get(cfg['code'])
        if image_name:
            InventoryCategory.objects.filter(pk=cat.pk).update(image=image_name)

    # Лыжи и сноуборд: size → length, очищаем size
    for item in InventoryItem.objects.filter(kind__in=['ski', 'snowboard']):
        if item.size:
            try:
                item.length = int(float(item.size))
            except (ValueError, TypeError):
                item.length = 0
            item.size = ''
            item.save(update_fields=['length', 'size'])


def reverse_migrate(apps, schema_editor):
    InventoryCategory = apps.get_model('inventory', 'InventoryCategory')
    InventoryItem = apps.get_model('inventory', 'InventoryItem')

    builtin_codes = [cfg['code'] for cfg in BUILTIN_CONFIGS]

    # Возвращаем length → size для лыж/сноубордов
    for item in InventoryItem.objects.filter(kind__in=['ski', 'snowboard']):
        if item.length:
            item.size = str(item.length)
            item.length = None
            item.save(update_fields=['size', 'length'])

    InventoryCategory.objects.filter(code__in=builtin_codes).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0024_categorycover_label'),
    ]

    operations = [
        migrations.RunPython(migrate_builtin_to_db, reverse_migrate),
    ]
