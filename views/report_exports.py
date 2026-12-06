from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from html import escape
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from PyQt5.QtCore import QMarginsF, Qt
from PyQt5.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PyQt5.QtPrintSupport import QPrinter, QPrintPreviewDialog

from errors import LoiNghiepVu
from views.report_charts import money
from views.widgets import center_dialog, display


@contextmanager
def output_file(path):
    target = Path(path)
    temporary = None
    try:
        with NamedTemporaryFile(dir=target.parent, suffix=target.suffix, delete=False) as handle:
            temporary = Path(handle.name)
        yield temporary
        if not temporary.stat().st_size:
            raise LoiNghiepVu("Tệp xuất trống. Vui lòng thử lại.")
        os.replace(temporary, target)
    except OSError as exc:
        raise LoiNghiepVu("Không lưu được báo cáo. Kiểm tra quyền thư mục và đóng tệp nếu đang mở.") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def export_xlsx(path, title, scope, columns, rows, money_keys, footer):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise LoiNghiepVu("Cần cài thư viện openpyxl theo requirements.txt để xuất Excel.") from exc

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Báo cáo"
    sheet.append([title])
    sheet["A1"].font = Font(bold=True, size=15, color="133847")
    sheet.append([scope])
    sheet.append([label for _, label in columns])
    for cell in sheet[3]:
        cell.fill = PatternFill("solid", fgColor="DCEEEF")
        cell.font = Font(bold=True, color="133847")
        cell.alignment = Alignment(wrap_text=True)
    for index, (key, label) in enumerate(columns, start=1):
        width = 22 if key in money_keys else min(46, max(16, len(label) + 5))
        sheet.column_dimensions[get_column_letter(index)].width = width
    for row_index, row in enumerate(rows, start=4):
        for index, (key, _) in enumerate(columns, start=1):
            value = row.get(key)
            cell = sheet.cell(row_index, index, value)
            if isinstance(value, str):
                # Dữ liệu do người dùng nhập luôn là chữ, kể cả khi bắt đầu bằng dấu '='.
                cell.data_type = "s"
            elif isinstance(value, datetime):
                cell.number_format = "dd/mm/yyyy hh:mm"
            elif isinstance(value, date):
                cell.number_format = "dd/mm/yyyy"
            elif value is not None and key in money_keys:
                cell.number_format = '#,##0" đ"' if value == int(value) else '#,##0.00" đ"'
            elif isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
                if not key.startswith("ma_") and key != "nam_san_xuat":
                    cell.number_format = '#,##0' if value == int(value) else '#,##0.00'
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = f"A3:{get_column_letter(len(columns))}{3 + len(rows)}"
    if footer:
        sheet.append([footer])
        sheet.cell(sheet.max_row, 1).font = Font(bold=True)
    with output_file(path) as temporary:
        workbook.save(temporary)


def document_for(title, scope, columns, rows, money_keys, footer, empty):
    header = "".join(f"<th>{escape(label)}</th>" for _, label in columns)
    entries = []
    for row in rows:
        cells = []
        for key, _ in columns:
            numeric = key in money_keys or isinstance(row.get(key), (int, float))
            value = money(row.get(key)) if key in money_keys else display(row.get(key), key)
            align = ' align="right"' if numeric else ""
            cells.append(f"<td{align}>{escape(value)}</td>")
        entries.append("<tr>" + "".join(cells) + "</tr>")
    body = (f"<table width='100%' cellspacing='0' cellpadding='5' border='1'>"
            f"<thead><tr>{header}</tr></thead>{''.join(entries)}</table>") if rows else f"<p>{escape(empty)}</p>"
    document = QTextDocument()
    document.setHtml(f"""<html><head><style>
        body {{font-family:'Segoe UI'; font-size:9pt; color:#253b49;}}
        h1 {{font-size:17pt; color:#133847;}}
        th {{background:#e0eef0;}}
        </style></head><body><h1>{escape(title)}</h1><p>{escape(scope)}</p>
        {body}<p><b>{escape(footer)}</b></p></body></html>""")
    return document


def report_printer(title):
    printer = QPrinter(QPrinter.HighResolution)
    printer.setDocName(title)
    printer.setPageSize(QPrinter.A4)
    printer.setOrientation(QPrinter.Landscape)
    printer.setPageMargins(11, 11, 11, 11, QPrinter.Millimeter)
    return printer


def export_pdf(path, title, document):
    with output_file(path) as temporary:
        writer = QPdfWriter(str(temporary))
        writer.setTitle(title)
        writer.setResolution(144)
        writer.setPageSize(QPageSize(QPageSize.A4))
        writer.setPageOrientation(QPageLayout.Landscape)
        writer.setPageMargins(QMarginsF(11, 11, 11, 11), QPageLayout.Millimeter)
        document.print_(writer)
        del writer


def preview_report(parent, title, document):
    printer = report_printer(title)
    preview = QPrintPreviewDialog(printer, parent)
    preview.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
    preview.setWindowTitle(title)
    preview.resize(1000, 760)
    preview.paintRequested.connect(document.print_)
    center_dialog(preview)
    preview.exec_()
