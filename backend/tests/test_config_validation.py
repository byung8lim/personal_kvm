import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret")

from app.core.limits import (
    ApplicationLimits,
    ConfigValidationError,
    InstanceLimits,
    PasswordPolicy,
    UserPasswordLimits,
    load_limits,
)


class InstanceLimitsValidationTests(unittest.TestCase):
    def test_defaults(self):
        limits = InstanceLimits()
        self.assertEqual(limits.vcore_min, 1)
        self.assertEqual(limits.vcore_max, 10)
        self.assertEqual(limits.memory_gb_min, 1)
        self.assertEqual(limits.memory_gb_max, 32)
        self.assertEqual(limits.root_disk_gb_min, 30)
        self.assertEqual(limits.root_disk_gb_max, 100)
        self.assertEqual(limits.extra_disk_gb_min, 30)
        self.assertEqual(limits.extra_disk_gb_max, 200)

    def test_min_greater_than_max_rejected_for_each_pair(self):
        bad_pairs = [
            {"vcore_min": 5, "vcore_max": 1},
            {"memory_gb_min": 16, "memory_gb_max": 4},
            {"root_disk_gb_min": 100, "root_disk_gb_max": 30},
            {"extra_disk_gb_min": 200, "extra_disk_gb_max": 30},
        ]
        for payload in bad_pairs:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                InstanceLimits(**payload)


class UserPasswordLimitsValidationTests(unittest.TestCase):
    def test_defaults_and_effective_floor(self):
        policy = UserPasswordLimits()
        self.assertEqual(policy.policy, PasswordPolicy.SIMPLE)
        self.assertEqual(policy.min_length, 8)
        self.assertEqual(policy.max_length, 12)
        self.assertEqual(policy.effective_min_length, 8)

    def test_min_greater_than_max_rejected(self):
        with self.assertRaises(ValueError):
            UserPasswordLimits(min_length=20, max_length=12)

    def test_unknown_policy_rejected(self):
        with self.assertRaises(ValueError):
            UserPasswordLimits(policy="NOT_A_POLICY")

    def test_effective_min_length_is_at_least_floor(self):
        # Even when operators set a lower min_length, the applied minimum
        # never drops below the security floor.
        policy = UserPasswordLimits(min_length=4, max_length=12)
        self.assertEqual(policy.effective_min_length, 8)


class LoadLimitsTests(unittest.TestCase):
    def test_load_from_document_with_defaults(self):
        limits = load_limits({})
        self.assertIsInstance(limits, ApplicationLimits)
        self.assertEqual(limits.instance.vcore_max, 10)
        self.assertEqual(limits.user_password.policy, PasswordPolicy.SIMPLE)

    def test_load_rejects_bad_instance_config(self):
        with self.assertRaises(ConfigValidationError):
            load_limits({"instance": {"vcore_min": 10, "vcore_max": 1}})

    def test_load_rejects_bad_password_config(self):
        with self.assertRaises(ConfigValidationError):
            load_limits({"user_password": {"policy": "WEAK"}})

    def test_load_applies_custom_values(self):
        limits = load_limits({
            "instance": {"vcore_min": 2, "vcore_max": 8},
            "user_password": {"min_length": 10, "max_length": 20, "policy": "COMPLEX"},
        })
        self.assertEqual(limits.instance.vcore_min, 2)
        self.assertEqual(limits.instance.vcore_max, 8)
        self.assertEqual(limits.user_password.policy, PasswordPolicy.COMPLEX)
        self.assertEqual(limits.user_password.max_length, 20)


if __name__ == "__main__":
    unittest.main()
