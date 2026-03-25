from django.core.validators import RegexValidator
from django.db import migrations, models


def populate_inventory_codes(apps, schema_editor):
    InventoryItem = apps.get_model('inventory', 'InventoryItem')
    for item in InventoryItem.objects.filter(inventory_code__isnull=True).order_by('pk').iterator():
        if item.pk > 999999:
            raise ValueError('Inventory code space exhausted for 6-digit format.')
        item.inventory_code = f'{item.pk:06d}'
        item.save(update_fields=['inventory_code'])


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0006_inventoryitem_qr_token'),
    ]

    operations = [
        migrations.AddField(
            model_name='inventoryitem',
            name='inventory_code',
            field=models.CharField(
                blank=True,
                editable=False,
                max_length=6,
                null=True,
                unique=True,
                validators=[
                    RegexValidator(
                        message='Inventory code must contain exactly 6 digits.',
                        regex='^\\d{6}$',
                    )
                ],
            ),
        ),
        migrations.RunPython(populate_inventory_codes, migrations.RunPython.noop),
    ]
