from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('customers', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='customer',
            name='additional_info',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='customer',
            name='country',
            field=models.CharField(
                choices=[
                    ('ru', 'Россия'),
                    ('de', 'Германия'),
                    ('by', 'Беларусь'),
                    ('kz', 'Казахстан'),
                ],
                default='ru',
                max_length=10,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='customer',
            name='phone_code',
            field=models.CharField(default='+7', max_length=5),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name='customer',
            name='phone',
            field=models.CharField(max_length=20),
        ),
    ]
