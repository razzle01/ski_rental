from datetime import datetime, time, timedelta
from decimal import Decimal
import re
import uuid
from urllib.parse import urlparse

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from customers.constants import COUNTRY_PHONE_RULES
from customers.models import Customer
from inventory.models import InventoryItem

from .models import Rental, RentalItem


WORK_START = time(8, 0, 0)
WORK_END = time(23, 0, 0)
EVENING_ISSUE_START = time(19, 0, 0)
BASE_PERIOD = timedelta(hours=24)
GRACE_PERIOD = timedelta(hours=1)
FIRST_DAY_LIMIT = BASE_PERIOD + GRACE_PERIOD
REGULAR_EXTENSION = timedelta(hours=24)
START_AT_TOLERANCE = timedelta(minutes=1)
ZERO_DECIMAL = Decimal('0.00')
CUSTOMER_SYNC_FIELDS = ('name', 'additional_info')
UUID_PATTERN = re.compile(
    r'[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}'
)
INVENTORY_CODE_PATTERN = re.compile(r'^\d{6}$')


def _to_local(dt):
    if timezone.is_aware(dt):
        return timezone.localtime(dt)
    return dt


def _ensure_aware(dt):
    if timezone.is_aware(dt):
        return dt
    return timezone.make_aware(dt, timezone.get_current_timezone())


def normalize_phone_code(value):
    raw = (value or '').strip()
    if not raw:
        return ''
    if raw.startswith('+'):
        digits = re.sub(r'\D', '', raw[1:])
    else:
        digits = re.sub(r'\D', '', raw)
    if not digits:
        return ''
    return f'+{digits}'


def normalize_local_phone(value):
    return re.sub(r'\D', '', value or '')


def parse_inventory_qr_token(raw_value):
    raw = (raw_value or '').strip()
    if not raw:
        raise ValidationError('Введите QR-токен предмета.')

    candidates = [raw]

    if raw.lower().startswith('inventory:'):
        candidates.append(raw.split(':', 1)[1].strip())

    parsed = urlparse(raw)
    if parsed.scheme and parsed.path:
        candidates.append(parsed.path.strip('/').split('/')[-1])
    elif raw.startswith('/'):
        candidates.append(raw.strip('/').split('/')[-1])

    for candidate in candidates:
        cleaned = (candidate or '').strip()
        if not cleaned:
            continue
        try:
            return uuid.UUID(cleaned)
        except (ValueError, AttributeError, TypeError):
            continue

    matched = UUID_PATTERN.search(raw)
    if matched:
        return uuid.UUID(matched.group(0))

    raise ValidationError('Не удалось распознать QR-токен предмета.')


def resolve_inventory_item_by_qr(raw_value):
    token = parse_inventory_qr_token(raw_value)
    item = InventoryItem.objects.filter(qr_token=token).first()
    if item is None:
        raise ValidationError('Предмет по QR-коду не найден.')
    return item


def parse_inventory_code(raw_value):
    value = (raw_value or '').strip()
    if not value:
        raise ValidationError('Введите 6-значный код инвентаря.')
    if not INVENTORY_CODE_PATTERN.fullmatch(value):
        raise ValidationError('Код инвентаря должен содержать ровно 6 цифр.')
    return value


def resolve_inventory_item_by_code(raw_value):
    inventory_code = parse_inventory_code(raw_value)
    item = InventoryItem.objects.filter(inventory_code=inventory_code).first()
    if item is None:
        raise ValidationError('Предмет с таким кодом инвентаря не найден.')
    return item


def resolve_inventory_item_from_scan_value(raw_value):
    raw = (raw_value or '').strip()
    if not raw:
        raise ValidationError('Пустое значение сканирования.')

    # QR payloads from previous stages are token-oriented.
    try:
        return resolve_inventory_item_by_qr(raw)
    except ValidationError:
        # Keep fallback for operational resilience if scanner sends manual code text.
        return resolve_inventory_item_by_code(raw)


