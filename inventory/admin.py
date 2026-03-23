from django.contrib import admin

from .models import InventoryItem


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'qr_token', 'kind', 'brand', 'size', 'status', 'price_day')
    readonly_fields = ('qr_token',)
