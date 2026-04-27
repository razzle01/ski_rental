from datetime import date, timedelta
from decimal import Decimal

from django.db import models
from django.db.models import (
    Avg, Count, DecimalField, DurationField, ExpressionWrapper, F, Sum, Value,
)
from django.db.models.functions import Coalesce, ExtractHour, ExtractIsoWeekDay, TruncDate

_FINAL_PRICE = Coalesce(F('adjusted_price'), F('total_price'), output_field=DecimalField(max_digits=12, decimal_places=2))
from django.utils import timezone

from inventory.models import InventoryItem
from rentals.models import Rental, RentalItem


ZERO_DECIMAL = Decimal('0.00')

WEEKDAY_NAMES = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']


def _period_q_end_at(days):
    """Q-filter for closed rentals within the last `days` days (by end_at)."""
    if days is None:
        return models.Q()
    today = timezone.localdate()
    start_date = today - timedelta(days=days - 1)
    return models.Q(end_at__date__gte=start_date, end_at__date__lte=today)


def _period_q_created_at(days):
    """Q-filter for any rentals within the last `days` days (by created_at)."""
    if days is None:
        return models.Q()
    today = timezone.localdate()
    start_date = today - timedelta(days=days - 1)
    return models.Q(created_at__date__gte=start_date, created_at__date__lte=today)


def _period_q_start_at(days):
    """Q-filter for rentals within the last `days` days (by start_at)."""
    if days is None:
        return models.Q()
    today = timezone.localdate()
    start_date = today - timedelta(days=days - 1)
    return models.Q(start_at__date__gte=start_date, start_at__date__lte=today)


def get_dashboard_metrics(days=None):
    """
    Aggregate summary metrics.
    days=None means all time; otherwise filter closed rentals by end_at__date
    within the last `days` days.
    """
    period_q = _period_q_end_at(days)

    rentals_stats = Rental.objects.aggregate(
        revenue=Coalesce(
            Sum(_FINAL_PRICE, filter=models.Q(status='closed', total_price__isnull=False) & period_q),
            Value(ZERO_DECIMAL),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        ),
        closed_rentals_count=Count('id', filter=models.Q(status='closed') & period_q),
        open_rentals_count=Count('id', filter=models.Q(status='open')),
    )

    revenue = rentals_stats['revenue'] or ZERO_DECIMAL
    closed_count = rentals_stats['closed_rentals_count'] or 0
    average_check = revenue / closed_count if closed_count else ZERO_DECIMAL

    inventory_stats = InventoryItem.objects.aggregate(
        available_count=Count('id', filter=models.Q(status='available')),
        rented_count=Count('id', filter=models.Q(status='rented')),
        service_count=Count('id', filter=models.Q(status='service')),
    )
    available = inventory_stats['available_count'] or 0
    rented = inventory_stats['rented_count'] or 0
    service = inventory_stats['service_count'] or 0
    total_active = available + rented
    utilization = round(rented / total_active * 100, 1) if total_active else 0

    top_items_period_q = (
        models.Q(rentalitem__rental__status='closed') & models.Q(
            **{f'rentalitem__rental__{k}': v
               for k, v in _period_q_end_at(days).children}
        ) if days is not None and _period_q_end_at(days).children
        else models.Q(rentalitem__rental__status='closed')
    )
    if days is not None:
        today = timezone.localdate()
        start_date = today - timedelta(days=days - 1)
        top_items_period_q = models.Q(
            rentalitem__rental__status='closed',
            rentalitem__rental__end_at__date__gte=start_date,
            rentalitem__rental__end_at__date__lte=today,
        )
    else:
        top_items_period_q = models.Q(rentalitem__rental__status='closed')

    top_items = list(
        InventoryItem.objects.annotate(
            rentals_count=Count('rentalitem', filter=top_items_period_q)
        )
        .filter(rentals_count__gt=0)
        .order_by('-rentals_count', 'id')[:100]
    )

    return {
        'revenue': revenue,
        'closed_rentals_count': closed_count,
        'average_check': average_check,
        'open_rentals_count': rentals_stats['open_rentals_count'] or 0,
        'inventory': {
            'available': available,
            'rented': rented,
            'service': service,
        },
        'utilization': utilization,
        'top_items': top_items,
    }


def get_avg_rental_duration(days=None):
    """Average rental duration in days (float) for closed rentals."""
    period_q = _period_q_end_at(days)
    result = (
        Rental.objects.filter(models.Q(status='closed', end_at__isnull=False) & period_q)
        .annotate(
            duration=ExpressionWrapper(F('end_at') - F('start_at'), output_field=DurationField())
        )
        .aggregate(avg_duration=Avg('duration'))
    )
    avg = result['avg_duration']
    if avg is None:
        return None
    return round(avg.total_seconds() / 86400, 1)


def get_cancellation_rate(days=None):
    """Cancellation rate as float percentage (0–100) among closed+cancelled rentals."""
    period_q = _period_q_created_at(days)
    stats = Rental.objects.filter(period_q).aggregate(
        cancelled=Count('id', filter=models.Q(status='cancelled')),
        total=Count('id', filter=models.Q(status__in=['closed', 'cancelled'])),
    )
    cancelled = stats['cancelled'] or 0
    total = stats['total'] or 0
    return round(cancelled / total * 100, 1) if total else 0.0


