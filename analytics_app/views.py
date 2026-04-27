from datetime import date
from decimal import Decimal

from django.shortcuts import render
from django.http import Http404, HttpResponse

from config.authz import manager_required

from .services import get_dashboard_data, get_day_rentals, get_daily_revenue, get_dashboard_metrics
from .report import build_report_workbook

ALLOWED_DAYS = {7, 14, 30, 90}
DEFAULT_DAYS = 14

ALLOWED_MDAYS = {7, 14, 30, 90}   # None = all time
DEFAULT_MDAYS = None


def _parse_days(request):
    try:
        days = int(request.GET.get('days', DEFAULT_DAYS))
    except (ValueError, TypeError):
        days = DEFAULT_DAYS
    return days if days in ALLOWED_DAYS else DEFAULT_DAYS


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
    days = _parse_days(request)
    mdays = _parse_mdays(request)
    context = get_dashboard_data(days=days, mdays=mdays)
    context['allowed_days'] = sorted(ALLOWED_DAYS)
    context['allowed_mdays'] = sorted(ALLOWED_MDAYS)
    # Template needs string representation of mdays for <select> matching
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
    days = _parse_days(request)
    mdays = _parse_mdays(request)
    metrics = get_dashboard_metrics(days=mdays)
    daily_revenue = get_daily_revenue(days=days)
    wb = build_report_workbook(metrics, daily_revenue, days)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="analytics_report.xlsx"'
    wb.save(response)
    return response
