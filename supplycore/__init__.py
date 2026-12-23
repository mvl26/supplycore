__version__ = "0.1.0"

try:  # Frappe v16: áp permission_query_conditions của bảng con (xem utils/v16_compat.py)
    from supplycore.utils.v16_compat import install as _v16_install

    _v16_install()
except ImportError:  # môi trường build không có frappe
    pass
