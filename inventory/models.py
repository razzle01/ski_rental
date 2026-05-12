import uuid
from urllib.parse import quote

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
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

    inventory_code_validator = RegexValidator(
        regex=r'^\d{6}$',
        message='Inventory code must contain exactly 6 digits.',
    )

    inventory_code = models.CharField(
        max_length=6,
        unique=True,
        editable=False,
        null=True,
        blank=True,
        validators=[inventory_code_validator],
    )
    qr_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    kind = models.CharField(max_length=30, choices=TYPE_CHOICES)
    brand = models.CharField(max_length=100, blank=True)
    model = models.CharField(max_length=100)
    size = models.CharField(max_length=50, blank=True)
    width = models.CharField(max_length=50, null=True, blank=True)
    image = models.ImageField(upload_to='inventory/', null=True, blank=True)
    image_url = models.CharField(max_length=500, blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available')
    price_day = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def _build_inventory_code(self):
        if not self.pk:
            raise ValidationError('Inventory code cannot be generated without primary key.')
        if self.pk > 999999:
            raise ValidationError('Inventory code space exhausted for 6-digit format.')
        return f'{self.pk:06d}'

    def _build_default_image_url(self):
        title = f'{self.get_kind_display()} {self.brand} {self.model}'.strip()
        if not title:
            title = self.get_kind_display() or 'Инвентарь'
        return f'https://placehold.co/900x600?text={quote(title)}'

    @property
    def image_src(self):
        if self.image:
            return self.image.url
        return self.image_url

    def save(self, *args, **kwargs):
        is_creating = self._state.adding

        if not self.image_url:
            self.image_url = self._build_default_image_url()

        if is_creating:
            super().save(*args, **kwargs)
            if not self.inventory_code:
                self.inventory_code = self._build_inventory_code()
                type(self).objects.filter(pk=self.pk).update(inventory_code=self.inventory_code)
            return

        if self.pk and not self.inventory_code:
            self.inventory_code = self._build_inventory_code()
            update_fields = kwargs.get('update_fields')
            if update_fields is not None:
                kwargs['update_fields'] = set(update_fields) | {'inventory_code'}

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_kind_display()} {self.brand} {self.model} ({self.size})"
