"""Lớp kết nối CSDL và quản lý transaction (dùng chung cho mọi DAO)."""
from contextlib import contextmanager

import psycopg2
import psycopg2.extras

import config


def ket_noi():
    return psycopg2.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        dbname=config.DB_NAME,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        connect_timeout=5,
        options="-c timezone=Asia/Ho_Chi_Minh",
    )


@contextmanager
def giao_dich():
    """Mở kết nối, tự COMMIT khi thành công, ROLLBACK khi có lỗi.

    Dùng:
        with giao_dich() as cur:
            cur.execute(...)
    Con trỏ trả về là RealDictCursor (mỗi dòng là dict).
    """
    conn = ket_noi()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
