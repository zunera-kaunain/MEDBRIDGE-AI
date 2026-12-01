"""Short, speakable patient IDs: A01 ... A99, B01 ... Z99, then AA01 ...

The next ID is one past the highest number already in use for that doctor,
so deleting a patient can never cause an ID to be handed out twice.
"""

import re
import string

import database as db

_PER_LETTER = 99
_ID_RE = re.compile(r"^([A-Z]+)(\d{2})$")


def _encode(index: int) -> str:
    """index 0 -> A01, 98 -> A99, 99 -> B01, 2573 -> Z99, 2574 -> AA01."""
    block, number = divmod(index, _PER_LETTER)
    letters = ""
    block += 1  # 1-based so that block 1 = "A", 26 = "Z", 27 = "AA"
    while block > 0:
        block, rem = divmod(block - 1, 26)
        letters = string.ascii_uppercase[rem] + letters
    return f"{letters}{number + 1:02d}"


def _decode(short_id: str) -> int | None:
    m = _ID_RE.match(short_id or "")
    if not m:
        return None
    block = 0
    for ch in m.group(1):
        block = block * 26 + (ord(ch) - 64)
    return (block - 1) * _PER_LETTER + int(m.group(2)) - 1


async def next_short_id(doctor_id: str) -> str:
    cursor = db.patients().find({"doctor_id": doctor_id}, {"short_id": 1})
    highest = -1
    async for doc in cursor:
        idx = _decode(doc.get("short_id", ""))
        if idx is not None and idx > highest:
            highest = idx
    return _encode(highest + 1)