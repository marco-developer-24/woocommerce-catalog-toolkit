"""Application services for reading and inspecting catalog CSV input."""

import csv
import io


def detect_delimiter(sample):
    """Return a likely delimiter, falling back to semicolon."""
    try:
        return csv.Sniffer().sniff(sample, delimiters=";,\t|").delimiter
    except csv.Error:
        return ";"


def _read_csv(file_bytes, delimiter, row_limit=None):
    """Validate CSV rows while optionally retaining only the requested preview."""
    if not isinstance(file_bytes, bytes):
        raise TypeError("file_bytes must be bytes.")
    if not isinstance(delimiter, str) or len(delimiter) != 1:
        raise ValueError("Delimiter must be exactly one character.")

    try:
        text = file_bytes.decode("utf-8-sig").lstrip("\ufeff")
    except UnicodeDecodeError as error:
        raise ValueError(
            "El archivo debe estar codificado en UTF-8 (con o sin BOM). "
            "Guardalo como UTF-8 y volvé a cargarlo."
        ) from error
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    raw_headers = next(reader, None)
    if not raw_headers:
        raise ValueError("El archivo está vacío o no contiene encabezados.")

    blank_positions = [
        index for index, header in enumerate(raw_headers) if not header.strip()
    ]
    headers = [header for header in raw_headers if header.strip()]
    if not headers:
        raise ValueError("El CSV no contiene columnas con encabezado.")
    if len(headers) != len(set(headers)):
        raise ValueError("El CSV contiene nombres de columna duplicados.")

    rows = []
    total_rows = 0
    for row_number, values in enumerate(reader, start=2):
        if len(values) > len(raw_headers):
            raise ValueError(
                f"El CSV tiene una fila con más columnas que el encabezado "
                f"(fila {row_number})."
            )
        if len(values) < len(raw_headers):
            values.extend([""] * (len(raw_headers) - len(values)))

        for position in blank_positions:
            if values[position].strip():
                raise ValueError(
                    f"La columna {position + 1} no tiene encabezado, "
                    f"pero contiene datos en la fila {row_number}."
                )
        total_rows += 1
        if row_limit is None or len(rows) < row_limit:
            rows.append({
                header: values[index]
                for index, header in enumerate(raw_headers)
                if header.strip()
            })
    return headers, rows, len(blank_positions), total_rows


def read_csv_data(file_bytes, delimiter):
    """Read and validate all CSV rows, returning headers, rows, and blank-column count."""
    headers, rows, blank_columns, _ = _read_csv(file_bytes, delimiter)
    return headers, rows, blank_columns


def read_csv_rows(file_bytes, delimiter):
    """Read every CSV row as a dictionary without modifying source bytes."""
    headers, rows, _ = read_csv_data(file_bytes, delimiter)
    return headers, rows


def read_csv_preview(file_bytes, delimiter, limit=10):
    """Validate the full CSV while retaining only the requested preview rows."""
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise TypeError("limit must be an integer.")
    if limit < 0:
        raise ValueError("limit must not be negative.")

    headers, rows, blank_columns, total_rows = _read_csv(
        file_bytes, delimiter, row_limit=limit
    )
    return headers, rows, total_rows, blank_columns


def get_cached_csv_data(cache, fingerprint, file_bytes, delimiter):
    """Reuse parsed CSV data while its content fingerprint and delimiter remain unchanged."""
    cache_key = (fingerprint, delimiter)
    if cache.get("key") == cache_key:
        return cache["data"]

    cache.clear()
    data = read_csv_data(file_bytes, delimiter)
    cache.update({"key": cache_key, "data": data})
    return data
