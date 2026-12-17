"""Only the reviewed acdb083 to production-concurrency implementation transition."""
from hashlib import sha256
import json

from src.evaluation.step17_smoke import require
from src.evaluation.step17_smoke.__main__ import SETTINGS
from .store import pack

WORKERS = (4, 8, 12, 16)
PREDECESSOR = "acdb0838a7a96c792393deba2f696b845d889c19"


def check_binding(original: bytes, current: dict) -> None:
    """Compare the complete canonical binding, permitting exactly one pinned code transition."""
    if original == pack(current):
        return
    pins = json.loads(SETTINGS.with_name("production-concurrency.json").read_bytes())
    require(
        sha256(pack(pins[PREDECESSOR])).hexdigest()
        == "9dcb50af5ead8681d3f062895e303c51b4fd8ed3b368011a48bfc07b3884d0aa",
        "restart_drift",
    )
    runtime = current["runtime"]
    require(runtime["implementation"] == pins["successor"], "restart_drift")
    previous = dict(runtime, implementation=pins[PREDECESSOR])
    require(original == pack(dict(current, runtime=previous)), "restart_drift")
