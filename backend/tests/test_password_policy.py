import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret")

from app.core.limits import PASSWORD_MIN_LENGTH_FLOOR, PasswordPolicy
from app.services.password_policy import policy_hint, validate_password


class PasswordPolicyTests(unittest.TestCase):
    def test_simple_only_length(self):
        validate_password("abcdefgh", PasswordPolicy.SIMPLE, 8, 12)
        validate_password("abcdefgh1!", "SIMPLE", 8, 12)
        with self.assertRaises(ValueError):
            validate_password("short", PasswordPolicy.SIMPLE, 8, 12)
        with self.assertRaises(ValueError):
            validate_password("way-way-too-long", PasswordPolicy.SIMPLE, 8, 12)

    def test_alphanum_requires_digit_and_letter(self):
        validate_password("abcd1234", PasswordPolicy.ALPHANUM, 8, 12)
        with self.assertRaises(ValueError):
            validate_password("abcdefgh", PasswordPolicy.ALPHANUM, 8, 12)
        with self.assertRaises(ValueError):
            validate_password("12345678", PasswordPolicy.ALPHANUM, 8, 12)

    def test_alphanum_mixcase(self):
        validate_password("Abcd1234", PasswordPolicy.ALPHANUM_MIXCASE, 8, 12)
        with self.assertRaises(ValueError):
            validate_password("abcd1234", PasswordPolicy.ALPHANUM_MIXCASE, 8, 12)
        with self.assertRaises(ValueError):
            validate_password("ABCD1234", PasswordPolicy.ALPHANUM_MIXCASE, 8, 12)

    def test_complex(self):
        validate_password("Abcd1234!", PasswordPolicy.COMPLEX, 8, 12)
        with self.assertRaises(ValueError):
            validate_password("Abcd12345", PasswordPolicy.COMPLEX, 8, 12)
        with self.assertRaises(ValueError):
            validate_password("abcd1234!", PasswordPolicy.COMPLEX, 8, 12)
        with self.assertRaises(ValueError):
            validate_password("ABCD1234!", PasswordPolicy.COMPLEX, 8, 12)

    def test_min_length_floor_protects_misconfiguration(self):
        # A misconfigured min_length < floor cannot weaken the security floor.
        self.assertEqual(PASSWORD_MIN_LENGTH_FLOOR, 8)
        with self.assertRaises(ValueError):
            validate_password("abcdef", PasswordPolicy.SIMPLE, 4, 12)

    def test_misconfigured_max_below_floor_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_password("abcdefgh", PasswordPolicy.SIMPLE, 8, 4)

    def test_empty_password_rejected(self):
        with self.assertRaises(ValueError):
            validate_password("", PasswordPolicy.SIMPLE, 8, 12)

    def test_policy_hint_covers_each_policy(self):
        for policy in ("SIMPLE", "ALPHANUM", "ALPHANUM_MIXCASE", "COMPLEX"):
            hint = policy_hint(policy, 8)
            self.assertIn("8", hint)

    def test_unknown_policy_rejected(self):
        with self.assertRaises(ValueError):
            validate_password("Abcd1234!", "NO-SUCH-POLICY", 8, 12)


if __name__ == "__main__":
    unittest.main()
