from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0022_inventoryitem_length_inventorycategory_field_length'),
    ]

    operations = [
        migrations.AlterField(
            model_name='inventoryitem',
            name='kind',
            field=models.CharField(max_length=30),
        ),
    ]
