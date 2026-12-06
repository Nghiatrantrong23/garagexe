from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from PyQt5.QtCore import QDateTime, Qt
from PyQt5.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QMessageBox

from errors import LoiNghiepVu, XacNhanHenGan
from models.danh_muc import PRIORITIES
from models.nghiem_thu import CHECKLIST, OPTIONAL_CHECKLIST
from models.repair_detail import MAINTENANCE_CHECKS, default_delivery, invoice_vat, needs_maintenance_checks
from models.trang_thai import TrangThaiCongViec as CV
from views.repair_attachments import SignaturePad, load_evidence
from views.widgets import FormDialog, button, display


def handover_form(parent, ctrl, data):
    order = data["order"]
    signature = SignaturePad()
    form = FormDialog(parent, "Xác nhận giao xe", [
        ("recipient", "Họ tên người nhận xe", "text", True),
        ("odo", "ODO ra (km)", "int", True),
        ("months", "Chu kỳ nhắc bảo dưỡng", "months", True),
    ], lambda d: ctrl.handover(order["ma_psc"], d["recipient"], d["odo"], signature.png(), d["months"]),
        {"recipient": order["ho_ten"], "odo": order["so_odo"], "months": 6},
        {"months": [{"id": n, "label": f"{n} tháng hoặc 5.000 km"} for n in (3, 6)]})
    row = QHBoxLayout()
    row.addWidget(QLabel("Chữ ký người nhận xe"), 1)
    button("Xóa chữ ký", signature.clear, row)
    form.layout().insertLayout(1, row)
    form.layout().insertWidget(2, signature)
    return form


def inspection_form(parent, ctrl, data):
    checks = CHECKLIST + (MAINTENANCE_CHECKS if needs_maintenance_checks(data["services"]) else [])
    fields = [(key, label, "bool", True) for key, label in checks]
    fields.extend((key, label + " (nếu có)", "bool", False) for key, label in OPTIONAL_CHECKLIST)
    fields.append(("note", "Ghi chú nghiệm thu", "memo", False))
    paths = []
    form = FormDialog(parent, "Nghiệm thu kỹ thuật", fields,
        lambda d: ctrl.repair_action(data["order"]["ma_psc"], "finish", d, d["note"], load_evidence(paths)),
        {key: False for key, _ in checks + OPTIONAL_CHECKLIST})
    bar = QHBoxLayout()
    label = QLabel("Chưa chọn bằng chứng")
    label.setWordWrap(True)
    bar.addWidget(label, 1)

    def choose():
        selected, _ = QFileDialog.getOpenFileNames(form, "Chọn ảnh hoặc video xe", "",
            "Ảnh và video (*.png *.jpg *.jpeg *.webp *.mp4 *.webm)")
        if selected:
            if len(selected)>5:
                raise LoiNghiepVu("Chọn tối đa 5 tệp bằng chứng.")
            paths[:] = selected
            label.setText(f"Đã chọn {len(paths)} tệp · tối đa 30 MB mỗi tệp")

    def clear():
        paths.clear()
        label.setText("Chưa chọn bằng chứng")

    button("Đính kèm ảnh/video", choose, bar)
    button("Bỏ tệp đã chọn", clear, bar)
    form.layout().insertLayout(1, bar)
    return form


