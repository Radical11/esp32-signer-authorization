"""Status and reason codes. Must match firmware/lib/signer_core/src/sc_types.h."""

from enum import IntEnum

MAX_TX_BYTES = 1024


class Status(IntEnum):
    SIGNED = 0
    REJECTED_POLICY = 1
    MALFORMED = 2
    UNSUPPORTED = 3
    REJECTED_USER = 4
    ERROR = 5


class Reason(IntEnum):
    NONE = 0
    # MALFORMED
    EMPTY = 1
    TOO_LONG = 2
    BAD_ENVELOPE = 3
    TRUNCATED = 4
    NONCANONICAL_LENGTH = 5
    NONCANONICAL_SINGLE_BYTE = 6
    NOT_A_LIST = 7
    TRAILING_BYTES = 8
    FIELD_COUNT = 9
    EXPECTED_STRING = 10
    EXPECTED_LIST = 11
    NONCANONICAL_INT = 12
    INT_TOO_LARGE = 13
    BAD_ADDRESS_LENGTH = 14
    # UNSUPPORTED
    TX_TYPE = 20
    CONTRACT_CREATION = 21
    HAS_DATA = 22
    HAS_ACCESS_LIST = 23
    # REJECTED_POLICY
    CHAIN_ID = 30
    RECIPIENT = 31
    VALUE_EXCEEDS_MAX = 32
    FEE_EXCEEDS_MAX = 33
    # REJECTED_USER
    USER_DECLINED = 40
    USER_TIMEOUT = 41
    # ERROR
    SIGN_FAILED = 50


def status_of(reason: Reason) -> Status:
    r = int(reason)
    if r == 0:
        return Status.SIGNED
    if r < 20:
        return Status.MALFORMED
    if r < 30:
        return Status.UNSUPPORTED
    if r < 40:
        return Status.REJECTED_POLICY
    if r < 50:
        return Status.REJECTED_USER
    return Status.ERROR
