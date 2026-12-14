import re

_SECRET_RE = re.compile(r"(sk-or-[A-Za-z0-9_\-]{6,}|nvapi-[A-Za-z0-9_\-]{6,}|Bearer\s+\S+)")


def redact(text: str) -> str:
    return _SECRET_RE.sub("••••••", text or "")


class SecretRedactionFilter:
    def filter(self, record) -> bool:
        try:
            record.msg = redact(str(record.msg))
            if record.args:
                record.args = tuple(redact(str(a)) if isinstance(a, str) else a for a in record.args)
        except Exception:
            pass
        return True
