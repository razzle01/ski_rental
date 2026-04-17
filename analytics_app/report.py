"""Build an Excel workbook for the analytics report."""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


_HEADER_FILL = PatternFill(fill_type='solid', fgColor='2C5F8A')
_HEADER_FONT = Font(bold=True, color='FFFFFF', size=11)
_LABEL_FONT = Font(bold=True, size=11)
_THIN = Side(style='thin', color='CCCCCC')
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _header_cell(ws, row, col, value):
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = _HEADER_FONT
    cell.fill = _HEADER_FILL
    cell.alignment = Alignment(horizontal='center', vertical='center')
    cell.border = _BORDER
    return cell


def _data_cell(ws, row, col, value, number_format=None, bold=False):
    cell = ws.cell(row=row, column=col, value=value)
    cell.border = _BORDER
    cell.alignment = Alignment(vertical='center')
    if number_format:
        cell.number_format = number_format
    if bold:
        cell.font = Font(bold=True)
    return cell


def _set_col_width(ws, col, width):
    ws.column_dimensions[get_column_letter(col)].width = width


def _build_summary_sheet(wb, metrics):
    ws = wb.active
    ws.title = 'Сводка'
    ws.row_dimensions[1].height = 28

    # Title
    ws.merge_cells('A1:B1')
    title = ws['A1']
    title.value = 'Сводные показатели'
    title.font = Font(bold=True, size=14)
    title.alignment = Alignment(horizontal='center', vertical='center')

    rows = [
        ('Выручка (закрытые аренды), ₽', metrics['revenue']),
        ('Закрытых аренд', metrics['closed_rentals_count']),
        ('Средний чек, ₽', metrics['average_check']),
        ('Открытых аренд', metrics['open_rentals_count']),
        (None, None),
        ('Инвентарь: доступно', metrics['inventory']['available']),
        ('Инвентарь: в аренде', metrics['inventory']['rented']),
        ('Инвентарь: сервис', metrics['inventory']['service']),
    ]

    for i, (label, value) in enumerate(rows, start=2):
        if label is None:
            continue
        label_cell = ws.cell(row=i, column=1, value=label)
        label_cell.font = _LABEL_FONT
        label_cell.border = _BORDER
        label_cell.alignment = Alignment(vertical='center')

        val_cell = ws.cell(row=i, column=2, value=value)
        val_cell.border = _BORDER
        val_cell.alignment = Alignment(horizontal='right', vertical='center')
        if '₽' in label:
            val_cell.number_format = '#,##0.00'

    _set_col_width(ws, 1, 38)
    _set_col_width(ws, 2, 18)


def _build_daily_sheet(wb, daily_revenue, days):
    ws = wb.create_sheet(title=f'Выручка по дням ({days} дн.)')
    ws.row_dimensions[1].height = 24

    _header_cell(ws, 1, 1, 'Дата')
    _header_cell(ws, 1, 2, 'Выручка, ₽')

    for i, row in enumerate(daily_revenue, start=2):
        date_cell = _data_cell(ws, i, 1, row['date'])
        date_cell.number_format = 'DD.MM.YYYY'
        date_cell.alignment = Alignment(horizontal='center', vertical='center')

        rev_cell = _data_cell(ws, i, 2, float(row['revenue']), number_format='#,##0.00')
        rev_cell.alignment = Alignment(horizontal='right', vertical='center')

    # Total row
    total_row = len(daily_revenue) + 2
    total_label = ws.cell(row=total_row, column=1, value='Итого')
    total_label.font = Font(bold=True)
    total_label.border = _BORDER
    total_label.alignment = Alignment(horizontal='right', vertical='center')

    total_val = ws.cell(
        row=total_row, column=2,
        value=f'=SUM(B2:B{total_row - 1})',
    )
    total_val.font = Font(bold=True)
    total_val.border = _BORDER
    total_val.number_format = '#,##0.00'
    total_val.alignment = Alignment(horizontal='right', vertical='center')

    _set_col_width(ws, 1, 16)
    _set_col_width(ws, 2, 18)


def build_report_workbook(metrics, daily_revenue, days):
    wb = Workbook()
    _build_summary_sheet(wb, metrics)
    _build_daily_sheet(wb, daily_revenue, days)
    return wb
