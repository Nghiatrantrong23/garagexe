import re


def matches_vehicle_plate(plate, query):
    if not query or not re.fullmatch(r"[0-9A-Za-z .\-]+", query) or not any(char.isdigit() for char in query):
        return False
    normalized = re.sub(r"[ .\-]+", "", query).upper()
    return normalized in re.sub(r"[ .\-]+", "", plate).upper()


def format_number(value, decimals=2):
    """Hiển thị số theo định dạng Việt Nam, ẩn phần lẻ bằng 0."""
    if isinstance(value, int):
        return f"{value:,}".replace(",", ".")
    whole, _, fraction = f"{value:,.{decimals}f}".partition(".")
    whole = whole.replace(",", ".")
    return f"{whole},{fraction}" if fraction.strip("0") else whole
