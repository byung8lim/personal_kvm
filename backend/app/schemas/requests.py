from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator

from app.core.limits import get_limits
from app.services.password_policy import validate_password


# Field(ge=/le=) are deliberately absent on size fields: effective bounds come
# from config.yaml at request-validation time (through app.core.limits) so
# redeploying with new limits does not require a code change here. Safety
# floors still apply inside validate_password() and in the model validators.


class LoginReq(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)

class ChangePasswordReq(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def validate_password_policy(self):
        limits = get_limits().user_password
        validate_password(
            self.new_password,
            limits.policy,
            limits.min_length,
            limits.max_length,
        )
        return self

class SharedVolumeMountReq(BaseModel):
    volume_id: int = Field(gt=0)
    mount_path: str = Field(min_length=2, max_length=200, pattern=r"^/[A-Za-z0-9/_-]+$")

    @model_validator(mode="after")
    def validate_mount_path(self):
        from pathlib import PurePosixPath
        normalized = PurePosixPath(self.mount_path)
        if ".." in self.mount_path.split("/") or str(normalized) in ("/", "/etc", "/proc", "/sys", "/dev", "/root"):
            raise ValueError("공유볼륨 마운트 경로는 안전한 전용 절대경로여야 합니다.")
        return self


class CreateInstanceReq(BaseModel):
    name: str = Field(min_length=1, max_length=63, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
    hostname: Optional[str] = Field(default=None, max_length=63, pattern=r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$")
    os_image_id: int = Field(gt=0)
    guest_username: str = Field(default="kvmadmin", min_length=1, max_length=32, pattern=r"^[a-z_][a-z0-9_-]*$")
    guest_password: str = Field(min_length=1, max_length=128)
    vcores: int = Field(default=2, ge=1)
    memory_gb: int = Field(default=4, ge=1)
    root_disk_gb: int = Field(default=30, ge=1)
    extra_disk_gb: int = Field(default=0, ge=0)
    public_net_type: Optional[Literal["BRIDGED", "NAT"]] = "NAT"
    internal_network: bool = True
    management_network: bool = False
    shared_volumes: list[SharedVolumeMountReq] = Field(default_factory=list, max_length=8)

    @property
    def effective_hostname(self) -> str:
        return self.hostname or self.name

    @model_validator(mode="after")
    def validate_sizes_and_credentials(self):
        limits = get_limits()
        inst = limits.instance

        def ensure_range(label: str, value: int, lo: int, hi: int) -> None:
            if not lo <= value <= hi:
                raise ValueError(f"{label}은(는) {lo}~{hi} 범위여야 합니다.")

        ensure_range("VCore", self.vcores, inst.vcore_min, inst.vcore_max)
        ensure_range("메모리(GB)", self.memory_gb, inst.memory_gb_min, inst.memory_gb_max)
        ensure_range("루트 디스크(GB)", self.root_disk_gb, inst.root_disk_gb_min, inst.root_disk_gb_max)
        if self.extra_disk_gb != 0:
            # 0 remains the "no extra disk" special case; any positive value is
            # bounded by [extra_disk_gb_min, extra_disk_gb_max].
            if not inst.extra_disk_gb_min <= self.extra_disk_gb <= inst.extra_disk_gb_max:
                raise ValueError(
                    f"추가 디스크는 0 또는 {inst.extra_disk_gb_min}~{inst.extra_disk_gb_max}GB 범위여야 합니다."
                )

        if self.guest_username in ("root", "daemon", "nobody"):
            raise ValueError("게스트 관리자로 사용할 수 없는 사용자명입니다.")
        validate_password(
            self.guest_password,
            limits.user_password.policy,
            limits.user_password.min_length,
            limits.user_password.max_length,
        )
        return self

    @model_validator(mode="after")
    def validate_networks(self):
        if not self.public_net_type and not self.internal_network:
            raise ValueError("Public/NAT 또는 내부서비스 네트워크를 하나 이상 선택해야 합니다.")
        if self.shared_volumes and not self.management_network:
            raise ValueError('NFS 공유볼륨 사용 시 Management-Net을 선택해야 합니다.')
        if len({v.volume_id for v in self.shared_volumes}) != len(self.shared_volumes):
            raise ValueError('공유볼륨 중복 선택은 허용되지 않습니다.')
        if len({v.mount_path for v in self.shared_volumes}) != len(self.shared_volumes):
            raise ValueError('공유볼륨 마운트 경로가 중복되었습니다.')
        return self

class CreateDiskReq(BaseModel):
    disk_name: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")
    size_gb: int = Field(default=30, ge=1)

    @model_validator(mode="after")
    def validate_size(self):
        inst = get_limits().instance
        if not inst.extra_disk_gb_min <= self.size_gb <= inst.extra_disk_gb_max:
            raise ValueError(
                f"볼륨 크기는 {inst.extra_disk_gb_min}~{inst.extra_disk_gb_max}GB 범위여야 합니다."
            )
        return self

class ResizeInstanceReq(BaseModel):
    vcores: int = Field(ge=1)
    memory_gb: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_sizes(self):
        inst = get_limits().instance
        if not inst.vcore_min <= self.vcores <= inst.vcore_max:
            raise ValueError(
                f"VCore는 {inst.vcore_min}~{inst.vcore_max} 범위여야 합니다."
            )
        if not inst.memory_gb_min <= self.memory_gb <= inst.memory_gb_max:
            raise ValueError(
                f"메모리는 {inst.memory_gb_min}~{inst.memory_gb_max}GB 범위여야 합니다."
            )
        return self

class DiskActionReq(BaseModel):
    action: Literal["attach", "detach", "delete"]
    instance_id: Optional[int] = Field(default=None, gt=0)
    target_dev: str = Field(default="vdb", pattern=r"^vd[b-z]$")
