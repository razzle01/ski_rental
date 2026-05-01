from django.db import models

from .constants import COUNTRY_CHOICES, COUNTRY_PHONE_RULES


class Customer(models.Model):
    name = models.CharField(max_length=255)
    country = models.CharField(max_length=10, choices=COUNTRY_CHOICES)
    phone_code = models.CharField(max_length=5)
    phone = models.CharField(max_length=20)
    additional_info = models.TextField(blank=True)
    height_cm = models.PositiveSmallIntegerField(null=True, blank=True)
    shoe_size = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['phone_code', 'phone'], name='unique_customer_phone_identity'),
        ]

    def __str__(self):
        return self.name

    @property
    def full_phone(self):
        code = self.phone_code
        if not code and self.country in COUNTRY_PHONE_RULES:
            code = COUNTRY_PHONE_RULES[self.country]['code']
        if code:
            return f'{code} {self.phone}'
        return self.phone
