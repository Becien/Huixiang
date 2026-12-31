import unicodedata
from pathlib import Path
from runtime_source_bootstrap import load_product_source
ROOT=Path(__file__).resolve().parent
common=load_product_source("face53_common",ROOT/"face53/common.py")
def safe_name(n):
    # Use normalized human-readable names without path separators, control
    # characters or Windows reserved device aliases. No silent rename.
    if (not isinstance(n,str) or not 1<=len(n)<=72 or len(n.encode("utf-8"))>200
        or unicodedata.normalize("NFC",n)!=n
        or not all(ch in "_-" or unicodedata.category(ch)[0] in ("L","N") for ch in n)
        or n.upper() in {"CON","PRN","AUX","NUL",*[f"COM{i}" for i in range(1,10)],*[f"LPT{i}" for i in range(1,10)]}):
        raise ValueError("名称限1–72字的规范文字/数字/下划线/连字符；禁止路径、设备保留名和控制字符。")
    return n
