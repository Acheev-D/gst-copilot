"""GSTIN structure, state code and checksum validation. Pure algorithm, no lookups."""
import re
from typing import Optional

CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
VALID_STATE_CODES = set(range(1, 39)) | {97, 99}


def checksum_char(first14: str) -> str:
    """Mod-36 checksum over the first 14 characters (weights alternate 1, 2)."""
    total = 0
    for i, ch in enumerate(first14):
        product = CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return CHARS[(36 - total % 36) % 36]


def state_code(gstin: str) -> Optional[str]:
    g = (gstin or "").strip().upper()
    if len(g) >= 2 and g[:2].isdigit() and int(g[:2]) in VALID_STATE_CODES:
        return g[:2]
    return None


def validate_gstin(gstin: str) -> list[str]:
    """Return a list of problems; an empty list means the GSTIN is structurally valid."""
    g = (gstin or "").strip().upper()
    problems: list[str] = []
    if len(g) != 15:
        return [f"length is {len(g)}, expected 15"]
    if any(ch not in CHARS for ch in g):
        return ["contains characters outside 0-9 and A-Z"]
    if state_code(g) is None:
        problems.append(f"state code {g[:2]} is not valid")
    if not PAN_RE.match(g[2:12]):
        problems.append("characters 3-12 do not form a valid PAN pattern")
    if g[12] == "0":
        problems.append("entity number (13th character) cannot be 0")
    if g[13] != "Z":
        problems.append("14th character must be Z")
    if checksum_char(g[:14]) != g[14]:
        problems.append(f"checksum character should be {checksum_char(g[:14])}, found {g[14]}")
    return problems


def make_gstin(state: str, pan: str, entity: str = "1") -> str:
    """Build a structurally valid GSTIN (used for synthetic test data only)."""
    first14 = f"{state}{pan}{entity}Z"
    return first14 + checksum_char(first14)
