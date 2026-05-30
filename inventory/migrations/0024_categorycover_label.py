from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0023_remove_kind_choices'),
    ]

    operations = [
        migrations.AddField(
            model_name='categorycover',
            name='label',
            field=models.CharField(blank=True, default='', max_length=100),
        ),
        migrations.AlterField(
            model_name='categorycover',
            name='image',
            field=models.ImageField(blank=True, upload_to='category_covers/'),
        ),
    ]
