import uuid

from django.db import models


class InventoryItem(models.Model):

    STATUS_CHOICES = [
        ('available', 'Available'),
        ('rented', 'Rented'),
        ('service', 'Service'),
        ('written_off', 'Written off'),
    ]

    TYPE_CHOICES = [
        ('ski', 'Лыжи'),
        ('boots', 'Ботинки'),
        ('poles', 'Палки'),
        ('helmet', 'Шлем'),
        ('goggles', 'Маска'),
        ('snowboard', 'Сноуборд'),
        ('snowboard_boots', 'Ботинки сноубордические'),
    ]

    qr_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    kind = models.CharField(max_length=30, choices=TYPE_CHOICES)
    brand = models.CharField(max_length=100, blank=True)
    model = models.CharField(max_length=100)
    size = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available')
    price_day = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_kind_display()} {self.brand} {self.model} ({self.size})"
