"""Pure catalog search, filtering, and global sorting utilities."""

from src.operations.common import BLOCKED, EXCLUDED, READY, REVIEW, parse_non_negative_decimal
from src.operations.select_products import normalize_category


ALL_STATUSES = "all"
VALID_STATUSES = {ALL_STATUSES, READY, REVIEW, BLOCKED, EXCLUDED}
VALID_SORT_FIELDS = {"price", "name", "sku", "category"}
VALID_DIRECTIONS = {"asc", "desc"}


def query_catalog(
    items,
    *,
    search="",
    status=ALL_STATUSES,
    category=None,
    sort_by="price",
    sort_direction="asc",
    name_column,
    sku_column,
    price_column,
):
    """Return a filtered and globally sorted view without changing source items.

    Search spans product name, SKU, and supplier category. Status always refers
    to the technical classification, never the operator's selection state.
    Missing or invalid sort values remain last in either direction.
    """
    if not isinstance(items, (list, tuple)):
        raise TypeError("items must be a list or tuple.")
    for label, value in (
        ("name_column", name_column),
        ("sku_column", sku_column),
        ("price_column", price_column),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{label} must be a non-empty string.")
    if not isinstance(status, str) or status not in VALID_STATUSES:
        raise ValueError(f"Unsupported catalog status: {status!r}.")
    if not isinstance(sort_by, str) or sort_by not in VALID_SORT_FIELDS:
        raise ValueError(f"Unsupported sort field: {sort_by!r}.")
    if not isinstance(sort_direction, str) or sort_direction not in VALID_DIRECTIONS:
        raise ValueError(f"Unsupported sort direction: {sort_direction!r}.")

    search_key = normalize_category(search)
    category_key = normalize_category(category) if category is not None else ""

    filtered = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("row"), dict):
            raise ValueError("Each catalog item must contain a row dictionary.")

        row = item["row"]
        item_category = item.get("category", "")
        technical_status = item.get("technical_status")

        if status != ALL_STATUSES and technical_status != status:
            continue
        if category_key and normalize_category(item_category) != category_key:
            continue
        if search_key:
            searchable = " ".join(
                str(value or "")
                for value in (
                    row.get(name_column, ""),
                    row.get(sku_column, ""),
                    item_category,
                )
            )
            if search_key not in normalize_category(searchable):
                continue
        filtered.append(item)

    if sort_by == "price":
        value_for = lambda item: parse_non_negative_decimal(
            item["row"].get(price_column, "")
        )
    elif sort_by == "name":
        value_for = lambda item: str(item["row"].get(name_column, "") or "").strip().casefold()
    elif sort_by == "sku":
        value_for = lambda item: str(item["row"].get(sku_column, "") or "").strip().casefold()
    else:
        value_for = lambda item: normalize_category(item.get("category", ""))

    sortable = []
    missing = []
    for item in filtered:
        value = value_for(item)
        if value is None or value == "":
            missing.append(item)
        else:
            sortable.append((value, item))

    sortable.sort(key=lambda pair: pair[0], reverse=sort_direction == "desc")
    # Python's sort is stable, so equal values retain their source order.
    return [item for _, item in sortable] + missing
