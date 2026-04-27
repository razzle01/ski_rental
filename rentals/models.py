from django.db import models

from customers.models import Customer
from inventory.models import InventoryItem


class Rental(models.Model):
    DEPOSIT_TYPE_CHOICES = [
        ('passport', 'Паспорт'),
        ('driver_license', 'Водительские права'),
        ('other', 'Другое'),
    ]

    STATUS_CHOICES = [
        ('open', 'Open'),
        ('closed', 'Closed'),
        ('cancelled', 'Cancelled'),
    ]

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    deposit_type = models.CharField(max_length=20, choices=DEPOSIT_TYPE_CHOICES)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='open')
    total_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    adjusted_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    adjusted_price_comment = models.TextField(blank=True, default='')
    breakdown = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def final_price(self):
        if self.adjusted_price is not None:
            return self.adjusted_price
        return self.total_price

    def __str__(self):
        return f"Rental #{self.id}"


class RentalItem(models.Model):
    RETURN_STATE_CHOICES = [
        ('ok', 'OK'),
        ('service', 'SERVICE'),
    ]

    rental = models.ForeignKey(Rental, on_delete=models.CASCADE)
    item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE)
    return_state = models.CharField(max_length=20, choices=RETURN_STATE_CHOICES, default='ok')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['rental', 'item'], name='unique_rental_item_pair'),
        ]
