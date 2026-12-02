"""Shared statuses and parsing helpers for catalog operations."""

from decimal import Decimal, InvalidOperation

READY = "READY"
REVIEW = "REVIEW"
BLOCKED = "BLOCKED"
EXCLUDED = "EXCLUDED"


def parse_non_negative_decimal(value):
    """Parse non-negative prices using Argentine or international separators.

    A comma is treated as the decimal separator when it is the only
    separator. When both separators are present, the last one is decimal.
    Repeated dots in three-digit groups are treated as thousands separators.
    """
    text = "" if value is None else str(value).strip()
    if not text:
        return None

    text = text.replace(" ", "").replace("\\u00a0", "")
    if "," in text and "." in text:
        decimal_separator = "," if text.rfind(",") > text.rfind(".") else "."
        thousands_separator = "." if decimal_separator == "," else ","
        integer, fraction = text.rsplit(decimal_separator, 1)
        if not fraction.isdigit():
            return None
        groups = integer.lstrip("+-").split(thousands_separator)
        if len(groups) > 1 and (
            not 1 <= len(groups[0]) <= 3
            or any(len(group) != 3 for group in groups[1:])
            or not all(group.isdigit() for group in groups)
        ):
            return None
        text = integer.replace(thousands_separator, "") + "." + fraction
    elif "," in text:
        if text.count(",") != 1:
            return None
        text = text.replace(",", ".")
    elif text.count(".") > 1:
        groups = text.lstrip("+-").split(".")
        if (
            not 1 <= len(groups[0]) <= 3
            or any(len(group) != 3 for group in groups[1:])
            or not all(group.isdigit() for group in groups)
        ):
            return None
        text = text.replace(".", "")

    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite() or number < 0:
        return None
    return number


def decimal_to_text(value):
    """Render Decimal without scientific notation or insignificant zeroes."""
    rendered = format(value, "f")
    if "." in rendered:
        rendered = rendered.rstrip("0").rstrip(".")
    return rendered or "0"


def operation_item(classification, status, reason, changes=None, sku_column="SKU"):
    return {
        "row_number": classification["row_number"],
        "row": dict(classification["row"]),
        "sku": classification["row"].get(sku_column, ""),
        "normalized_sku": classification["normalized_sku"],
        "match_status": classification["status"],
        "status": status,
        "reason": reason,
        "catalog_row_numbers": list(classification["catalog_row_numbers"]),
        "changes": dict(changes or {}),
    }


def build_result(items):
    """Group operation rows without losing their original order."""
    result = {READY: [], REVIEW: [], BLOCKED: [], EXCLUDED: []}
    for item in items:
        result[item["status"]].append(item)
    result["total"] = len(items)
    return result


def is_truthy_export_value(value):
    text = "" if value is None else str(value).strip().casefold()
    if text in {"1", "yes", "true"}:
        return True
    if text in {"0", "no", "false"}:
        return False
    return None
