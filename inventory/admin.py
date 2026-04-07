from django.contrib import admin

from .models import InventoryItem


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'inventory_code', 'qr_token', 'kind', 'sex', 'brand', 'size', 'status', 'price_day')
    readonly_fields = ('inventory_code', 'qr_token')
