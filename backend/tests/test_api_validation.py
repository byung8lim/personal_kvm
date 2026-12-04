import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret")

from pydantic import ValidationError

from app.core.limits import (
    ApplicationLimits,
    InstanceLimits,
    PasswordPolicy,
    UserPasswordLimits,
    reset_limits,
    set_limits,
)
from app.schemas.requests import (
    ChangePasswordReq,
    CreateDiskReq,
    CreateInstanceReq,
    ResizeInstanceReq,
)


def install_test_limits(**overrides):
    instance = InstanceLimits(**(overrides.get("instance") or {}))
    user_password_data = overrides.get("user_password") or {
        "min_length": 8,
        "max_length": 128,
        "policy": PasswordPolicy.COMPLEX,
    }
    user_password = UserPasswordLimits(**user_password_data)
    set_limits(ApplicationLimits(instance=instance, user_password=user_password))


class ApiValidationTests(unittest.TestCase):
    def setUp(self):
        install_test_limits()

    def tearDown(self):
        reset_limits()

    def test_instance_resource_ranges_apply_configured_bounds(self):
        with self.assertRaises(ValidationError):
            CreateInstanceReq(name="vm", os_image_id=1, guest_password="Abcd1234!", vcores=50)
        with self.assertRaises(ValidationError):
            CreateInstanceReq(name="vm", os_image_id=1, guest_password="Abcd1234!", memory_gb=500)
        with self.assertRaises(ValidationError):
            CreateInstanceReq(name="vm", os_image_id=1, guest_password="Abcd1234!", root_disk_gb=5)
        with self.assertRaises(ValidationError):
            CreateInstanceReq(name="vm", os_image_id=1, guest_password="Abcd1234!", extra_disk_gb=5)

    def test_extra_disk_zero_is_permitted(self):
        instance = CreateInstanceReq(
            name="vm", os_image_id=1, guest_password="Abcd1234!", extra_disk_gb=0
        )
        self.assertEqual(instance.extra_disk_gb, 0)

    def test_narrowed_limits_reject_previously_accepted_values(self):
        install_test_limits(
            instance={"vcore_min": 2, "vcore_max": 4,
                      "memory_gb_min": 2, "memory_gb_max": 8,
                      "root_disk_gb_min": 30, "root_disk_gb_max": 80,
                      "extra_disk_gb_min": 30, "extra_disk_gb_max": 60}
        )
        with self.assertRaises(ValidationError):
            CreateInstanceReq(name="vm", os_image_id=1, guest_password="Abcd1234!", vcores=1)
        with self.assertRaises(ValidationError):
            CreateInstanceReq(name="vm", os_image_id=1, guest_password="Abcd1234!", memory_gb=16)
        with self.assertRaises(ValidationError):
            CreateInstanceReq(name="vm", os_image_id=1, guest_password="Abcd1234!", extra_disk_gb=100)

    def test_network_selection_rule(self):
        with self.assertRaises(ValidationError):
            CreateInstanceReq(
                name="vm", os_image_id=1, guest_password="Abcd1234!",
                public_net_type=None, internal_network=False,
            )

    def test_disk_and_resize_ranges(self):
        with self.assertRaises(ValidationError):
            CreateDiskReq(disk_name="bad/name", size_gb=30)
        with self.assertRaises(ValidationError):
            ResizeInstanceReq(vcores=0, memory_gb=4)
        with self.assertRaises(ValidationError):
            ResizeInstanceReq(vcores=2, memory_gb=500)

    def test_disk_size_respects_extra_disk_bounds(self):
        CreateDiskReq(disk_name="scratch", size_gb=50)
        with self.assertRaises(ValidationError):
            CreateDiskReq(disk_name="scratch", size_gb=1)

    def test_change_password_uses_policy(self):
        install_test_limits(
            user_password={"min_length": 8, "max_length": 32, "policy": PasswordPolicy.COMPLEX}
        )
        ChangePasswordReq(current_password="old", new_password="Abcd1234!")
        with self.assertRaises(ValidationError):
            ChangePasswordReq(current_password="old", new_password="onlylower")
        with self.assertRaises(ValidationError):
            ChangePasswordReq(current_password="old", new_password="Abcd1234")  # no symbol

    def test_change_password_simple_policy_only_length(self):
        install_test_limits(
            user_password={"min_length": 8, "max_length": 20, "policy": PasswordPolicy.SIMPLE}
        )
        ChangePasswordReq(current_password="old", new_password="just-long-enough")

    def test_dns_hostname_is_fixed_at_creation(self):
        args = {"name": "vm-one", "os_image_id": 1, "guest_password": "Abcd1234!"}
        self.assertEqual(CreateInstanceReq(**args).effective_hostname, "vm-one")
        self.assertEqual(CreateInstanceReq(**args, hostname="app-one").effective_hostname, "app-one")
        with self.assertRaises(ValidationError):
            CreateInstanceReq(**args, hostname="invalid_name")


if __name__ == "__main__":
    unittest.main()
