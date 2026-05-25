from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0021_update_inventorycategory_fields'),
    ]

    operations = [
        migrations.AddField(
            model_name='inventoryitem',
            name='length',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='inventorycategory',
            name='field_length',
            field=models.BooleanField(default=False),
        ),
    ]
