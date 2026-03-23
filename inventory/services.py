import base64
from io import BytesIO

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import InventoryItem

try:
    import qrcode
except ImportError:  # pragma: no cover - defensive fallback for incomplete env setup
    qrcode = None


def get_inventory_qr_payload(item):
    return str(item.qr_token)


def get_inventory_qr_data_uri(item):
    if qrcode is None:
        return None

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(get_inventory_qr_payload(item))
    qr.make(fit=True)

    image = qr.make_image(fill_color='black', back_color='white')
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    encoded = base64.b64encode(buffer.getvalue()).decode('ascii')
    return f'data:image/png;base64,{encoded}'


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
