from pathlib import Path

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QFileDialog, QLabel, QVBoxLayout, QWidget

from errors import LoiNghiepVu
from views.widgets import CenteredDialog


FILE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
              ".mp4": "video/mp4", ".webm": "video/webm"}


class SignaturePad(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(112)
        self.setAccessibleName("Vùng vẽ chữ ký người nhận xe")
        self.clear()

    def clear(self):
        self.image = QImage(640, 112, QImage.Format_RGB32)
        self.image.fill(Qt.white)
        self.last = None
        self.signed = False
        self.update()

    def point(self, event):
        pos = event.pos()
        pos.setX(round(pos.x() * self.image.width() / max(1, self.width())))
        return pos

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.last = self.point(event)

    def mouseMoveEvent(self, event):
        if self.last is not None and event.buttons() & Qt.LeftButton:
            point = self.point(event)
            painter = QPainter(self.image)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor("#153e54"), 3, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(self.last, point)
            painter.end()
            self.last = point
            self.signed = True
            self.update()

    def mouseReleaseEvent(self, event):
        self.last = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawImage(self.rect(), self.image)
        painter.setPen(QColor("#a8bdc8"))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def png(self):
        if not self.signed:
            return None
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        if not self.image.save(buffer, "PNG"):
            raise LoiNghiepVu("Không thể lưu ảnh chữ ký.")
        buffer.close()
        return bytes(data)


def load_evidence(paths):
    files = []
    if len(paths)>5:
        raise LoiNghiepVu("Chọn tối đa 5 tệp bằng chứng.")
    total = 0
    for path in map(Path, paths):
        mime = FILE_TYPES.get(path.suffix.lower())
        size = path.stat().st_size
        total += size
        if not mime or not 0<size<=30*1024*1024 or total>60*1024*1024:
            raise LoiNghiepVu("Tệp phải đúng định dạng, tối đa 30 MB mỗi tệp và 60 MB tổng.")
        with path.open("rb") as handle:
            content = handle.read(size + 1)
        if len(content) != size:
            raise LoiNghiepVu("Tệp đã thay đổi trong khi đọc. Hãy chọn lại.")
        files.append((path.name, mime, content))
    return files


def view_attachment(parent, item):
    content = bytes(item["noi_dung"])
    if item["dinh_dang"].startswith("image/"):
        image = QPixmap()
        if not image.loadFromData(content):
            raise LoiNghiepVu("Không đọc được ảnh đính kèm.")
        dialog = CenteredDialog(parent)
        dialog.setWindowTitle(item["ten_tep"])
        layout = QVBoxLayout(dialog)
        label = QLabel()
        label.setPixmap(image.scaled(680, 460, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        layout.addWidget(label)
        dialog.exec_()
        return
    path, _ = QFileDialog.getSaveFileName(parent, "Lưu video bằng chứng", item["ten_tep"],
                                          "Video (*.mp4 *.webm)")
    if path:
        Path(path).write_bytes(content)
