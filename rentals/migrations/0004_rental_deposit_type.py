from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rentals', '0003_rentalitem_return_state'),
    ]

    operations = [
        migrations.AddField(
            model_name='rental',
            name='deposit_type',
            field=models.CharField(
                choices=[
                    ('passport', 'Паспорт'),
                    ('driver_license', 'Водительские права'),
                    ('other', 'Другое'),
                ],
                default='other',
                max_length=20,
            ),
            preserve_default=False,
        ),
    ]
