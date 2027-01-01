# local_credentials.py
"""Windows DPAPI(crypt32.dll)를 사용해 옥션 계정 비밀번호를 로컬 PC에만 암호화 저장합니다."""

import ctypes
from ctypes import wintypes
import json
import logging
import os


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _get_store_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    store_dir = os.path.join(base, "AuctionManager")
    os.makedirs(store_dir, exist_ok=True)
    return os.path.join(store_dir, "credentials.dat")


def _dpapi_encrypt(plaintext_bytes: bytes) -> bytes:
    if os.name != "nt":
        return plaintext_bytes
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(plaintext_bytes, len(plaintext_bytes))
    blob_in = _DATA_BLOB(len(plaintext_bytes), buf)
    blob_out = _DATA_BLOB()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x01
    if not crypt32.CryptProtectData(
        ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_decrypt(ciphertext_bytes: bytes) -> bytes:
    if os.name != "nt":
        return ciphertext_bytes
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(ciphertext_bytes, len(ciphertext_bytes))
    blob_in = _DATA_BLOB(len(ciphertext_bytes), buf)
    blob_out = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def load_all_passwords(store_path: str | None = None) -> dict:
    """로컬 DPAPI 저장소에서 모든 {auction_id: password} 딕셔너리를 복호화해 반환합니다."""
    path = store_path or _get_store_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "rb") as f:
            raw = f.read()
        if not raw:
            return {}
        plain = _dpapi_decrypt(raw).decode("utf-8")
        data = json.loads(plain)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        logging.error(f"로컬 비밀번호 저장소 읽기 오류: {e}")
        return {}


def _save_all_passwords(data: dict, store_path: str | None = None) -> bool:
    path = store_path or _get_store_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        encrypted = _dpapi_encrypt(payload)
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "wb") as f:
            f.write(encrypted)
        os.replace(tmp_path, path)
        return True
    except Exception as e:
        logging.error(f"로컬 비밀번호 저장소 쓰기 오류: {e}")
        return False


def get_password(auction_id: str, store_path: str | None = None) -> str:
    if not auction_id:
        return ""
    return load_all_passwords(store_path).get(auction_id, "")


def set_password(auction_id: str, password: str, store_path: str | None = None) -> bool:
    if not auction_id:
        return False
    data = load_all_passwords(store_path)
    if password:
        data[auction_id] = password
    else:
        data.pop(auction_id, None)
    return _save_all_passwords(data, store_path)


def delete_password(auction_id: str, store_path: str | None = None) -> bool:
    if not auction_id:
        return False
    data = load_all_passwords(store_path)
    if auction_id in data:
        data.pop(auction_id, None)
        return _save_all_passwords(data, store_path)
    return True


def migrate_from_db_accounts(accounts: list, store_path: str | None = None) -> list:
    """기존 DB 레코드에 남아있던 평문 비밀번호를 로컬 DPAPI로 이관하고, 이관된 auction_id 목록을 반환합니다."""
    if not accounts:
        return []
    data = load_all_passwords(store_path)
    migrated_ids = []
    changed = False
    for acc in accounts:
        aid = acc.get("auction_id")
        pw = acc.get("auction_password")
        if aid and pw:
            if not data.get(aid):
                data[aid] = pw
                changed = True
            migrated_ids.append(aid)
    if changed and not _save_all_passwords(data, store_path):
        return []
    return migrated_ids
