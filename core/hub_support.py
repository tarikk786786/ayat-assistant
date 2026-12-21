"""Display-only sanitization. Never use a UI diagnostic as a credential store."""
from __future__ import annotations
import re
from typing import Any

_SECRET = re.compile(r"(?:^|_)(?:token|secret|password|api_key|credential|pairing_pin|auto_login_url|authorization)(?:$|_)", re.I)
_URL_SECRET = re.compile(r"([?&](?:key|token|secret|password|api_key|access_token)=)[^&\s]+", re.I)


def redact_diagnostics(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: ("[hidden]" if _SECRET.search(str(key)) and not isinstance(item, (bool, int, type(None)))
                  else redact_diagnostics(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_diagnostics(item) for item in value]
    if isinstance(value, str):
        return _URL_SECRET.sub(r"\1[hidden]", value)
    return value
