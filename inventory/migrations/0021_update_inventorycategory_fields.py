from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0020_inventorycategory'),
    ]

    operations = [
        migrations.RemoveField(model_name='inventorycategory', name='brand'),
        migrations.RemoveField(model_name='inventorycategory', name='model'),
        migrations.RemoveField(model_name='inventorycategory', name='size'),
        migrations.RemoveField(model_name='inventorycategory', name='price_day'),
        migrations.AddField(
            model_name='inventorycategory',
            name='field_brand',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='inventorycategory',
            name='field_model',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='inventorycategory',
            name='field_size',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='inventorycategory',
            name='field_width',
            field=models.BooleanField(default=False),
        ),
    ]
