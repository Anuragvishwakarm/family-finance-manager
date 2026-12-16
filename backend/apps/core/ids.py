"""
Time-ordered UUIDs (UUIDv7) for primary keys (design part 5.1).

Why: IDs cannot be guessed (no /expenses/1, /expenses/2), and because they
start with a timestamp, new rows are added at the end of the index, which keeps
PostgreSQL fast.
"""

import os
import time
import uuid


def uuid7() -> uuid.UUID:
    """Return a new UUID version 7 (RFC 9562)."""
    if hasattr(uuid, "uuid7"):  # Python 3.14+ ships it in the standard library
        return uuid.uuid7()
    unix_ms = time.time_ns() // 1_000_000
    value = (unix_ms & ((1 << 48) - 1)) << 80  # 48-bit millisecond timestamp
    value |= int.from_bytes(os.urandom(10), "big")  # 80 random bits
    value = (value & ~(0xF << 76)) | (0x7 << 76)  # version 7
    value = (value & ~(0x3 << 62)) | (0x2 << 62)  # RFC 4122 variant
    return uuid.UUID(int=value)
