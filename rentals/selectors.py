import re
from datetime import datetime
from django.utils import timezone

from .models import Rental


def _parse_datetime(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None

    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _matches_query(rental, query, digits_query):
    customer = rental.customer
    name = (customer.name or '').casefold()
    query_text = query.casefold()
    if query_text in name:
        return True

    phone = customer.phone or ''
    phone_code = customer.phone_code or ''
    full_phone = f'{phone_code}{phone}'

    if query_text in full_phone.casefold():
        return True

    if digits_query:
        if digits_query in re.sub(r'\D', '', phone):
            return True
        if digits_query in re.sub(r'\D', '', full_phone):
            return True

    return False


def get_filtered_rentals(params):
    queryset = Rental.objects.select_related('customer').order_by('-created_at')

    status = params.get('status')
    if status in {'open', 'closed'}:
        queryset = queryset.filter(status=status)

    deposit_type = params.get('deposit_type')
    if deposit_type in {'passport', 'driver_license', 'other'}:
        queryset = queryset.filter(deposit_type=deposit_type)

    start_from = _parse_datetime(params.get('start_from'))
    if start_from:
        queryset = queryset.filter(start_at__gte=start_from)

    start_to = _parse_datetime(params.get('start_to'))
    if start_to:
        queryset = queryset.filter(start_at__lte=start_to)

    end_from = _parse_datetime(params.get('end_from'))
    if end_from:
        queryset = queryset.filter(end_at__gte=end_from)

    end_to = _parse_datetime(params.get('end_to'))
    if end_to:
        queryset = queryset.filter(end_at__lte=end_to)

    query = (params.get('q') or '').strip()
    if query:
        digits_query = re.sub(r'\D', '', query)

        # SQLite may be case-sensitive for Cyrillic in icontains; apply robust casefold matching in Python.
        matched_ids = [
            rental.id for rental in queryset
            if _matches_query(rental, query, digits_query)
        ]
        queryset = queryset.filter(id__in=matched_ids)

    return queryset
