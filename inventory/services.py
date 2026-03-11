from django.core.exceptions import ValidationError
from django.db import transaction

from .models import InventoryItem


@transaction.atomic
def change_item_status(item_id, new_status):
    item = InventoryItem.objects.select_for_update().get(pk=item_id)

    if item.status == 'rented':
        raise ValidationError('Нельзя изменить статус предмета, пока он находится в аренде.')

    allowed_transitions = {
        'available': 'service',
        'service': 'available',
    }

    if allowed_transitions.get(item.status) != new_status:
        raise ValidationError('Недопустимое изменение статуса предмета.')

    item.status = new_status
    item.save(update_fields=['status'])
    return item


@transaction.atomic
def write_off_item(item_id):
    item = InventoryItem.objects.select_for_update().get(pk=item_id)

    if item.status == 'rented':
        raise ValidationError('Нельзя списать предмет, пока он находится в аренде.')

    if item.status == 'written_off':
        raise ValidationError('Предмет уже списан.')

    item.status = 'written_off'
    item.save(update_fields=['status'])
    return item