def get_revenue_by_kind(days=None):
    """Revenue per equipment type for closed rentals (Python-side aggregation)."""
    if days is not None:
        today = timezone.localdate()
        start_date = today - timedelta(days=days - 1)
        period_q = models.Q(
            rental__end_at__date__gte=start_date,
            rental__end_at__date__lte=today,
        )
    else:
        period_q = models.Q()
    rental_items = (
        RentalItem.objects
        .filter(models.Q(rental__status='closed', rental__total_price__isnull=False) & period_q)
        .select_related('item', 'rental')
    )

    kind_revenue: dict = {}
    for ri in rental_items:
        breakdown = ri.rental.breakdown or {}
        charged_days = int(breakdown.get('charged_days', 1))
        revenue = ri.item.price_day * charged_days
        final_price = ri.rental.adjusted_price if ri.rental.adjusted_price is not None else ri.rental.total_price
        if final_price is not None and ri.rental.total_price:
            revenue = revenue * (final_price / ri.rental.total_price)
        kind = ri.item.kind
        if kind not in kind_revenue:
            kind_revenue[kind] = {
                'kind_display': ri.item.get_kind_display(),
                'revenue': ZERO_DECIMAL,
            }
        kind_revenue[kind]['revenue'] += revenue

    return sorted(kind_revenue.values(), key=lambda x: x['revenue'], reverse=True)


def get_revenue_by_weekday(days=None):
    """Revenue and rental count grouped by ISO weekday (1=Mon … 7=Sun)."""
    tz = timezone.get_current_timezone()
    period_q = _period_q_end_at(days)

    rows = (
        Rental.objects
        .filter(models.Q(status='closed', total_price__isnull=False) & period_q)
        .annotate(weekday=ExtractIsoWeekDay('end_at', tzinfo=tz))
        .values('weekday')
        .annotate(
            revenue=Coalesce(
                Sum(_FINAL_PRICE),
                Value(ZERO_DECIMAL),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            ),
            rentals_count=Count('id'),
        )
        .order_by('weekday')
    )

    rows_by_weekday = {row['weekday']: row for row in rows}
    return [
        {
            'weekday_name': WEEKDAY_NAMES[i - 1],
            'revenue': rows_by_weekday.get(i, {}).get('revenue', ZERO_DECIMAL),
            'rentals_count': rows_by_weekday.get(i, {}).get('rentals_count', 0),
        }
        for i in range(1, 8)
    ]


def get_hourly_starts(days=None):
    """Rental start counts grouped by local hour (working hours 8–22)."""
    tz = timezone.get_current_timezone()
    period_q = _period_q_start_at(days)

    rows = (
        Rental.objects
        .exclude(status='cancelled')
        .filter(period_q)
        .annotate(hour=ExtractHour('start_at', tzinfo=tz))
        .values('hour')
        .annotate(count=Count('id'))
        .order_by('hour')
    )

    rows_by_hour = {row['hour']: row['count'] for row in rows}
    max_count = max(rows_by_hour.values(), default=1) or 1

    return [
        {
            'label': f'{h:02d}:00',
            'count': rows_by_hour.get(h, 0),
            'bar_pct': round(rows_by_hour.get(h, 0) / max_count * 100),
        }
        for h in range(8, 23)
    ]


def get_daily_revenue(days=14):
    today = timezone.localdate()
    start_date = today - timedelta(days=days - 1)

    rows_by_day = {
        row['day']: row
        for row in Rental.objects.filter(
            status='closed',
            total_price__isnull=False,
            end_at__date__gte=start_date,
            end_at__date__lte=today,
        )
        .annotate(day=TruncDate('end_at'))
        .values('day')
        .annotate(
            revenue=Coalesce(
                Sum(_FINAL_PRICE),
                Value(ZERO_DECIMAL),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            ),
            rentals_count=Count('id'),
        )
    }

    result = []
    for offset in range(days):
        day = today - timedelta(days=offset)
        row = rows_by_day.get(day, {})
        result.append({
            'date': day,
            'revenue': row.get('revenue', ZERO_DECIMAL),
            'rentals_count': row.get('rentals_count', 0),
        })

    return result


def get_day_rentals(day: date):
    rentals = (
        Rental.objects.filter(status='closed', end_at__date=day)
        .select_related('customer')
        .prefetch_related('rentalitem_set__item')
        .order_by('end_at')
    )
    return list(rentals)


def get_dashboard_data(days: int = 14, mdays: int = None):
    data = get_dashboard_metrics(days=mdays)
    data['daily_revenue'] = get_daily_revenue(days=days)
    data['avg_rental_duration'] = get_avg_rental_duration(days=mdays)
    data['cancellation_rate'] = get_cancellation_rate(days=mdays)
    data['revenue_by_kind'] = get_revenue_by_kind(days=mdays)
    data['revenue_by_weekday'] = get_revenue_by_weekday(days=mdays)
    data['hourly_starts'] = get_hourly_starts(days=mdays)
    data['selected_days'] = days
    data['selected_mdays'] = mdays
    return data
