"""Reference classifier (test oracle).

A separate Python implementation of the rules in docs/04-transaction-format.md
and docs/05-policy.md. It is used to compute the expected outcome of every test
case under every configuration (docs/00-overview.md, "Models"), and the device
must agree with it case by case.
"""

from __future__ import annotations

from dataclasses import dataclass

from .codes import MAX_TX_BYTES, Reason, Status, status_of
from .config import Policy


@dataclass(frozen=True)
class Config:
    """One experimental configuration, as selected by SIGNER_MODEL / FEE_CAP in firmware."""

    name: str
    model: int  # -1 raw control, 0, 1 (2 is added for Review 2)
    fee_cap: bool = False
    description: str = ""

    @property
    def parses(self) -> bool:
        return self.model >= 0

    @property
    def applies_policy(self) -> bool:
        return self.model >= 1


CONFIGS: dict[str, Config] = {c.name: c for c in (
    Config("raw", -1, description="control: signs any non-empty input up to 1024 bytes"),
    Config("m0", 0, description="Model 0: native-transfer format and scope checks, then sign"),
    Config("m1_nofee", 1, description="Model 1, fee cap disabled: chain, recipients, max value"),
)}
DEFAULT_CONFIG = "m1_nofee"
# Config names used by runs made with firmware 0.1.x (before the model split).
LEGACY_CONFIG = {"signonly": "raw", "policy": "m1_nofee"}

N_FIELDS = 9
F_TO, F_DATA, F_ACL = 5, 7, 8
INT_FIELDS = (0, 1, 2, 3, 4, 6)


class RLPError(Exception):
    def __init__(self, reason: Reason):
        super().__init__(reason.name)
        self.reason = reason


@dataclass
class Item:
    payload: bytes
    is_list: bool


def decode_item(buf: bytes, pos: int, end: int) -> tuple[Item, int]:
    """Decodes one canonical RLP item at buf[pos:end]; returns (item, next_pos)."""
    avail = end - pos
    if avail <= 0:
        raise RLPError(Reason.TRUNCATED)
    b = buf[pos]
    if b < 0x80:
        return Item(bytes([b]), False), pos + 1

    is_list = b >= 0xC0
    base = 0xC0 if is_list else 0x80
    if b - base <= 55:  # short form
        length = b - base
        if 1 + length > avail:
            raise RLPError(Reason.TRUNCATED)
        if not is_list and length == 1 and buf[pos + 1] < 0x80:
            raise RLPError(Reason.NONCANONICAL_SINGLE_BYTE)
        start = pos + 1
    else:  # long form
        ll = b - base - 55
        if 1 + ll > avail:
            raise RLPError(Reason.TRUNCATED)
        if buf[pos + 1] == 0:
            raise RLPError(Reason.NONCANONICAL_LENGTH)
        length = int.from_bytes(buf[pos + 1 : pos + 1 + ll], "big")
        if length < 56:
            raise RLPError(Reason.NONCANONICAL_LENGTH)
        if length > avail - 1 - ll:
            raise RLPError(Reason.TRUNCATED)
        start = pos + 1 + ll
    return Item(buf[start : start + length], is_list), start + length


def parse_reason(raw: bytes) -> tuple[Reason, list[Item] | None]:
    """Structure + scope classification. Returns (reason, items-if-in-scope)."""
    if len(raw) == 0:
        return Reason.EMPTY, None
    if len(raw) > MAX_TX_BYTES:
        return Reason.TOO_LONG, None
    t = raw[0]
    if t >= 0xC0:
        return Reason.TX_TYPE, None
    if t >= 0x80:
        return Reason.BAD_ENVELOPE, None
    if t != 0x02:
        return Reason.TX_TYPE, None

    try:
        outer, nxt = decode_item(raw, 1, len(raw))
        if not outer.is_list:
            return Reason.NOT_A_LIST, None
        if nxt != len(raw):
            return Reason.TRAILING_BYTES, None
        items: list[Item] = []
        pos, end = 0, len(outer.payload)
        while pos < end:
            if len(items) == N_FIELDS:
                return Reason.FIELD_COUNT, None
            it, pos = decode_item(outer.payload, pos, end)
            items.append(it)
    except RLPError as e:
        return e.reason, None
    if len(items) != N_FIELDS:
        return Reason.FIELD_COUNT, None

    for i, it in enumerate(items):
        if i == F_TO:
            if it.is_list:
                return Reason.EXPECTED_STRING, None
            if len(it.payload) not in (0, 20):
                return Reason.BAD_ADDRESS_LENGTH, None
        elif i == F_DATA:
            if it.is_list:
                return Reason.EXPECTED_STRING, None
        elif i == F_ACL:
            if not it.is_list:
                return Reason.EXPECTED_LIST, None
        else:
            if it.is_list:
                return Reason.EXPECTED_STRING, None
            if len(it.payload) > 0 and it.payload[0] == 0:
                return Reason.NONCANONICAL_INT, None
            if len(it.payload) > 32:
                return Reason.INT_TOO_LARGE, None

    if len(items[F_TO].payload) == 0:
        return Reason.CONTRACT_CREATION, None
    if len(items[F_DATA].payload) != 0:
        return Reason.HAS_DATA, None
    if len(items[F_ACL].payload) != 0:
        return Reason.HAS_ACCESS_LIST, None
    return Reason.NONE, items


def policy_reason(items: list[Item], pol: Policy, fee_cap: bool = False) -> Reason:
    as_int = lambda i: int.from_bytes(items[i].payload, "big")  # noqa: E731
    if as_int(0) != pol.chain_id:
        return Reason.CHAIN_ID
    if items[F_TO].payload not in pol.allowlist:
        return Reason.RECIPIENT
    if as_int(6) > pol.max_value_wei:
        return Reason.VALUE_EXCEEDS_MAX
    if fee_cap and as_int(3) * as_int(4) > pol.max_fee_wei:
        return Reason.FEE_EXCEEDS_MAX
    return Reason.NONE


def classify(raw: bytes, pol: Policy, config: str = DEFAULT_CONFIG) -> tuple[Status, Reason]:
    """Expected device decision for `raw` under the named configuration (see CONFIGS)."""
    cfg = CONFIGS[LEGACY_CONFIG.get(config, config)]
    if not cfg.parses:  # raw-signing control
        if len(raw) == 0:
            r = Reason.EMPTY
        elif len(raw) > MAX_TX_BYTES:
            r = Reason.TOO_LONG
        else:
            r = Reason.NONE
        return status_of(r), r

    r, items = parse_reason(raw)
    if r == Reason.NONE and cfg.applies_policy:
        if cfg.fee_cap and pol.max_fee_wei is None:
            raise ValueError(f"{cfg.name} needs max_fee_wei in config/policy.json")
        r = policy_reason(items, pol, cfg.fee_cap)
    return status_of(r), r
