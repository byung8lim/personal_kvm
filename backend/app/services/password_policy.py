"""Password policy validation shared by admin and guest password flows.

Four policies, defined in config.yaml and surfaced via the typed
:class:`app.core.limits.PasswordPolicy` enum:

- ``SIMPLE``: 길이만 검증
- ``ALPHANUM``: 길이 + 숫자 1자 이상 + 영문자(대소 무관) 1자 이상
- ``ALPHANUM_MIXCASE``: 길이 + 숫자 + 대문자 + 소문자 각 1자 이상
- ``COMPLEX``: 길이 + 숫자 + 대문자 + 소문자 + 특수문자 각 1자 이상

The length floor (:data:`PASSWORD_MIN_LENGTH_FLOOR` in app.core.limits) is the
caller's responsibility - typically clamped through ``effective_min_length``
before calling into this module.
"""
from __future__ import annotations

from typing import Union

from app.core.limits import PASSWORD_MIN_LENGTH_FLOOR, PasswordPolicy


def _length_hint(min_len: int, suffix: str = "") -> str:
    core = f"비밀번호는 최소 {min_len}자 이상"
    return f"{core}{suffix}이어야 합니다."


def policy_hint(policy: Union[PasswordPolicy, str], min_len: int) -> str:
    """Human-readable Korean hint describing the active policy."""
    policy_value = PasswordPolicy(policy) if not isinstance(policy, PasswordPolicy) else policy
    effective_min = max(min_len, PASSWORD_MIN_LENGTH_FLOOR)
    if policy_value is PasswordPolicy.SIMPLE:
        return _length_hint(effective_min)
    if policy_value is PasswordPolicy.ALPHANUM:
        return _length_hint(effective_min, "이고 숫자와 영문자를 포함해야 ")
    if policy_value is PasswordPolicy.ALPHANUM_MIXCASE:
        return _length_hint(effective_min, "이고 숫자, 대문자, 소문자를 포함해야 ")
    if policy_value is PasswordPolicy.COMPLEX:
        return _length_hint(effective_min, "이고 숫자, 대문자, 소문자, 특수문자를 포함해야 ")
    raise ValueError(f"지원하지 않는 비밀번호 정책입니다: {policy}")


def validate_password(
    password: str,
    policy: Union[PasswordPolicy, str],
    min_len: int,
    max_len: int,
) -> None:
    """Enforce the password policy, raising ValueError with a Korean message.

    ``min_len`` is clamped to :data:`PASSWORD_MIN_LENGTH_FLOOR` so a
    misconfigured low value in config.yaml cannot weaken the security floor.
    """
    if not isinstance(password, str) or not password:
        raise ValueError("비밀번호는 비어 있을 수 없습니다.")
    effective_min = max(min_len, PASSWORD_MIN_LENGTH_FLOOR)
    if max_len < effective_min:
        raise ValueError(
            "비밀번호 정책이 올바르지 않습니다: 최대 길이가 적용 최소 길이보다 작습니다."
        )
    if len(password) < effective_min:
        raise ValueError(f"비밀번호는 최소 {effective_min}자 이상이어야 합니다.")
    if len(password) > max_len:
        raise ValueError(f"비밀번호는 최대 {max_len}자까지 사용할 수 있습니다.")

    policy_value = PasswordPolicy(policy) if not isinstance(policy, PasswordPolicy) else policy

    has_digit = any(c.isdigit() for c in password)
    has_lower = any(c.islower() for c in password)
    has_upper = any(c.isupper() for c in password)
    has_alpha = has_lower or has_upper
    has_symbol = any((not c.isalnum()) and (not c.isspace()) for c in password)

    if policy_value is PasswordPolicy.SIMPLE:
        return
    if policy_value is PasswordPolicy.ALPHANUM:
        if not (has_digit and has_alpha):
            raise ValueError("비밀번호는 숫자와 영문자를 모두 포함해야 합니다.")
        return
    if policy_value is PasswordPolicy.ALPHANUM_MIXCASE:
        if not (has_digit and has_lower and has_upper):
            raise ValueError("비밀번호는 숫자, 대문자, 소문자를 모두 포함해야 합니다.")
        return
    if policy_value is PasswordPolicy.COMPLEX:
        if not (has_digit and has_lower and has_upper and has_symbol):
            raise ValueError(
                "비밀번호는 숫자, 대문자, 소문자, 특수문자를 모두 포함해야 합니다."
            )
        return

    raise ValueError(f"지원하지 않는 비밀번호 정책입니다: {policy}")
