"""Application limits loaded from config.yaml.

All VM instance size bounds and the password policy live in config.yaml under
``instance:`` and ``user_password:``.  This module validates those blocks at
startup and exposes the typed :class:`ApplicationLimits` object to the rest of
the application.

A violation of the config invariants (e.g. ``vcore_min > vcore_max`` or an
unknown password policy) raises :class:`ConfigValidationError`; callers surface
it as a service-start failure so misconfiguration never silently applies
degraded limits.
"""
from __future__ import annotations

import logging
from enum import Enum
from typing import Any, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.runtime_config import runtime_config


logger = logging.getLogger(__name__)

PASSWORD_MIN_LENGTH_FLOOR = 8


class PasswordPolicy(str, Enum):
    SIMPLE = "SIMPLE"
    ALPHANUM = "ALPHANUM"
    ALPHANUM_MIXCASE = "ALPHANUM_MIXCASE"
    COMPLEX = "COMPLEX"


class ConfigValidationError(RuntimeError):
    """Raised when config.yaml limits fail invariant checks at startup."""


class InstanceLimits(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    vcore_min: int = Field(default=1, ge=1)
    vcore_max: int = Field(default=10, ge=1)
    memory_gb_min: int = Field(default=1, ge=1)
    memory_gb_max: int = Field(default=32, ge=1)
    root_disk_gb_min: int = Field(default=30, ge=1)
    root_disk_gb_max: int = Field(default=100, ge=1)
    extra_disk_gb_min: int = Field(default=30, ge=1)
    extra_disk_gb_max: int = Field(default=200, ge=1)

    @model_validator(mode="after")
    def validate_min_le_max(self) -> "InstanceLimits":
        pairs = (
            ("vcore", self.vcore_min, self.vcore_max),
            ("memory_gb", self.memory_gb_min, self.memory_gb_max),
            ("root_disk_gb", self.root_disk_gb_min, self.root_disk_gb_max),
            ("extra_disk_gb", self.extra_disk_gb_min, self.extra_disk_gb_max),
        )
        for name, lo, hi in pairs:
            if lo > hi:
                raise ValueError(
                    f"instance.{name}_min({lo})는 instance.{name}_max({hi}) 이하여야 합니다."
                )
        return self


class UserPasswordLimits(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    min_length: int = Field(default=8, ge=1)
    max_length: int = Field(default=12, ge=1)
    policy: PasswordPolicy = PasswordPolicy.SIMPLE

    @model_validator(mode="after")
    def validate_lengths(self) -> "UserPasswordLimits":
        if self.min_length > self.max_length:
            raise ValueError(
                f"user_password.min_length({self.min_length})는 "
                f"user_password.max_length({self.max_length}) 이하여야 합니다."
            )
        return self

    @property
    def effective_min_length(self) -> int:
        """Applied minimum length - never below PASSWORD_MIN_LENGTH_FLOOR.

        A misconfigured ``min_length`` < 8 cannot weaken the security floor.
        """
        return max(self.min_length, PASSWORD_MIN_LENGTH_FLOOR)


class ApplicationLimits(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    instance: InstanceLimits = Field(default_factory=InstanceLimits)
    user_password: UserPasswordLimits = Field(default_factory=UserPasswordLimits)


_cached_limits: Optional[ApplicationLimits] = None


def _warn_missing(section: str, document: Mapping[str, Any]) -> None:
    if section not in document:
        logger.warning(
            "config.yaml에 %s 섹션이 없어 기본값을 적용합니다.", section
        )


def load_limits(document: Optional[Mapping[str, Any]] = None) -> ApplicationLimits:
    """Parse and validate the limit blocks from config.yaml.

    ``document`` is intended for tests; production callers let runtime_config()
    resolve the path.  A ValidationError is normalized to
    :class:`ConfigValidationError` so startup can surface one clear message.
    """
    if document is None:
        document = runtime_config()
    _warn_missing("instance", document)
    _warn_missing("user_password", document)
    try:
        return ApplicationLimits(
            instance=document.get("instance") or {},
            user_password=document.get("user_password") or {},
        )
    except ValidationError as exc:
        raise ConfigValidationError(
            "config.yaml의 instance/user_password 설정이 유효하지 않습니다: " + str(exc)
        ) from exc


def get_limits() -> ApplicationLimits:
    """Return the process-wide cached limits (lazy-loaded on first use)."""
    global _cached_limits
    if _cached_limits is None:
        _cached_limits = load_limits()
    return _cached_limits


def set_limits(limits: ApplicationLimits) -> None:
    """Override the cached limits.  Intended for tests."""
    global _cached_limits
    _cached_limits = limits


def reset_limits() -> None:
    """Drop the cached limits.  Intended for tests."""
    global _cached_limits
    _cached_limits = None