def stop_form(parent, ctrl, data):
    tax = ctrl.invoice_settings()["vat_mac_dinh"]
    fields = [("note", "Lý do dừng sửa", "memo", True)]
    charges = {}
    returns = {}
    values = {"customer": False, "return_confirm": False}
    for row in data["services"]:
        if not row["da_duyet"] or row["trang_thai_cong_viec"] == CV.CHO_THUC_HIEN:
            continue
        line = row["ma_ctdv"]
        key = f"cong_{line}"
        standard = row["gio_dinh_muc"]
        hours = standard * row["so_luong"] if standard is not None else None
        charges[key] = (line, row["thanh_tien"], hours)
        values[key] = hours if hours is not None else row["thanh_tien"]
        unit = f"giờ, tối đa {display(hours)}" if hours is not None else "đ, chưa có định mức"
        fields.append((key, f"{row['ten_dich_vu']} ({unit})", "work_hours" if hours is not None else "money", True))
    for row in data["used"]:
        line = row["ma_ctpt"]
        key = f"tra_{line}"
        returns[key] = row
        fields.append((key, f"Hoàn kho #{line} · {row['ten_phu_tung']} (còn {row['so_luong_thuc_dung']})",
                       "int", True))
    fields.extend([("customer", "Khách đã đồng ý dừng sửa", "bool", True),
                   ("return_confirm", "Vật tư chưa dùng sẽ được hoàn kho", "bool", True)])

    def labor(d):
        return {line: (d[key] * cap / hours).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if hours is not None else d[key] for key, (line, cap, hours) in charges.items()}

    form = FormDialog(parent, "Dừng sửa chữa và chốt chi phí", fields,
        lambda d: ctrl.stop_order(data["order"]["ma_psc"], d["note"], labor(d),
            {row["ma_ctpt"]: d[key] for key, row in returns.items()}, d["customer"] and d["return_confirm"]), values)
    preview = QLabel()
    preview.setObjectName("totalLabel")
    preview.setWordWrap(True)
    form.layout().insertWidget(form.layout().count()-1, preview)

    def refresh_preview():
        d = form.data()
        work = sum(labor(d).values(), Decimal(0))
        parts = sum((row["so_luong_thuc_dung"]-d[key])*row["don_gia_ban_thoi_diem"]
                    for key, row in returns.items())
        subtotal = work + parts
        vat = invoice_vat(subtotal, 0, tax)
        preview.setText(f"Công chốt {display(work)} đ + Phụ tùng thực dùng {display(parts)} đ + VAT {display(vat)} đ\n"
                        f"Tổng dự kiến khi dừng {display(subtotal+vat)} đ · theo VAT mặc định, chưa giảm giá")

    for key, (_, cap, hours) in charges.items():
        form.inputs[key].setMaximum(float(cap if hours is None else hours))
        form.inputs[key].valueChanged.connect(refresh_preview)
    for key, row in returns.items():
        form.inputs[key].setMaximum(row["so_luong_thuc_dung"])
        form.inputs[key].valueChanged.connect(refresh_preview)
    refresh_preview()
    return form


def schedule_form(parent, ctrl, data):
    row = data["order"]
    now = ctrl.repair_clock()
    existing = row["hen_hieu_luc"]

    def save(d):
        due = d["due"] if d["enabled"] else None
        try:
            ctrl.set_handover_schedule(row["ma_psc"], due, d["priority"])
        except XacNhanHenGan as exc:
            if QMessageBox.question(form, "Xác nhận hẹn giao", str(exc),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                raise LoiNghiepVu("Hãy chọn giờ khác hoặc xác nhận để lưu.")
            ctrl.set_handover_schedule(row["ma_psc"], due, d["priority"], confirmed=True)

    form = FormDialog(parent, "Hẹn giao xe", [
        ("enabled", "Có thời điểm hẹn giao", "bool", False),
        ("due", "Ngày và giờ hẹn giao (giờ ghi sổ)", "datetime", False),
        ("priority", "Mức ưu tiên", "priority", True)], save,
        {"enabled": True, "due": existing if existing and existing >= now else default_delivery(now),
         "priority": row["muc_uu_tien"]},
        {"priority": [{"id": k, "label": label} for k, label in PRIORITIES.items()]})
    form.inputs["due"].setMinimumDateTime(QDateTime(now))
    return form


def waiting_form(parent, ctrl, data):
    approved = {}
    for row in data["parts"]:
        if row["da_duyet"]:
            part = row["ma_phu_tung"]
            previous = approved.get(part, (row, 0))[1]
            approved[part] = row, previous+row["so_luong_du_kien"]
    candidates = [(part, row, qty-row["da_xuat"]-row["so_luong_ton"])
                  for part, (row, qty) in approved.items() if qty-row["da_xuat"]>row["so_luong_ton"]]
    if not candidates:
        raise LoiNghiepVu("Chưa có phụ tùng thiếu trong báo giá đã duyệt.")
    fields = [(str(part), f"{row['ten_phu_tung']} · thiếu {missing}", "bool", False)
              for part, row, missing in candidates]
    fields.append(("eta", "Dự kiến hàng về (giờ ghi sổ)", "datetime", True))
    return FormDialog(parent, "Chờ phụ tùng", fields, lambda d: ctrl.wait_for_parts(data["order"]["ma_psc"],
        [part for part, _, _ in candidates if d[str(part)]], d["eta"]),
        {"eta": default_delivery(ctrl.repair_clock() + timedelta(days=1)),
         **{str(part): True for part, _, _ in candidates}})
