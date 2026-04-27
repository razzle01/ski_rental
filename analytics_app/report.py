"""Build an Excel workbook for the analytics report."""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


_HEADER_FILL = PatternFill(fill_type='solid', fgColor='2C5F8A')
_HEADER_FONT = Font(bold=True, color='FFFFFF', size=11)
_LABEL_FONT = Font(bold=True)
_THIN = Side(style='thin', color='CCCCCC')
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _h(ws, row, col, value):
    """Header cell."""
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = _HEADER_FONT
    cell.fill = _HEADER_FILL
    cell.alignment = Alignment(horizontal='center', vertical='center')
    cell.border = _BORDER
    return cell


def _d(ws, row, col, value, fmt=None, bold=False, align='left'):
    """Data cell."""
    cell = ws.cell(row=row, column=col, value=value)
    cell.border = _BORDER
    cell.alignment = Alignment(horizontal=align, vertical='center')
    if fmt:
        cell.number_format = fmt
    if bold:
        cell.font = Font(bold=True)
    return cell


def _w(ws, col, width):
    ws.column_dimensions[get_column_letter(col)].width = width


def _build_summary_sheet(wb, metrics, avg_duration, cancellation_rate):
    ws = wb.active
    ws.title = 'Сводка'
    ws.row_dimensions[1].height = 28

    ws.merge_cells('A1:B1')
    title = ws['A1']
    title.value = 'Сводные показатели'
    title.font = Font(bold=True, size=14)
    title.alignment = Alignment(horizontal='center', vertical='center')

    rows = [
        ('Выручка (закрытые аренды), ₽', metrics['revenue'], '#,##0.00'),
        ('Закрытых аренд', metrics['closed_rentals_count'], None),
        ('Средний чек, ₽', metrics['average_check'], '#,##0.00'),
        ('Средняя длительность аренды, дн.', avg_duration, '0.0'),
        ('Процент отмен, %', cancellation_rate, '0.0'),
        (None, None, None),
        ('Открытых аренд сейчас', metrics['open_rentals_count'], None),
        ('Загруженность инвентаря, %', metrics['utilization'], '0.0'),
        (None, None, None),
        ('Инвентарь: доступно', metrics['inventory']['available'], None),
        ('Инвентарь: в аренде', metrics['inventory']['rented'], None),
        ('Инвентарь: сервис', metrics['inventory']['service'], None),
    ]

    for i, (label, value, fmt) in enumerate(rows, start=2):
        if label is None:
            continue
        lc = ws.cell(row=i, column=1, value=label)
        lc.font = _LABEL_FONT
        lc.border = _BORDER
        lc.alignment = Alignment(vertical='center')

        vc = ws.cell(row=i, column=2, value=float(value) if value is not None else '—')
        vc.border = _BORDER
        vc.alignment = Alignment(horizontal='right', vertical='center')
        if fmt and value is not None:
            vc.number_format = fmt

    _w(ws, 1, 38)
    _w(ws, 2, 18)


def _build_daily_sheet(wb, daily_revenue, daily_days):
    ws = wb.create_sheet(title=f'Выручка по дням ({daily_days} дн.)')
    ws.row_dimensions[1].height = 22

    _h(ws, 1, 1, 'Дата')
    _h(ws, 1, 2, 'Выручка, ₽')
    _h(ws, 1, 3, 'Аренд')

    for i, row in enumerate(daily_revenue, start=2):
        dc = _d(ws, i, 1, row['date'], fmt='DD.MM.YYYY', align='center')
        _d(ws, i, 2, float(row['revenue']), fmt='#,##0.00', align='right')
        _d(ws, i, 3, row['rentals_count'], align='center')

    total_row = len(daily_revenue) + 2
    _d(ws, total_row, 1, 'Итого', bold=True, align='right')
    tv = ws.cell(row=total_row, column=2, value=f'=SUM(B2:B{total_row - 1})')
    tv.font = Font(bold=True)
    tv.border = _BORDER
    tv.number_format = '#,##0.00'
    tv.alignment = Alignment(horizontal='right', vertical='center')
    tc = ws.cell(row=total_row, column=3, value=f'=SUM(C2:C{total_row - 1})')
    tc.font = Font(bold=True)
    tc.border = _BORDER
    tc.alignment = Alignment(horizontal='center', vertical='center')

    _w(ws, 1, 16)
    _w(ws, 2, 18)
    _w(ws, 3, 10)


def _build_kind_sheet(wb, revenue_by_kind):
    ws = wb.create_sheet(title='Выручка по типам')
    ws.row_dimensions[1].height = 22

    _h(ws, 1, 1, 'Тип оборудования')
    _h(ws, 1, 2, 'Выручка, ₽')

    for i, row in enumerate(revenue_by_kind, start=2):
        _d(ws, i, 1, row['kind_display'])
        _d(ws, i, 2, float(row['revenue']), fmt='#,##0.00', align='right')

    if revenue_by_kind:
        total_row = len(revenue_by_kind) + 2
        _d(ws, total_row, 1, 'Итого', bold=True, align='right')
        tv = ws.cell(row=total_row, column=2, value=f'=SUM(B2:B{total_row - 1})')
        tv.font = Font(bold=True)
        tv.border = _BORDER
        tv.number_format = '#,##0.00'
        tv.alignment = Alignment(horizontal='right', vertical='center')

    _w(ws, 1, 28)
    _w(ws, 2, 18)


def _build_weekday_sheet(wb, revenue_by_weekday):
    ws = wb.create_sheet(title='Выручка по дням недели')
    ws.row_dimensions[1].height = 22

    _h(ws, 1, 1, 'День недели')
    _h(ws, 1, 2, 'Выручка, ₽')
    _h(ws, 1, 3, 'Аренд')

    for i, row in enumerate(revenue_by_weekday, start=2):
        _d(ws, i, 1, row['weekday_name'])
        _d(ws, i, 2, float(row['revenue']), fmt='#,##0.00', align='right')
        _d(ws, i, 3, row['rentals_count'], align='center')

    _w(ws, 1, 16)
    _w(ws, 2, 18)
    _w(ws, 3, 10)


def _build_hourly_sheet(wb, hourly_starts):
    ws = wb.create_sheet(title='Распределение по часам')
    ws.row_dimensions[1].height = 22

    _h(ws, 1, 1, 'Час')
    _h(ws, 1, 2, 'Открыто аренд')

    for i, row in enumerate(hourly_starts, start=2):
        _d(ws, i, 1, row['label'], align='center')
        _d(ws, i, 2, row['count'], align='center')

    _w(ws, 1, 12)
    _w(ws, 2, 18)


def build_report_workbook(
    metrics, daily_revenue, daily_days,
    avg_duration, cancellation_rate,
    revenue_by_kind, revenue_by_weekday, hourly_starts,
):
    wb = Workbook()
    _build_summary_sheet(wb, metrics, avg_duration, cancellation_rate)
    _build_daily_sheet(wb, daily_revenue, daily_days)
    _build_kind_sheet(wb, revenue_by_kind)
    _build_weekday_sheet(wb, revenue_by_weekday)
    _build_hourly_sheet(wb, hourly_starts)
    return wb
