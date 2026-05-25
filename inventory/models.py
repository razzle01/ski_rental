import uuid as _uuid_mod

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
    qr_token = models.UUIDField(default=_uuid_mod.uuid4, unique=True, editable=False)
    kind = models.CharField(max_length=30)
    brand = models.CharField(max_length=100, blank=True)
    model = models.CharField(max_length=100)
    size = models.CharField(max_length=50, blank=True)
    length = models.IntegerField(null=True, blank=True)
    width = models.CharField(max_length=50, null=True, blank=True)
    image = models.ImageField(upload_to='inventory/', null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available')
    price_day = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def _build_inventory_code(self):
        if not self.pk:
            raise ValidationError('Inventory code cannot be generated without primary key.')
        if self.pk > 999999:
            raise ValidationError('Inventory code space exhausted for 6-digit format.')
        return f'{self.pk:06d}'

    def save(self, *args, **kwargs):
        is_creating = self._state.adding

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

    def get_kind_display(self):
        for code, label in self.TYPE_CHOICES:
            if code == self.kind:
                return label
        try:
            return InventoryCategory.objects.get(code=self.kind).label
        except Exception:
            return self.kind

    def __str__(self):
        return f"{self.get_kind_display()} {self.brand} {self.model} ({self.size})"


class CategoryCover(models.Model):
    kind = models.CharField(max_length=30, unique=True, choices=InventoryItem.TYPE_CHOICES)
    image = models.ImageField(upload_to='category_covers/')

    def __str__(self):
        return f"Cover: {self.kind}"


class InventoryCategory(models.Model):
    code = models.CharField(max_length=50, unique=True, editable=False, blank=True)
    label = models.CharField(max_length=100)
    image = models.ImageField(upload_to='category_covers/', null=True, blank=True)

    field_brand = models.BooleanField(default=True)
    field_model = models.BooleanField(default=True)
    field_size = models.BooleanField(default=True)
    field_length = models.BooleanField(default=False)
    field_width = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        if self._state.adding and not self.code:
            self.code = _uuid_mod.uuid4().hex
            super().save(*args, **kwargs)
            final_code = f'cat_{self.pk}'
            self.code = final_code
            type(self).objects.filter(pk=self.pk).update(code=final_code)
            return
        super().save(*args, **kwargs)

    def field_config(self):
        return {
            'brand': self.field_brand,
            'model': self.field_model,
            'size': self.field_size,
            'length': self.field_length,
            'width': self.field_width,
        }

    def __str__(self):
        return self.label