def validate_item_available_for_rental(item):
    if item.status == 'rented':
        raise ValidationError('Предмет уже находится в аренде.')
    if item.status == 'service':
        raise ValidationError('Предмет находится в сервисе и недоступен для аренды.')
    if item.status == 'written_off':
        raise ValidationError('Предмет списан и недоступен для аренды.')
    if item.status != 'available':
        raise ValidationError('Предмет недоступен для аренды.')
    return item


def resolve_country_by_phone_code(phone_code):
    for country, rules in COUNTRY_PHONE_RULES.items():
        if rules['code'] == phone_code:
            return country
    raise ValidationError('Некорректный код страны.')


def _is_blank(value):
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return False


def get_customer_sync_payload(customer):
    payload = {}
    for field in CUSTOMER_SYNC_FIELDS:
        value = getattr(customer, field, '')
        payload[field] = value or ''
    return payload


def enrich_customer_empty_fields(customer, customer_data):
    update_fields = []
    for field in CUSTOMER_SYNC_FIELDS:
        current_value = getattr(customer, field, '')
        incoming_value = customer_data.get(field, '')
        if _is_blank(current_value) and not _is_blank(incoming_value):
            setattr(customer, field, incoming_value)
            update_fields.append(field)

    if update_fields:
        customer.save(update_fields=update_fields)

    return customer


def validate_working_time(dt):
    local_dt = _to_local(dt)
    if local_dt.time() < WORK_START or local_dt.time() >= WORK_END:
        raise ValidationError(
            'Операция недоступна: прокат работает с 08:00 до 23:00 (последняя операция — 22:59).'
        )


def validate_rental_start(start_at):
    local_start = _to_local(start_at)
    validate_working_time(local_start)
    # Временно отключено для ручного тестирования:
    # now = _to_local(timezone.now())
    # if abs(local_start - now) > START_AT_TOLERANCE:
    #     raise ValidationError('Время начала аренды должно быть в пределах 1 минуты от текущего времени.')


