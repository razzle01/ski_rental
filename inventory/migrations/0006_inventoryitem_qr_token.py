import uuid

from django.db import migrations, models


def populate_qr_tokens(apps, schema_editor):
    InventoryItem = apps.get_model('inventory', 'InventoryItem')
    for item in InventoryItem.objects.filter(qr_token__isnull=True).iterator():
        item.qr_token = uuid.uuid4()
        item.save(update_fields=['qr_token'])


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0005_remove_inventoryitem_price_evening'),
    ]

    operations = [
        migrations.AddField(
            model_name='inventoryitem',
            name='qr_token',
            field=models.UUIDField(editable=False, null=True),
        ),
        migrations.RunPython(populate_qr_tokens, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='inventoryitem',
            name='qr_token',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
    ]
