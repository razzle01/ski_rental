from datetime import date
from decimal import Decimal

from django.shortcuts import render
from django.http import Http404, HttpResponse

from config.authz import manager_required

from .services import (
    get_dashboard_data, get_day_rentals, get_daily_revenue, get_dashboard_metrics,
    get_avg_rental_duration, get_cancellation_rate, get_revenue_by_kind,
    get_revenue_by_weekday, get_hourly_starts,
)
from .report import build_report_workbook

ALLOWED_MDAYS = {7, 14, 30, 90}
DEFAULT_MDAYS = None          # None = all time
DAILY_REVENUE_FALLBACK = 30   # days shown in the table when mdays=None


def _parse_mdays(request):
    raw = request.GET.get('mdays', 'all')
    if raw == 'all':
        return None
    try:
        mdays = int(raw)
    except (ValueError, TypeError):
        return DEFAULT_MDAYS
    return mdays if mdays in ALLOWED_MDAYS else DEFAULT_MDAYS


@manager_required
def analytics_dashboard(request):
    mdays = _parse_mdays(request)
    daily_days = mdays if mdays is not None else DAILY_REVENUE_FALLBACK
    context = get_dashboard_data(days=daily_days, mdays=mdays)
    context['allowed_mdays'] = sorted(ALLOWED_MDAYS)
    context['selected_mdays_str'] = 'all' if mdays is None else str(mdays)
    return render(request, 'analytics_app/dashboard.html', context)


@manager_required
def analytics_day_detail(request, date_str):
    try:
        day = date.fromisoformat(date_str)
    except ValueError:
        raise Http404
    rentals = get_day_rentals(day)
    total = sum(
        (r.total_price for r in rentals if r.total_price is not None),
        start=Decimal('0.00'),
    )
    return render(request, 'analytics_app/day_detail.html', {
        'day': day,
        'rentals': rentals,
        'total': total,
    })


@manager_required
def analytics_export(request):
    mdays = _parse_mdays(request)
    daily_days = mdays if mdays is not None else DAILY_REVENUE_FALLBACK
    wb = build_report_workbook(
        metrics=get_dashboard_metrics(days=mdays),
        daily_revenue=get_daily_revenue(days=daily_days),
        daily_days=daily_days,
        avg_duration=get_avg_rental_duration(days=mdays),
        cancellation_rate=get_cancellation_rate(days=mdays),
        revenue_by_kind=get_revenue_by_kind(days=mdays),
        revenue_by_weekday=get_revenue_by_weekday(days=mdays),
        hourly_starts=get_hourly_starts(days=mdays),
    )

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="analytics_report.xlsx"'
    wb.save(response)
    return response