def calculate_charge_breakdown(start_at, end_at):
    if end_at is None:
        raise ValidationError('Нельзя рассчитать итог без времени завершения аренды.')

    local_start = _to_local(start_at)
    local_end = _to_local(end_at)

    if local_end < local_start:
        raise ValidationError('Нельзя закрыть аренду раньше времени начала.')

    validate_working_time(local_start)
    validate_working_time(local_end)

    same_day_evening_return = (
        local_start.time() >= EVENING_ISSUE_START
        and local_end.date() == local_start.date()
        and local_end.time() < WORK_END
    )

    pricing_rule = 'issued_before_19'
    comment = 'Выдача до 19:00. Расчёт аренды начат с фактического времени выдачи.'
    if same_day_evening_return:
        pricing_rule = 'issued_after_19_returned_same_day_before_23'
        comment = 'Выдача после 19:00 и возврат до 23:00 того же дня. Начислены одни полные сутки.'
    elif local_start.time() >= EVENING_ISSUE_START:
        pricing_rule = 'issued_after_19_not_returned_before_23'
        comment = (
            'Выдача после 19:00. Возврат не был оформлен до 23:00, '
            'поэтому расчётный период начат с 08:00 следующего дня.'
        )

    if local_start.time() < EVENING_ISSUE_START or same_day_evening_return:
        calculation_start = local_start
    else:
        next_day = local_start.date() + timedelta(days=1)
        naive_start = datetime.combine(next_day, WORK_START)
        if timezone.is_aware(local_start):
            calculation_start = timezone.make_aware(naive_start, timezone.get_current_timezone())
        else:
            calculation_start = naive_start

    grace_applied = False
    if same_day_evening_return:
        charged_days = 1
    else:
        elapsed = local_end - calculation_start
        grace_applied = BASE_PERIOD < elapsed <= FIRST_DAY_LIMIT
        if elapsed <= FIRST_DAY_LIMIT:
            charged_days = 1
        else:
            extra = elapsed - FIRST_DAY_LIMIT
            charged_days = 1 + ((extra + REGULAR_EXTENSION - timedelta(microseconds=1)) // REGULAR_EXTENSION)

    charged_days = max(1, int(charged_days))

    return {
        'calculation_start': _to_local(calculation_start).isoformat(),
        'charged_days': charged_days,
        'pricing_rule': pricing_rule,
        'comment': comment,
        'grace_applied': grace_applied,
        'same_day_evening_return': same_day_evening_return,
    }


def _daily_price_total(rental):
    rental_items = rental.rentalitem_set.select_related('item')
    return sum((ri.item.price_day for ri in rental_items), ZERO_DECIMAL)


def calculate_total_price(rental, breakdown=None, *, daily_price_total=None):
    if rental.end_at is None:
        raise ValidationError('Нельзя рассчитать итог без времени завершения аренды.')

    if breakdown is None:
        breakdown = calculate_charge_breakdown(rental.start_at, rental.end_at)

    if daily_price_total is None:
        daily_price_total = _daily_price_total(rental)
    return Decimal(breakdown['charged_days']) * daily_price_total


def _create_rental_for_customer(customer, deposit_type, start_at, selected_items):
    selected_ids = list(selected_items.values_list('id', flat=True))

    locked_items = list(
        InventoryItem.objects.select_for_update().filter(id__in=selected_ids)
    )

    if len(locked_items) != len(selected_ids):
        raise ValidationError(
            'Один или несколько выбранных предметов уже заняты. Обновите страницу.'
        )

    if any(item.status != 'available' for item in locked_items):
        raise ValidationError(
            'Один или несколько выбранных предметов уже заняты. Обновите страницу.'
        )

    rental = Rental.objects.create(customer=customer, deposit_type=deposit_type, start_at=start_at)
    RentalItem.objects.bulk_create(
        [RentalItem(rental=rental, item=item) for item in locked_items]
    )
    InventoryItem.objects.filter(id__in=selected_ids).update(status='rented')
    return rental


def create_rental(customer, deposit_type, start_at, selected_items):
    with transaction.atomic():
        rental = _create_rental_for_customer(customer, deposit_type, start_at, selected_items)

    return rental


def resolve_customer_by_phone(phone_code, phone):
    return Customer.objects.filter(phone_code=phone_code, phone=phone).first()


def create_rental_with_customer_data(*, customer_data, deposit_type, start_at, selected_items):
    with transaction.atomic():
        customer = resolve_customer_by_phone(
            customer_data['phone_code'],
            customer_data['phone'],
        )
        if customer is None:
            country = resolve_country_by_phone_code(customer_data['phone_code'])
            customer = Customer.objects.create(
                name=customer_data['name'],
                country=country,
                phone_code=customer_data['phone_code'],
                phone=customer_data['phone'],
                additional_info=customer_data.get('additional_info', ''),
            )
        else:
            enrich_customer_empty_fields(customer, customer_data)
        rental = _create_rental_for_customer(customer, deposit_type, start_at, selected_items)

    return rental


def add_item_to_open_rental_by_qr(rental_id, qr_value):
    with transaction.atomic():
        rental = Rental.objects.select_for_update().filter(pk=rental_id).first()
        if rental is None:
            raise ValidationError('Аренда не найдена.')

        if rental.status != 'open':
            raise ValidationError('Редактировать можно только открытую аренду.')

        qr_item = resolve_inventory_item_by_qr(qr_value)
        item = InventoryItem.objects.select_for_update().filter(pk=qr_item.pk).first()
        if item is None:
            raise ValidationError('Предмет по QR-коду не найден.')

        if RentalItem.objects.filter(rental_id=rental_id, item_id=item.id).exists():
            raise ValidationError('Этот предмет уже добавлен в аренду.')

        if item.status == 'rented':
            raise ValidationError('Предмет уже находится в аренде.')
        if item.status == 'service':
            raise ValidationError('Предмет находится в сервисе и недоступен для аренды.')
        if item.status == 'written_off':
            raise ValidationError('Предмет списан и недоступен для аренды.')
        if item.status != 'available':
            raise ValidationError('Предмет недоступен для аренды.')

        rental_item = RentalItem.objects.create(rental_id=rental_id, item=item)
        item.status = 'rented'
        item.save(update_fields=['status'])

    return rental_item


def mark_item_service(rental_id, item_id):
    with transaction.atomic():
        rental_item = (
            RentalItem.objects.select_for_update()
            .select_related('rental', 'item')
            .filter(rental_id=rental_id, item_id=item_id)
            .first()
        )

        if rental_item is None:
            raise ValidationError('Предмет не найден в этой аренде.')

        if rental_item.rental.status != 'open':
            raise ValidationError('Нельзя отправить предмет в сервис для закрытой аренды.')

        item = InventoryItem.objects.select_for_update().get(pk=rental_item.item_id)

        rental_item.return_state = 'service'
        rental_item.save(update_fields=['return_state'])

        item.status = 'service'
        item.save(update_fields=['status'])

    return rental_item, item


def close_rental(rental, *, end_at_override=None):
    with transaction.atomic():
        rental.refresh_from_db(fields=['status', 'total_price'])
        if rental.status == 'closed' and rental.total_price is not None:
            return rental

        if rental.status == 'closed':
            return rental

        end_at = end_at_override if end_at_override is not None else timezone.now()
        end_at = _ensure_aware(end_at)
        validate_working_time(end_at)
        if _to_local(end_at) < _to_local(rental.start_at):
            raise ValidationError('Нельзя закрыть аренду раньше времени начала.')

        rental.end_at = end_at
        rental.status = 'closed'

        breakdown = calculate_charge_breakdown(rental.start_at, rental.end_at)
        daily_price_total = _daily_price_total(rental)
        total_price = calculate_total_price(
            rental,
            breakdown=breakdown,
            daily_price_total=daily_price_total,
        )
        breakdown.update(
            {
                'start_at': _to_local(rental.start_at).isoformat(),
                'end_at': _to_local(rental.end_at).isoformat(),
                'daily_price_total': str(daily_price_total),
                'total_price': str(total_price),
            }
        )

        rental.total_price = total_price
        rental.breakdown = breakdown
        rental.save(update_fields=['end_at', 'status', 'total_price', 'breakdown'])

        available_item_ids = rental.rentalitem_set.filter(return_state='ok').values_list('item_id', flat=True)
        InventoryItem.objects.filter(id__in=available_item_ids).update(status='available')

    return rental


def update_open_rental(rental, *, deposit_type, start_at):
    with transaction.atomic():
        rental.refresh_from_db(fields=['status', 'deposit_type', 'start_at'])
        if rental.status != 'open':
            raise ValidationError('Редактировать можно только открытую аренду.')

        rental.deposit_type = deposit_type
        rental.start_at = start_at
        rental.save(update_fields=['deposit_type', 'start_at'])

    return rental


def remove_item_from_open_rental(rental_id, item_id):
    with transaction.atomic():
        rental = Rental.objects.select_for_update().filter(pk=rental_id).first()
        if rental is None:
            raise ValidationError('Аренда не найдена.')

        if rental.status != 'open':
            raise ValidationError('Редактировать можно только открытую аренду.')

        rental_items = RentalItem.objects.select_for_update().filter(rental_id=rental_id)
        if rental_items.count() <= 1:
            raise ValidationError('The last item cannot be removed from the rental. Use rental cancellation instead.')

        rental_item = rental_items.filter(item_id=item_id).first()
        if rental_item is None:
            raise ValidationError('Предмет не найден в этой аренде.')

        item = InventoryItem.objects.select_for_update().get(pk=item_id)
        rental_item.delete()

        if item.status == 'rented':
            item.status = 'available'
            item.save(update_fields=['status'])

    return rental


def cancel_rental(rental):
    with transaction.atomic():
        rental.refresh_from_db(fields=['status', 'end_at', 'total_price', 'breakdown'])

        if rental.status == 'closed':
            raise ValidationError('Нельзя отменить закрытую аренду.')

        if rental.status == 'cancelled':
            raise ValidationError('Аренда уже отменена.')

        rental.status = 'cancelled'
        rental.end_at = None
        rental.total_price = None
        rental.breakdown = None
        rental.save(update_fields=['status', 'end_at', 'total_price', 'breakdown'])

        available_item_ids = rental.rentalitem_set.filter(return_state='ok').values_list('item_id', flat=True)
        InventoryItem.objects.filter(id__in=available_item_ids, status='rented').update(status='available')

    return rental
