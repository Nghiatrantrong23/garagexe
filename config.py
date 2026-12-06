"""Cấu hình kết nối CSDL. Đọc từ biến môi trường, có giá trị mặc định để chạy local."""
import os
from pathlib import Path


# Cấu hình local không đưa vào mã nguồn; biến môi trường luôn được ưu tiên.
_env_file = Path(__file__).with_name(".env")
if _env_file.is_file():
    for _line in _env_file.read_text(encoding="utf-8-sig").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _key, _value = _line.split("=", 1)
        _key, _value = _key.strip(), _value.strip()
        if _key.startswith(("GARAGE_DB_", "GARAGE_ODO_", "GARAGE_BOOKING_")):
            if len(_value) > 1 and _value[0] == _value[-1] and _value[0] in ("'", '"'):
                _value = _value[1:-1]
            os.environ.setdefault(_key, _value)

DB_HOST = os.getenv("GARAGE_DB_HOST", "localhost")
DB_PORT = int(os.getenv("GARAGE_DB_PORT", "5432"))
DB_NAME = os.getenv("GARAGE_DB_NAME", "garage")
DB_USER = os.getenv("GARAGE_DB_USER", "postgres")
DB_PASSWORD = os.getenv("GARAGE_DB_PASSWORD", "postgres")
ODO_WARNING_KM = int(os.getenv("GARAGE_ODO_WARNING_KM", "400000"))
ODO_MAX_KM = int(os.getenv("GARAGE_ODO_MAX_KM", "1000000"))
BOOKING_SLOT_CAPACITY = max(1, int(os.getenv("GARAGE_BOOKING_SLOT_CAPACITY", "3")))
