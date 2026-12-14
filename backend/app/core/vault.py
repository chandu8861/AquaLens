import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .config import PROJECT_DIR, settings


def _env_path() -> Path:
    return PROJECT_DIR / ".env"


def get_master_key() -> str:
    key = (settings.aqualens_master_key or os.environ.get("AQUALENS_MASTER_KEY") or "").strip()
    if key:
        return key
    env_file = _env_path()
    key = Fernet.generate_key().decode()
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
        out_lines = []
        replaced = False
        for line in lines:
            if line.startswith("AQUALENS_MASTER_KEY="):
                out_lines.append(f"AQUALENS_MASTER_KEY={key}")
                replaced = True
            else:
                out_lines.append(line)
        if not replaced:
            out_lines.append(f"AQUALENS_MASTER_KEY={key}")
        env_file.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
        settings.aqualens_master_key = key
    except Exception:
        os.environ["AQUALENS_MASTER_KEY"] = key
        settings.aqualens_master_key = key
    return key


_fernet: Fernet | None = None


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        _fernet = Fernet(get_master_key().encode())
    return _fernet


def encrypt_secret(plaintext: str) -> str:
    return _get_fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _get_fernet().decrypt(ciphertext.encode()).decode()
    except (InvalidToken, Exception):
        return ""


def mask_key(plaintext: str) -> str:
    p = (plaintext or "").strip()
    if len(p) <= 8:
        return "••••••" + (p[-4:] if len(p) >= 4 else "")
    prefix = p[:8] if p.startswith(("sk-or-", "nvapi-")) else p[:4]
    return f"{prefix}••••••{p[-4:]}"
