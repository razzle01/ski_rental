from django.contrib import admin

from .models import InventoryCategory, InventoryItem


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'inventory_code', 'qr_token', 'kind', 'brand', 'size', 'status', 'price_day', 'image')
    readonly_fields = ('inventory_code', 'qr_token')


@admin.register(InventoryCategory)
class InventoryCategoryAdmin(admin.ModelAdmin):
    list_display = ('code', 'label', 'field_brand', 'field_model', 'field_size', 'field_length', 'field_width')
    readonly_fields = ('code',)
