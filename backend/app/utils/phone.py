"""
Phone number normalization utilities for Indian and international E.164 numbers.
"""

import re

_PHONE_PATTERN = re.compile(r"^\+?\d{10,15}$")
_STRIP_CHARS_PATTERN = re.compile(r"[\s\-\(\)\.]+")


def normalize_phone(raw_phone: str) -> str:
    """
    Normalize a phone number into canonical E.164 format so duplicate
    detection works reliably across formatting differences.

    Examples:
        "9876543210"       -> "+919876543210"
        "09876543210"      -> "+919876543210"
        "919876543210"     -> "+919876543210"
        "+91 98765-43210"  -> "+919876543210"
        "+1 (202) 555-0123" -> "+12025550123"
    """
    cleaned = _STRIP_CHARS_PATTERN.sub("", raw_phone.strip())

    if not _PHONE_PATTERN.match(cleaned):
        raise ValueError("Invalid phone number format. Provide 10 to 15 digits.")

    if cleaned.startswith("+"):
        if cleaned.startswith("+91") and len(cleaned[3:]) != 10:
            raise ValueError("Invalid Indian phone number. Provide 10 digits after +91.")
        return cleaned

    digits = cleaned
    if len(digits) == 10 and digits[0] in "6789":
        return f"+91{digits}"
    if len(digits) == 11 and digits[0] == "0" and digits[1] in "6789":
        return f"+91{digits[1:]}"
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return f"+{digits}"

    return f"+{digits}"
