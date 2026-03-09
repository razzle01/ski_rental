import re
from datetime import date, datetime, time

from django.utils import timezone

from .models import Customer


def _parse_created_datetime(value, *, is_end=False):
    if not value:
        return None

    value = value.strip()
    try:
        if 'T' in value:
            dt = datetime.fromisoformat(value)
        else:
            d = date.fromisoformat(value)
            dt = datetime.combine(d, time.max if is_end else time.min)
    except ValueError:
        return None

    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _matches_query(customer, query, digits_query):
    if query.casefold() in (customer.name or '').casefold():
        return True

    phone = customer.phone or ''
    phone_code = customer.phone_code or ''
    full_phone = f'{phone_code}{phone}'

    if query.casefold() in full_phone.casefold():
        return True

    if digits_query:
        if digits_query in re.sub(r'\D', '', phone):
            return True
        if digits_query in re.sub(r'\D', '', full_phone):
            return True

    return False


def get_filtered_customers(params):
    queryset = Customer.objects.all().order_by('-created_at')

    country = (params.get('country') or '').strip()
    if country and country in {choice[0] for choice in Customer._meta.get_field('country').choices}:
        queryset = queryset.filter(country=country)

    created_from = _parse_created_datetime(params.get('created_from'), is_end=False)
    if created_from:
        queryset = queryset.filter(created_at__gte=created_from)

    created_to = _parse_created_datetime(params.get('created_to'), is_end=True)
    if created_to:
        queryset = queryset.filter(created_at__lte=created_to)

    query = (params.get('q') or '').strip()
    if query:
        digits_query = re.sub(r'\D', '', query)
        matched_ids = [
            customer.id for customer in queryset
            if _matches_query(customer, query, digits_query)
        ]
        queryset = queryset.filter(id__in=matched_ids)

    return queryset
