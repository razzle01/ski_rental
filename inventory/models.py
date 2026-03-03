from django.db import models


class InventoryItem(models.Model):

    STATUS_CHOICES = [
        ('available', 'Available'),
        ('rented', 'Rented'),
        ('service', 'Service'),
    ]

    kind = models.CharField(max_length=100)  # skis, boots, helmet
    brand = models.CharField(max_length=100, blank=True)
    size = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available')
    price_day = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    price_evening = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.kind} ({self.size})"
