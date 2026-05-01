from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('customers', '0005_shoe_size'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='customer',
            name='weight_kg',
        ),
        migrations.RemoveField(
            model_name='customer',
            name='rider_level',
        ),
    ]
