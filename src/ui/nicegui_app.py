"""NiceGUI interface for preparing WooCommerce catalog imports."""

from nicegui import ui

from src.application.provider_setup import (
    confirm_provider_setup,
    inspect_provider_file,
)
from src.application.store_setup import (
    confirm_store_setup,
    inspect_store_file,
)
from src.application.catalog_preparation import prepare_catalog
from src.application.catalog_query import query_catalog
from src.application.catalog_exports import make_dict_rows_csv
from src.application.woocommerce_categories import (
    suggest_destination_categories,
)
from src.operations.add_products import prepare_add_products
from src.operations.select_products import normalize_category
from src.application.product_selection import set_product_selection
from src.ui.selection_session import (
    clear_provider_selection_state,
    update_category_destination,
)
from src.operations.common import (
    BLOCKED, EXCLUDED, READY, REVIEW, parse_non_negative_decimal,
)


MAX_UPLOAD_BYTES = 50 * 1024 * 1024
PREVIEW_LIMIT = 5
PROVIDER_MAPPING_FIELDS = (
    ("sku", "SKU / Código"),
    ("name", "Nombre del producto"),
    ("category", "Categoría"),
    ("price", "Precio (con IVA)"),
    ("stock", "Stock (opcional)"),
)


def build_ui():
    """Build supplier setup and WooCommerce catalog comparison screens."""
    state = {
        "provider_inspection": None,
        "provider": None,
        "store_inspection": None,
        "store": None,
        "store_mode": "not_decided",
        "preparation": None,
        "selection_result": None,
        "selection_category_mappings": {},
        "selection_state": {},
        "selection_confirmations": {},
        "selection_sort": "price_asc",
        "selection_search": "",
        "selection_status_filter": "all",
        "selection_choice_filter": "all",
        "selection_category_filter": "",
        "selection_page": 1,
    }
    provider_selectors = {}
    store_selectors = {}
    step_panels = {}
    step_buttons = {}
    step_labels = {
        "files": "Archivos",
        "validation": "Validación",
        "selection": "Selección",
        "export": "Exportación",
    }

    def go_to_step(step):
        if step not in step_labels:
            return
        if step != "files" and state["provider"] is None:
            ui.notify("Primero cargá y confirmá el archivo del proveedor.", type="warning")
            return
        if step in ("selection", "export") and state["preparation"] is None:
            ui.notify("Primero ejecutá la validación del catálogo.", type="warning")
            return
        if step == "export" and state["selection_result"] is None:
            ui.notify("Primero revisá la selección de productos.", type="warning")
            return
        for key, panel in step_panels.items():
            panel.set_visibility(key == step)
        for key, button in step_buttons.items():
            button.props("color=primary" if key == step else "color=grey")
        step_status.set_text(f'Etapa actual: {step_labels[step]}')

    ui.add_head_html("""<style>
        .catalog-upload {
            width: min(100%, 22rem) !important;
            max-width: 100%;
        }
        .catalog-upload .q-uploader__list,
        .catalog-upload .q-uploader__progress {
            display: none !important;
        }
        .catalog-primary-action {
            width: fit-content !important;
            max-width: 100%;
            align-self: flex-start;
        }
    </style>""")

    ui.colors(
        primary="#2563eb",
        secondary="#64748b",
        accent="#0f172a",
        positive="#15803d",
        negative="#b91c1c",
        warning="#b45309",
    )

    with ui.column().classes("w-full max-w-5xl mx-auto p-6 gap-6"):
        with ui.column().classes("w-full gap-1"):
            ui.label("CATALOG TOOLKIT").classes(
                "text-xs font-bold tracking-widest text-blue-700"
            )
            ui.label("Preparación de catálogo").classes(
                "text-3xl font-bold text-slate-900"
            )
            ui.label(
                "Prepará altas de productos desde el proveedor y comparalas "
                "con una exportación de WooCommerce. No se modifica la tienda."
            ).classes("text-slate-600")

        with ui.row().classes("w-full flex-wrap items-center gap-2"):
            for step_key, step_label in step_labels.items():
                step_buttons[step_key] = ui.button(
                    step_label,
                    on_click=lambda key=step_key: go_to_step(key),
                ).props("outline color=grey")
            step_status = ui.label("Etapa actual: Archivos").classes(
                "text-sm text-slate-500"
            )

        with ui.column() as files_panel:
            with ui.card().classes("w-full p-6 gap-4"):
                ui.label("1. Archivo del proveedor").classes(
                    "text-lg font-semibold text-slate-900"
                )
                ui.label(
                    "CSV UTF-8 · Máximo 50 MB · Procesamiento local"
                ).classes("text-sm text-slate-500")
                provider_status = ui.label("Esperando un archivo CSV…").classes(
                    "text-sm text-slate-600"
                )
                provider_details = ui.column().classes("w-full gap-3")
                provider_preview = ui.column().classes("w-full gap-2")
                provider_mapping_area = ui.column().classes("w-full gap-3")
                provider_confirmation = ui.column().classes("w-full gap-2")

                with ui.column().classes("w-full gap-2"):
                    provider_upload = ui.upload(
                        label="Seleccionar CSV del proveedor",
                        auto_upload=True,
                        max_file_size=MAX_UPLOAD_BYTES,
                        max_files=1,
                    ).props('accept=".csv" hide-upload-progress').classes("catalog-upload")

                def clear_store(*, reset_upload=True, preserve_category_mappings=False):
                    if reset_upload:
                        store_upload.reset()
                    state["store_inspection"] = None
                    state["store"] = None
                    state["store_mode"] = "not_decided" if state["provider"] else "empty"
                    state["preparation"] = None
                    state["selection_result"] = None
                    if not preserve_category_mappings:
                        state["selection_category_mappings"] = {}
                        state["selection_confirmations"] = {}
                    store_selectors.clear()
                    preparation_results.clear()
                    category_selection_area.clear()
                    comparison_summary_area.clear()
                    export_area.clear()
                    prepare_button.disable()
                    continue_to_selection_button.disable()
                    if state["provider"] is not None:
                        continue_without_store_button.enable()
                    else:
                        continue_without_store_button.disable()
                    preparation_status.set_text(
                        "Elegí si vas a comparar con WooCommerce o continuar sin esa referencia."
                    )
                    store_status.set_text(
                        "Exportación opcional. Si la tienda ya tiene productos, cargá su exportación para detectar SKU existentes."
                        if state["provider"] else "Primero cargá y confirmá el mapeo del proveedor."
                    )
                    store_status.classes(replace="text-sm text-slate-600")
                    store_details.clear()
                    store_mapping_area.clear()
                    comparison_summary_area.clear()

                def clear_provider(*, reset_upload=True, preserve_category_mappings=False):
                    if reset_upload:
                        provider_upload.reset()
                    state["provider_inspection"] = None
                    state["provider"] = None
                    clear_provider_selection_state(
                        state,
                        preserve_category_mappings=preserve_category_mappings,
                    )
                    provider_selectors.clear()
                    provider_details.clear()
                    provider_preview.clear()
                    provider_mapping_area.clear()
                    provider_confirmation.clear()
                    provider_status.set_text("Esperando un archivo CSV…")
                    provider_status.classes(replace="text-sm text-slate-600")
                    clear_store(preserve_category_mappings=preserve_category_mappings)
                    store_upload.disable()
                    continue_without_store_button.disable()
                    prepare_button.disable()
                    store_status.set_text("Primero cargá y confirmá el mapeo del proveedor.")

                def confirm_provider_mapping():
                    inspection = state["provider_inspection"]
                    if inspection is None:
                        return
                    mapping = {
                        field: selector.value
                        for field, selector in provider_selectors.items()
                    }
                    try:
                        confirmed = confirm_provider_setup(inspection, mapping)
                    except (TypeError, ValueError) as exc:
                        state["provider"] = None
                        provider_confirmation.clear()
                        ui.notify(str(exc), type="negative")
                        return

                    state["provider"] = confirmed
                    clear_store(preserve_category_mappings=True)
                    store_upload.enable()
                    continue_without_store_button.enable()
                    prepare_button.disable()
                    store_status.set_text(
                        "Proveedor confirmado. Podés cargar WooCommerce o continuar sin ese archivo."
                    )
                    store_status.classes(replace="text-sm text-blue-700 font-semibold")
                    provider_confirmation.clear()
                    with provider_confirmation:
                        with ui.card().classes(
                            "w-full bg-green-50 border border-green-200"
                        ):
                            ui.label("Configuración del proveedor confirmada").classes(
                                "font-semibold text-green-800"
                            )
                            ui.label(
                                f'{len(confirmed["rows"]):,} productos listos para comparar.'
                            ).classes("text-sm text-green-900")
                            if confirmed["stock_policy"] == "review_all":
                                ui.label(
                                    "Sin columna de stock: todos los productos "
                                    "quedarán pendientes de revisión manual."
                                ).classes("text-sm text-amber-800")
                            else:
                                ui.label(
                                    "Columna de stock detectada. Sus valores deberán "
                                    "validarse antes de habilitar productos para exportación."
                                ).classes("text-sm text-green-900")
                    ui.notify("Mapeo del proveedor confirmado", type="positive")

                def render_provider_mapping(inspection):
                    provider_selectors.clear()
                    provider_mapping_area.clear()
                    provider_confirmation.clear()
                    with provider_mapping_area:
                        ui.separator()
                        ui.label("2. Mapeo de columnas del proveedor").classes(
                            "text-lg font-semibold text-slate-900"
                        )
                        ui.label(
                            f'Perfil detectado: {inspection["profile"]}. '
                            "Revisá las sugerencias antes de confirmar."
                        ).classes("text-sm text-slate-600")
                        for field, label in PROVIDER_MAPPING_FIELDS:
                            provider_selectors[field] = ui.select(
                                options=inspection["headers"],
                                value=inspection["suggestions"].get(field),
                                label=label,
                                clearable=True,
                            ).classes("w-full")
                        ui.button(
                            "Confirmar mapeo del proveedor",
                            on_click=confirm_provider_mapping,
                            icon="check",
                        ).props("color=primary").classes("catalog-primary-action")

                async def handle_provider_upload(event):
                    clear_provider(
                        reset_upload=False,
                        preserve_category_mappings=True,
                    )
                    try:
                        file_bytes = event.content.read()
                        provider_upload.reset()
                        inspection = inspect_provider_file(file_bytes, event.name)
                    except (UnicodeDecodeError, ValueError, TypeError) as exc:
                        provider_status.set_text(
                            f"No se pudo interpretar el archivo: {exc}"
                        )
                        provider_status.classes(replace="text-sm text-red-700")
                        ui.notify("No se pudo leer el CSV del proveedor", type="negative")
                        return

                    state["provider_inspection"] = inspection
                    provider_status.set_text("Archivo leído correctamente")
                    provider_status.classes(
                        replace="text-sm text-green-700 font-semibold"
                    )
                    with provider_details:
                        with ui.row().classes("w-full flex-wrap gap-6"):
                            values = (
                                ("ARCHIVO", inspection["filename"]),
                                ("FILAS", f'{len(inspection["rows"]):,}'),
                                ("COLUMNAS", str(len(inspection["headers"]))),
                                (
                                    "SEPARADOR",
                                    "Tabulación"
                                    if inspection["detected_delimiter"] == "\t"
                                    else inspection["detected_delimiter"],
                                ),
                                ("PERFIL", inspection["profile"]),
                            )
                            for label, value in values:
                                with ui.column().classes("gap-0"):
                                    ui.label(label).classes(
                                        "text-xs font-semibold text-slate-500"
                                    )
                                    ui.label(value).classes(
                                        "font-medium text-slate-900"
                                    )
                        if inspection["ignored_empty_columns"]:
                            ui.label(
                                f'Se ignoraron {inspection["ignored_empty_columns"]} '
                                "columna(s) sin encabezado y completamente vacía(s)."
                            ).classes("text-sm text-amber-700")

                    with provider_preview:
                        ui.label("Vista previa · Primeras 5 filas").classes(
                            "text-base font-semibold text-slate-900"
                        )
                        headers = inspection["headers"][:6]
                        rows = [
                            {header: row.get(header, "") for header in headers}
                            for row in inspection["rows"][:PREVIEW_LIMIT]
                        ]
                        if rows:
                            columns = [
                                {
                                    "name": header,
                                    "label": header,
                                    "field": header,
                                    "align": "left",
                                }
                                for header in headers
                            ]
                            ui.table(
                                columns=columns,
                                rows=rows,
                                row_key=headers[0],
                            ).classes("w-full")
                        else:
                            ui.label(
                                "El CSV contiene encabezados, pero no tiene productos."
                            ).classes("text-sm text-amber-700")
                    render_provider_mapping(inspection)
                    ui.notify("CSV del proveedor inspeccionado", type="positive")

                provider_upload.on_upload(handle_provider_upload)
                ui.button(
                    "Quitar archivo del proveedor",
                    on_click=clear_provider,
                    icon="delete_outline",
                ).props("flat color=grey")

            with ui.card().classes("w-full p-6 gap-4"):
                ui.label("3. Exportación de WooCommerce").classes(
                    "text-lg font-semibold text-slate-900"
                )
                ui.label(
                    "Subí un CSV exportado desde Productos → Exportar en WooCommerce. "
                    "Se usará como una fotografía de referencia, no como inventario completo."
                ).classes("text-sm text-slate-500")
                store_status = ui.label(
                    "Esperando una exportación de WooCommerce…"
                ).classes("text-sm text-slate-600")
                store_details = ui.column().classes("w-full gap-3")
                store_mapping_area = ui.column().classes("w-full gap-3")
                store_upload = ui.upload(
                    label="Seleccionar exportación CSV de WooCommerce",
                    auto_upload=True,
                    max_file_size=MAX_UPLOAD_BYTES,
                    max_files=1,
                ).props('accept=".csv" hide-upload-progress').classes("catalog-upload")
                store_upload.disable()
                continue_without_store_button = ui.button(
                    "Continuar sin exportación WooCommerce",
                    on_click=lambda: continue_without_store(),
                    icon="skip_next",
                ).props("outline color=secondary")
                continue_without_store_button.disable()
                store_status.set_text("Primero cargá y confirmá el mapeo del proveedor.")

                def confirm_store_mapping():
                    if state["provider"] is None:
                        ui.notify(
                            "Primero cargá y confirmá el archivo del proveedor.",
                            type="warning",
                        )
                        return
                    inspection = state["store_inspection"]
                    if inspection is None:
                        return
                    mapping = {
                        field: selector.value
                        for field, selector in store_selectors.items()
                    }
                    try:
                        confirmed = confirm_store_setup(
                            state["provider"], inspection, mapping
                        )
                    except (TypeError, ValueError) as exc:
                        state["store"] = None
                        comparison_summary_area.clear()
                        ui.notify(str(exc), type="negative")
                        return

                    state["store"] = confirmed
                    state["store_mode"] = "reference"
                    prepare_button.enable()
                    continue_without_store_button.disable()
                    comparison_summary_area.clear()
                    summary = confirmed["summary"]
                    with comparison_summary_area:
                        ui.separator()
                        ui.label("4. Resultado de la comparación").classes(
                            "text-lg font-semibold text-slate-900"
                        )
                        ui.label(
                            "Comparación por SKU entre el proveedor y esta exportación."
                        ).classes("text-sm text-slate-600")
                        with ui.grid(columns=2).classes("w-full gap-3"):
                            metrics = (
                                ("Candidatos nuevos", summary["new_candidates"]),
                                ("Ya existentes", summary["existing"]),
                                ("SKU duplicados en proveedor", summary["duplicate_supplier_sku"]),
                                ("SKU duplicados en exportación", summary["duplicate_store_sku"]),
                                ("SKU faltantes", summary["missing_supplier_sku"]),
                                ("Categorías observadas", summary["observed_categories"]),
                            )
                            for label, value in metrics:
                                with ui.card().classes("p-3 gap-1"):
                                    ui.label(label).classes(
                                        "text-xs text-slate-500"
                                    )
                                    ui.label(f"{value:,}").classes(
                                        "text-2xl font-semibold text-slate-900"
                                    )
                        ui.label(
                            f'Proveedor: {summary["supplier_rows"]:,} filas · '
                            f'WooCommerce: {summary["store_rows"]:,} filas'
                        ).classes("text-sm text-slate-600")
                        if confirmed["observed_categories"]:
                            ui.label("Categorías encontradas en la exportación").classes(
                                "font-semibold text-slate-800"
                            )
                            ui.label(
                                "Estas son categorías observadas en el archivo, "
                                "no necesariamente todas las categorías existentes en la tienda."
                            ).classes("text-xs text-slate-500")
                            ui.label(
                                "\n".join(confirmed["observed_categories"])
                            ).classes("text-sm text-slate-700 whitespace-pre-line")
                        else:
                            ui.label(
                                "No se detectaron categorías. Revisá si el archivo "
                                "incluye la columna Categories."
                            ).classes("text-sm text-amber-800")
                    ui.notify("Comparación por SKU completada", type="positive")
                    go_to_step("validation")

                def render_store_mapping(inspection):
                    store_selectors.clear()
                    store_mapping_area.clear()
                    comparison_summary_area.clear()
                    with store_mapping_area:
                        ui.separator()
                        ui.label("Mapeo de columnas de WooCommerce").classes(
                            "text-lg font-semibold text-slate-900"
                        )
                        ui.label(
                            "Indicá qué columna contiene el SKU y, si está disponible, "
                            "la ruta de categorías."
                        ).classes("text-sm text-slate-600")
                        store_selectors["sku"] = ui.select(
                            options=inspection["headers"],
                            value=inspection["suggestions"].get("sku"),
                            label="SKU (obligatorio)",
                            clearable=True,
                        ).classes("w-full")
                        store_selectors["categories"] = ui.select(
                            options=inspection["headers"],
                            value=inspection["suggestions"].get("categories"),
                            label="Categories (opcional)",
                            clearable=True,
                        ).classes("w-full")
                        ui.button(
                            "Comparar catálogos",
                            on_click=confirm_store_mapping,
                            icon="compare_arrows",
                        ).props("color=primary").classes("catalog-primary-action")

                async def handle_store_upload(event):
                    state["store_inspection"] = None
                    state["store"] = None
                    state["store_mode"] = "reading"
                    state["preparation"] = None
                    state["selection_result"] = None
                    prepare_button.disable()
                    continue_to_selection_button.disable()
                    continue_without_store_button.disable()
                    preparation_results.clear()
                    category_selection_area.clear()
                    comparison_summary_area.clear()
                    export_area.clear()
                    preparation_status.set_text(
                        "Confirmá el mapeo de WooCommerce para usar esta exportación como referencia."
                    )
                    store_mapping_area.clear()
                    comparison_summary_area.clear()
                    store_details.clear()
                    try:
                        file_bytes = event.content.read()
                        store_upload.reset()
                        inspection = inspect_store_file(file_bytes, event.name)
                    except (UnicodeDecodeError, ValueError, TypeError) as exc:
                        state["store_mode"] = "invalid"
                        store_status.set_text(
                            f"No se pudo interpretar la exportación: {exc}. "
                            "La comparación está bloqueada. Reemplazá el archivo o quitálo "
                            "y elegí continuar sin referencia."
                        )
                        store_status.classes(replace="text-sm text-red-700")
                        with store_details:
                            ui.label(f"Archivo rechazado: {event.name}").classes(
                                "text-sm font-medium text-slate-800"
                            )
                        ui.notify("No se pudo leer la exportación; preparación bloqueada", type="negative")
                        return

                    state["store_inspection"] = inspection
                    state["store_mode"] = "inspected"
                    store_status.set_text("Exportación leída correctamente")
                    store_status.classes(
                        replace="text-sm text-green-700 font-semibold"
                    )
                    with store_details:
                        store_details.clear()
                        with ui.row().classes("w-full flex-wrap gap-6"):
                            values = (
                                ("ARCHIVO", inspection["filename"]),
                                ("FILAS", f'{inspection["row_count"]:,}'),
                                ("COLUMNAS", str(len(inspection["headers"]))),
                                ("SEPARADOR", inspection["detected_delimiter"]),
                            )
                            for label, value in values:
                                with ui.column().classes("gap-0"):
                                    ui.label(label).classes(
                                        "text-xs font-semibold text-slate-500"
                                    )
                                    ui.label(value).classes(
                                        "font-medium text-slate-900"
                                    )
                        if inspection["ignored_empty_columns"]:
                            ui.label(
                                f'Se ignoraron {inspection["ignored_empty_columns"]} '
                                "columna(s) vacía(s) sin encabezado."
                            ).classes("text-sm text-amber-700")
                    render_store_mapping(inspection)
                    ui.notify("Exportación de WooCommerce inspeccionada", type="positive")

                store_upload.on_upload(handle_store_upload)
                ui.button(
                    "Quitar exportación de WooCommerce",
                    on_click=clear_store,
                    icon="delete_outline",
                ).props("flat color=grey")

                def continue_without_store():
                    clear_store()
                    state["store_mode"] = "without_reference"
                    prepare_button.enable()
                    continue_without_store_button.disable()
                    store_status.set_text(
                        "Continuarás sin comparar SKU existentes. La preparación no podrá confirmar si los productos ya están en la tienda."
                    )
                    store_status.classes(replace="text-sm text-amber-800 font-semibold")
                    preparation_status.set_text(
                        "Referencia WooCommerce omitida explícitamente. Ya podés preparar las altas."
                    )
                    ui.notify("Se continuará sin referencia WooCommerce", type="warning")
                    go_to_step("validation")

        def prepare_addition():
            category_selection_area.clear()
            state["selection_result"] = None
            provider = state["provider"]
            if provider is None:
                ui.notify("Primero confirmá el mapeo del proveedor.", type="warning")
                return

            if state["store_mode"] not in ("reference", "without_reference"):
                ui.notify(
                    "Resolvé primero el estado de la exportación WooCommerce o elegí continuar sin ella.",
                    type="warning",
                )
                return

            if state["store_inspection"] is not None and state["store"] is None:
                ui.notify(
                    "La exportación de WooCommerce está cargada, pero falta confirmar su mapeo.",
                    type="warning",
                )
                return

            store = state["store"]
            catalog_rows = store["rows"] if store else []
            catalog_sku_column = store["mapping"]["sku"] if store else "SKU"
            mapping = provider["mapping"]
            try:
                result = prepare_add_products(
                    provider["rows"],
                    catalog_rows,
                    supplier_sku_column=mapping["sku"],
                    catalog_sku_column=catalog_sku_column,
                    name_column=mapping["name"],
                    price_column=mapping["price"],
                    stock_column=mapping.get("stock"),
                    require_positive_stock=True,
                )
            except (KeyError, TypeError, ValueError) as exc:
                state["preparation"] = None
                preparation_results.clear()
                preparation_status.set_text(f"No se pudo preparar el catálogo: {exc}")
                preparation_status.classes(replace="text-sm text-red-700")
                ui.notify("Falló la preparación de altas", type="negative")
                return

            state["preparation"] = result
            preparation_results.clear()
            counts = {
                READY: len(result[READY]),
                REVIEW: len(result[REVIEW]),
                BLOCKED: len(result[BLOCKED]),
                EXCLUDED: len(result[EXCLUDED]),
            }
            status_labels = {
                READY: "Elegible",
                REVIEW: "En revisión",
                BLOCKED: "Bloqueado",
                EXCLUDED: "Ya existe en WooCommerce",
            }
            status_styles = {
                READY: "text-green-700",
                REVIEW: "text-amber-700",
                BLOCKED: "text-red-700",
                EXCLUDED: "text-slate-600",
            }
            all_items = sorted(
                (
                    item
                    for status in (READY, REVIEW, BLOCKED, EXCLUDED)
                    for item in result[status]
                ),
                key=lambda item: item["row_number"],
            )
            rows = []
            for item in all_items:
                source = item["row"]
                rows.append({
                    "row_number": item["row_number"],
                    "sku": str(item["sku"] or ""),
                    "name": str(source.get(mapping["name"], "") or ""),
                    "price": str(source.get(mapping["price"], "") or ""),
                    "stock": str(source.get(mapping.get("stock"), "") or "")
                    if mapping.get("stock") else "No informado",
                    "status": status_labels[item["status"]],
                    "reason": item["reason"],
                })
            with preparation_results:
                ui.separator()
                ui.label("Resultado de la preparación").classes(
                    "text-lg font-semibold text-slate-900"
                )
                ui.label(
                    "Cada fila del proveedor queda clasificada técnicamente. "
                    "La selección comercial se realiza por separado."
                ).classes("text-sm text-slate-600")
                with ui.grid(columns=2).classes("w-full gap-3"):
                    for status in (READY, REVIEW, BLOCKED, EXCLUDED):
                        with ui.card().classes("p-3 gap-1"):
                            ui.label(status_labels[status]).classes("text-xs text-slate-500")
                            ui.label(f"{counts[status]:,}").classes(
                                f"text-2xl font-semibold {status_styles[status]}"
                            )
                ui.label(
                    f"Total: {len(all_items):,} filas · "
                    f"Proveedor: {len(provider['rows']):,} productos · "
                    f"WooCommerce: {len(catalog_rows):,} productos de referencia"
                ).classes("text-sm font-medium text-slate-700")
                if store is None:
                    ui.label(
                        "Sin exportación WooCommerce no se verificaron SKU existentes "
                        "ni categorías de destino."
                    ).classes("text-sm text-amber-800")
                with ui.expansion(
                    "Inspeccionar productos y motivos de validación",
                    icon="table_view",
                ):
                    ui.table(
                        columns=[
                            {"name": "row_number", "label": "Fila", "field": "row_number", "align": "left"},
                            {"name": "sku", "label": "SKU", "field": "sku", "align": "left"},
                            {"name": "name", "label": "Producto", "field": "name", "align": "left"},
                            {"name": "price", "label": "Precio", "field": "price", "align": "left"},
                            {"name": "stock", "label": "Stock", "field": "stock", "align": "left"},
                            {"name": "status", "label": "Clasificación", "field": "status", "align": "left"},
                            {"name": "reason", "label": "Motivo", "field": "reason", "align": "left"},
                        ],
                        rows=rows,
                        row_key="row_number",
                        pagination=20,
                    ).classes("w-full")
            preparation_status.set_text("Preparación de altas completada.")
            preparation_status.classes(replace="text-sm text-green-700 font-semibold")
            ui.notify("Validación del catálogo completada", type="positive")
            continue_to_selection_button.enable()
            go_to_step("validation")

        def render_category_selection():
            """Render category destinations and individual product selection."""
            category_selection_area.clear()
            category_controls.clear()
            provider = state["provider"]
            if provider is None:
                return

            mapping = provider["mapping"]
            category_column = mapping["category"]
            categories_by_key = {}
            products_by_category = {}
            for row_number, row in enumerate(provider["rows"], start=2):
                category = str(row.get(category_column, "") or "").strip()
                key = normalize_category(category)
                if not key:
                    key = "__sin_categoria__"
                    category = "Sin categoría"
                categories_by_key.setdefault(key, category)
                products_by_category.setdefault(key, []).append(
                    {"row_number": row_number, "row": row, "category": category}
                )

            categories = sorted(
                categories_by_key.items(),
                key=lambda pair: pair[1].casefold(),
            )
            store = state["store"]
            destinations = store["observed_categories"] if store else []
            suggestions = suggest_destination_categories(
                [category for _, category in categories],
                destinations,
            ) if destinations else {}

            def build_result():
                current_store = state["store"]
                catalog_rows = current_store["rows"] if current_store else []
                catalog_sku_column = (
                    current_store["mapping"]["sku"] if current_store else "SKU"
                )
                current_mapping = state["provider"]["mapping"]
                available_destinations = (
                    current_store["observed_categories"] if current_store else []
                )
                active_category_mappings = {
                    category_key: destination
                    for category_key, destination in state["selection_category_mappings"].items()
                    if destination in available_destinations
                }
                return prepare_catalog(
                    state["provider"]["rows"],
                    catalog_rows,
                    selection_config={
                        "category_column": current_mapping["category"],
                        "stock_column": current_mapping.get("stock"),
                        "category_mappings": active_category_mappings,
                    },
                    supplier_columns={
                        "sku": current_mapping["sku"],
                        "name": current_mapping["name"],
                        "price": current_mapping["price"],
                        "catalog_sku": catalog_sku_column,
                    },
                    selection_state=state["selection_state"],
                )

            def refresh_result():
                try:
                    result = build_result()
                except (KeyError, TypeError, ValueError) as exc:
                    ui.notify(f"No se pudo actualizar la selección: {exc}", type="negative")
                    return
                state["selection_result"] = result
                state["selection_state"] = dict(result["selection_state"])
                summary = result["summary"]
                summary_labels["selected"].set_text(f'{summary["selected"]:,}')
                summary_labels["exportable"].set_text(f'{summary["exportable"]:,}')
                summary_labels["not_selected"].set_text(f'{summary["ready_not_selected"]:,}')
                summary_labels["review"].set_text(f'{summary["review"]:,}')
                summary_labels["blocked"].set_text(f'{summary["blocked"]:,}')
                summary_labels["existing"].set_text(f'{summary["excluded_existing"]:,}')
                selection_item_by_row = {
                    item["row_number"]: item
                    for item in result["selection"]["items"]
                }
                exportable_rows = {
                    item["row_number"] for item in result["export_items"]
                }
                for category_key, count_label in category_count_labels.items():
                    selected_count = sum(
                        1 for product in products_by_category[category_key]
                        if state["selection_state"].get(product["row_number"]) == "SELECTED"
                    )
                    exportable_count = sum(
                        1 for product in products_by_category[category_key]
                        if product["row_number"] in exportable_rows
                    )
                    count_label.set_text(
                        f'{len(products_by_category[category_key]):,} productos · '
                        f'{selected_count:,} seleccionados · '
                        f'{exportable_count:,} exportables'
                    )
                    category_status_counts = {
                        status: sum(
                            1 for product in products_by_category[category_key]
                            if selection_item_by_row[product["row_number"]]["technical_status"] == status
                        )
                        for status in (READY, REVIEW, BLOCKED, EXCLUDED)
                    }
                    category_status_labels[category_key].set_text(
                        f'{category_status_counts[READY]:,} elegibles · '
                        f'{category_status_counts[REVIEW]:,} en revisión · '
                        f'{category_status_counts[BLOCKED]:,} bloqueados · '
                        f'{category_status_counts[EXCLUDED]:,} ya existentes'
                    )
                update_export_area(result)

            def update_export_area(result):
                export_area.clear()
                with export_area:
                    if result["export_rows"]:
                        export_fields = [
                            "SKU", "Name", "Regular price", "Published", "Type", "Categories"
                        ]
                        csv_content = make_dict_rows_csv(
                            result["export_rows"], export_fields
                        )
                        ui.button(
                            "Descargar CSV de altas",
                            on_click=lambda data=csv_content: ui.download(
                                data, "woocommerce-altas.csv"
                            ),
                            icon="download",
                        ).props("color=primary").classes("catalog-primary-action")
                        ui.label(
                            "Solo incluye productos seleccionados, técnicamente elegibles "
                            "y con destino WooCommerce confirmado."
                        ).classes("text-sm text-green-700")
                    else:
                        ui.label(
                            "Todavía no hay productos listos para exportar. "
                            "Seleccioná productos elegibles y confirmá el destino de sus categorías."
                        ).classes("text-sm text-amber-800")

                    pending_destination_count = result["summary"]["selected_without_destination"]
                    if pending_destination_count:
                        pending_categories = sorted({
                            str(item["category"] or "").strip() or "Sin categoría"
                            for item in result["selection"]["items"]
                            if item["status"] == "SELECTED"
                            and item["reason_code"] in {"MISSING_CATEGORY", "UNMAPPED_CATEGORY"}
                        }, key=str.casefold)
                        ui.label(
                            f"{pending_destination_count:,} producto(s) seleccionado(s) "
                            "todavía necesitan una categoría de destino confirmada."
                        ).classes("text-sm text-amber-800")
                        if pending_categories:
                            ui.label(
                                "Categorías pendientes: " + ", ".join(pending_categories)
                            ).classes("text-sm text-slate-600")

            result = build_result()
            state["selection_result"] = result
            state["selection_state"] = dict(result["selection_state"])
            summary_labels = {}
            category_controls.clear()

            with category_selection_area:
                ui.separator()
                ui.label("Elegí qué productos incorporar").classes(
                    "text-lg font-semibold text-slate-900"
                )
                ui.label(
                    "Solo podés seleccionar productos técnicamente elegibles. "
                    "El destino WooCommerce se confirma por separado."
                ).classes("text-sm text-slate-600")
                with ui.row().classes("w-full flex-wrap gap-3"):
                    summary_cards = (
                        ("selected", "Seleccionados"),
                        ("exportable", "Listos para exportar"),
                        ("not_selected", "Elegibles sin seleccionar"),
                        ("review", "En revisión"),
                        ("blocked", "Bloqueados"),
                        ("existing", "Ya existentes"),
                    )
                    for key, label in summary_cards:
                        with ui.card().classes("flex-grow min-w-36 p-3 gap-1"):
                            ui.label(label).classes("text-xs text-slate-500")
                            summary_labels[key] = ui.label("0").classes(
                                "text-2xl font-semibold text-slate-900"
                            )

                ui.label(
                    "El precio del proveedor es la referencia comercial. Ordená y filtrá "
                    "el catálogo sin modificar la selección de productos."
                ).classes("text-sm text-slate-600")
                with ui.row().classes("w-full items-end gap-3 flex-wrap"):
                    category_filter = ui.input(
                        label="Buscar productos",
                        placeholder="Nombre del producto o SKU…",
                        value=state["selection_search"],
                    ).props("clearable").classes("flex-grow min-w-64")
                    category_filter.on_value_change(
                        lambda event: state.__setitem__("selection_search", event.value or "")
                    )
                    supplier_category_filter = ui.select(
                        options={key: category for key, category in categories},
                        value=(
                            state["selection_category_filter"]
                            if state["selection_category_filter"] in dict(categories)
                            else (categories[0][0] if categories else "")
                        ),
                        label="Categoría del proveedor",
                    ).classes("w-full sm:w-64")
                    selection_sort = ui.select(
                        options={
                            "price_asc": "Precio proveedor: menor a mayor",
                            "price_desc": "Precio proveedor: mayor a menor",
                            "name_asc": "Nombre: A → Z",
                            "name_desc": "Nombre: Z → A",
                            "sku_asc": "SKU: A → Z",
                            "sku_desc": "SKU: Z → A",
                            "category_asc": "Categoría: A → Z",
                            "category_desc": "Categoría: Z → A",
                        },
                        value=state["selection_sort"],
                        label="Ordenar por",
                    ).classes("w-full sm:w-72")
                    selection_status = ui.select(
                        options={
                            "all": "Todos los estados",
                            READY: "Elegibles",
                            REVIEW: "En revisión",
                            BLOCKED: "Bloqueados",
                            EXCLUDED: "Ya existentes",
                        },
                        value=state["selection_status_filter"],
                        label="Filtrar estado",
                    ).classes("w-full sm:w-52")
                    selection_status.on_value_change(
                        lambda event: state.__setitem__("selection_status_filter", event.value or "all")
                    )
                    selection_choice = ui.select(
                        options={
                            "all": "Todas las selecciones",
                            "selected": "Seleccionados",
                            "not_selected": "Sin seleccionar",
                        },
                        value=state["selection_choice_filter"],
                        label="Filtrar selección",
                    ).classes("w-full sm:w-52")
                    selection_choice.on_value_change(
                        lambda event: (
                            state.__setitem__("selection_choice_filter", event.value or "all"),
                            state.__setitem__("selection_page", 1),
                            apply_selection_filters(),
                        )
                    )

                if not destinations:
                    ui.label(
                        "No hay categorías de destino verificadas. Podés seleccionar "
                        "productos, pero no se generará un CSV hasta cargar una "
                        "exportación WooCommerce con categorías de destino."
                    ).classes("text-sm text-amber-800")

                category_panels = {}
                category_expansions = {}
                category_count_labels = {}
                category_status_labels = {}
                category_item_by_row = {
                    item["row_number"]: item
                    for item in result["selection"]["items"]
                }
                with ui.element("div").classes("w-full"):
                    for key, category in categories:
                        category_products = products_by_category[key]
                        suggestion = suggestions.get(key, {"status": "unmatched", "destination": None, "match_type": None})
                        suggested_destination = suggestion["destination"]
                        confirmed_value = state["selection_confirmations"].get(key)
                        saved_destination = state["selection_category_mappings"].get(key)
                        destination_is_available = saved_destination in destinations
                        destination_value = (
                            saved_destination
                            if destination_is_available
                            else (suggested_destination if not saved_destination else None)
                        )

                        with ui.card().classes("w-full min-w-0 p-3 gap-2") as category_card:
                            with ui.row().classes("w-full items-center justify-between flex-wrap gap-2"):
                                ui.label(category).classes("font-semibold text-slate-900")
                                if saved_destination and not destination_is_available:
                                    ui.badge("Requiere revisión", color="warning")
                                elif saved_destination and confirmed_value == saved_destination:
                                    ui.badge("Destino confirmado", color="positive")
                                elif saved_destination:
                                    ui.badge("Destino asignado", color="info")
                                elif suggestion["status"] == "suggested":
                                    ui.badge("Sugerencia disponible", color="info")
                                else:
                                    ui.badge("Sin destino", color="grey")
                            if saved_destination and not destination_is_available:
                                ui.label(
                                    f'Asignación anterior: "{saved_destination}". '
                                    "No figura en la exportación WooCommerce actual. "
                                    "La asignación se conserva, pero no se usará para exportar hasta revisarla."
                                ).classes("text-sm text-amber-800")
                            elif destination_is_available:
                                ui.label(f"Destino WooCommerce: {saved_destination}").classes(
                                    "text-sm text-slate-700"
                                )
                            selected_in_category = sum(
                                1 for product in category_products
                                if state["selection_state"].get(product["row_number"]) == "SELECTED"
                            )
                            category_count_labels[key] = ui.label(
                                f"{len(category_products):,} productos · {selected_in_category:,} seleccionados"
                            ).classes("text-xs text-slate-500")
                            category_status_counts = {
                                status: sum(
                                    1 for product in category_products
                                    if category_item_by_row[product["row_number"]]["technical_status"] == status
                                )
                                for status in (READY, REVIEW, BLOCKED, EXCLUDED)
                            }
                            category_status_labels[key] = ui.label(
                                f'{category_status_counts[READY]:,} elegibles · '
                                f'{category_status_counts[REVIEW]:,} en revisión · '
                                f'{category_status_counts[BLOCKED]:,} bloqueados · '
                                f'{category_status_counts[EXCLUDED]:,} ya existentes'
                            ).classes("text-xs text-slate-500")
                            with ui.expansion("Configurar destino WooCommerce", icon="category", value=False).classes(
                                "w-full border border-slate-200 rounded-lg"
                            ) as panel:
                                destination = ui.select(
                                    options=destinations,
                                    value=destination_value,
                                    label="Categoría de destino en WooCommerce",
                                    clearable=True,
                                ).classes("w-full")
                                accepted_destination = {"value": confirmed_value}
                                accepted_control = {"value": None}
                                if suggestion["status"] == "suggested":
                                    match_label = (
                                        "Coincidencia exacta de ruta"
                                        if suggestion["match_type"] == "exact_path"
                                        else "Coincidencia única por nombre"
                                    )
                                    ui.label(f"Sugerencia: {suggested_destination} · {match_label}").classes(
                                        "text-sm text-blue-700"
                                    )
                                    accepted = ui.checkbox(
                                        "Confirmo el destino sugerido",
                                        value=confirmed_value == suggested_destination,
                                    )
                                    accepted_control["value"] = accepted

                                    def on_accept_suggestion(event, category_key=key, accepted_state=accepted_destination, destination_selector=destination):
                                        value = destination_selector.value if event.value else None
                                        accepted_state["value"] = value
                                        if value:
                                            state["selection_confirmations"][category_key] = value
                                            state["selection_category_mappings"][category_key] = value
                                        else:
                                            state["selection_confirmations"].pop(category_key, None)
                                            state["selection_category_mappings"].pop(category_key, None)
                                        refresh_result()

                                    accepted.on_value_change(on_accept_suggestion)
                                elif suggestion["status"] == "ambiguous":
                                    ui.label(
                                        "Hay varias coincidencias posibles. Elegí el destino correcto manualmente."
                                    ).classes("text-sm text-amber-800")
                                else:
                                    ui.label(
                                        "No hay una sugerencia confiable. Elegí el destino manualmente."
                                    ).classes("text-sm text-amber-800")

                                def on_destination_change(event, category_key=key, suggestion_data=suggestion, accepted_state=accepted_destination, confirmation_control=accepted_control):
                                    selected_destination = event.value
                                    accepted_state["value"] = None
                                    update_category_destination(
                                        state,
                                        category_key,
                                        selected_destination,
                                        suggestion_status=suggestion_data["status"],
                                        suggested_destination=suggestion_data["destination"],
                                    )
                                    if confirmation_control["value"] is not None:
                                        confirmation_control["value"].set_value(False)
                                    refresh_result()

                                destination.on_value_change(on_destination_change)
                                category_controls[key] = {"destination": destination, "suggestion": suggestion}

                        category_panels[key] = category_card
                        category_expansions[key] = panel
                        category_card.set_visibility(
                            key == supplier_category_filter.value
                        )

                def on_supplier_category_change(event):
                    selected_key = event.value or ""
                    state["selection_category_filter"] = selected_key
                    state["selection_page"] = 1
                    for category_key, category_card in category_panels.items():
                        category_card.set_visibility(category_key == selected_key)
                    apply_selection_filters()

                supplier_category_filter.on_value_change(on_supplier_category_change)

                ui.label("Productos de la categoría seleccionada").classes(
                    "text-base font-semibold text-slate-900 mt-3"
                )
                ui.label(
                    "La selección se conserva al cambiar de categoría. El destino WooCommerce se configura dentro del panel de cada categoría."
                ).classes("text-sm text-slate-600")
                item_by_row = {item["row_number"]: item for item in result["selection"]["items"]}
                product_by_row = {
                    product["row_number"]: product
                    for products in products_by_category.values()
                    for product in products
                }
                query_items = [
                    {
                        "row_number": product["row_number"],
                        "row": product["row"],
                        "category": product["category"],
                        "technical_status": item_by_row[product["row_number"]]["technical_status"],
                    }
                    for product in product_by_row.values()
                ]
                ordered_items = query_catalog(
                    query_items,
                    sort_by=state["selection_sort"].split("_")[0],
                    sort_direction=state["selection_sort"].split("_")[-1],
                    name_column=mapping["name"],
                    sku_column=mapping["sku"],
                    price_column=mapping["price"],
                )
                catalog_result_count = ui.label().classes("text-xs text-slate-500")
                stock_column = mapping.get("stock")
                page_size = 50
                with ui.row().classes(
                    "w-full items-center gap-3 px-2 py-2 border-b border-slate-200 "
                    "text-xs font-semibold text-slate-500"
                ):
                    ui.label("Producto").classes("min-w-0 flex-grow")
                    ui.label("Stock proveedor").classes("hidden sm:block w-28 text-right")
                    ui.label("Precio proveedor").classes("w-36 text-right")
                catalog_page_container = ui.column().classes("w-full gap-1")
                page_size = 50
                catalog_row_slots = []
                eligible_rows = {
                    candidate["row_number"]
                    for candidate in result["add_products"][READY]
                }

                for _ in range(page_size):
                    with ui.row().classes(
                        "w-full items-center justify-between gap-3 py-2 px-2 border-b border-slate-100"
                    ) as row_container:
                        with ui.column().classes("min-w-0 flex-grow gap-0"):
                            checkbox = ui.checkbox("").classes("font-medium")
                            status_label = ui.label().classes("text-xs text-slate-500")
                            sku_label = ui.label().classes("text-xs text-slate-500")
                        stock_label = ui.label("No informado").classes(
                            "hidden sm:block w-28 text-right text-xs text-slate-600"
                        )
                        price_label = ui.label().classes(
                            "w-36 text-right text-sm font-semibold text-slate-900 whitespace-nowrap"
                        )
                    slot = {
                        "container": row_container,
                        "checkbox": checkbox,
                        "status": status_label,
                        "sku": sku_label,
                        "stock": stock_label,
                        "price": price_label,
                        "row_number": None,
                        "syncing": False,
                    }

                    def on_product_selection(event, row_slot=slot):
                        if row_slot["syncing"]:
                            return
                        source_row = row_slot["row_number"]
                        if source_row is None:
                            return
                        try:
                            state["selection_state"] = set_product_selection(
                                state["selection_state"],
                                source_row,
                                selected=bool(event.value),
                                eligible_row_numbers=eligible_rows,
                            )
                        except (KeyError, TypeError, ValueError) as exc:
                            ui.notify(str(exc), type="warning")
                            return
                        refresh_result()
                        apply_selection_filters()

                    # Keep value-change handling for real user interactions,
                    # while ignoring the programmatic synchronization in render_catalog_page.
                    checkbox.on_value_change(on_product_selection)
                    row_container.set_visibility(False)
                    catalog_row_slots.append(slot)

                with ui.row().classes("w-full items-center justify-between py-2"):
                    previous_page_button = ui.button(
                        "Anterior",
                        on_click=lambda: change_catalog_page(-1),
                        icon="chevron_left",
                    ).props("outline")
                    catalog_page_label = ui.label().classes("text-xs text-slate-600")
                    next_page_button = ui.button(
                        "Siguiente",
                        on_click=lambda: change_catalog_page(1),
                        icon="chevron_right",
                    ).props("outline")

                def render_catalog_page(matching_items):
                    total_pages = max(1, (len(matching_items) + page_size - 1) // page_size)
                    state["selection_page"] = min(max(1, state["selection_page"]), total_pages)
                    start_index = (state["selection_page"] - 1) * page_size
                    page_items = matching_items[start_index:start_index + page_size]

                    for index, slot in enumerate(catalog_row_slots):
                        if index >= len(page_items):
                            slot["row_number"] = None
                            slot["syncing"] = True
                            try:
                                slot["checkbox"].set_text("")
                                slot["checkbox"].set_value(False)
                            finally:
                                slot["syncing"] = False
                            slot["status"].set_text("")
                            slot["sku"].set_text("")
                            slot["stock"].set_text("")
                            slot["price"].set_text("")
                            slot["container"].set_visibility(False)
                            continue

                        query_item = page_items[index]
                        row_number = query_item["row_number"]
                        product = product_by_row[row_number]
                        item = item_by_row[row_number]
                        row = product["row"]
                        name = str(row.get(mapping["name"], "") or "Sin nombre")
                        sku = str(row.get(mapping["sku"], "") or "Sin SKU")
                        price = str(row.get(mapping["price"], "") or "")
                        stock_value = (
                            str(row.get(stock_column, "") or "").strip()
                            if stock_column else ""
                        )
                        category = product["category"]
                        status = item["technical_status"]
                        selected = state["selection_state"].get(row_number) == "SELECTED"

                        slot["row_number"] = row_number
                        slot["checkbox"].set_text(name)
                        slot["syncing"] = True
                        try:
                            slot["checkbox"].set_value(selected)
                        finally:
                            slot["syncing"] = False
                        slot["checkbox"].set_enabled(status == READY)
                        slot["status"].set_text(
                            f'{status} · {item["reason"]}' if status != READY else ""
                        )
                        slot["sku"].set_text(f"SKU: {sku} · {category}")
                        slot["stock"].set_text(stock_value or "No informado")
                        slot["price"].set_text(format_catalog_price(price))
                        slot["container"].set_visibility(True)

                    catalog_page_label.set_text(
                        f"Página {state['selection_page']} de {total_pages}"
                    )
                    previous_page_button.set_enabled(state["selection_page"] > 1)
                    next_page_button.set_enabled(state["selection_page"] < total_pages)

                def change_catalog_page(offset):
                    state["selection_page"] += offset
                    apply_selection_filters()

                def apply_selection_filters():
                    search_text = category_filter.value or ""
                    selected_status = selection_status.value or "all"
                    matching_items = query_catalog(
                        query_items,
                        search=search_text,
                        status=selected_status,
                        category=supplier_category_filter.value or None,
                        sort_by=state["selection_sort"].split("_")[0],
                        sort_direction=state["selection_sort"].split("_")[-1],
                        name_column=mapping["name"],
                        sku_column=mapping["sku"],
                        price_column=mapping["price"],
                    )
                    choice_filter = state["selection_choice_filter"]
                    if choice_filter == "selected":
                        matching_items = [
                            item for item in matching_items
                            if state["selection_state"].get(item["row_number"]) == "SELECTED"
                        ]
                    elif choice_filter == "not_selected":
                        matching_items = [
                            item for item in matching_items
                            if state["selection_state"].get(item["row_number"]) != "SELECTED"
                        ]
                    catalog_result_count.set_text(
                        f"{len(matching_items):,} de {len(query_items):,} productos"
                    )
                    render_catalog_page(matching_items)

                def on_sort_change(event):
                    state["selection_sort"] = event.value
                    state["selection_page"] = 1
                    apply_selection_filters()

                category_filter.on_value_change(lambda event: (state.__setitem__("selection_page", 1), apply_selection_filters()))
                selection_status.on_value_change(lambda event: (state.__setitem__("selection_page", 1), apply_selection_filters()))
                selection_sort.on_value_change(on_sort_change)
                apply_selection_filters()
                update_export_area(result)

            for key, controls in category_controls.items():
                suggestion = controls["suggestion"]
                destination = controls["destination"].value
                if not destination:
                    continue
                if (
                    suggestion["status"] == "suggested"
                    and destination == suggestion["destination"]
                    and state["selection_confirmations"].get(key) != destination
                ):
                    continue
                state["selection_category_mappings"][key] = destination

            refresh_result()

        def continue_to_selection():
            if state["preparation"] is None:
                ui.notify("Primero validá el catálogo.", type="warning")
                return
            render_category_selection()
            go_to_step("selection")

        with ui.column() as validation_panel:
            with ui.card().classes("w-full p-6 gap-4"):
                ui.label("2. Validación del catálogo").classes(
                    "text-xl font-semibold text-slate-900"
                )
                ui.label(
                    "Revisamos SKU, datos obligatorios, precio y stock. "
                    "Esta etapa no selecciona ni publica productos."
                ).classes("text-sm text-slate-600")
                comparison_summary_area = ui.column().classes("w-full gap-3")
                preparation_status = ui.label(
                    "Cargá los archivos y confirmá sus columnas para comenzar."
                ).classes("text-sm text-slate-600")
                prepare_button = ui.button(
                    "Validar catálogo",
                    on_click=prepare_addition,
                    icon="fact_check",
                ).props("color=primary").classes("catalog-primary-action")
                prepare_button.disable()
                preparation_results = ui.column().classes("w-full gap-3")
                continue_to_selection_button = ui.button(
                    "Continuar a selección de productos",
                    on_click=continue_to_selection,
                    icon="arrow_forward",
                ).props("color=primary").classes("catalog-primary-action")
                continue_to_selection_button.disable()

        with ui.column() as selection_panel:
            with ui.card().classes("w-full p-6 gap-4"):
                ui.label("3. Selección de productos").classes(
                    "text-xl font-semibold text-slate-900"
                )
                ui.label(
                    "Elegí individualmente los productos que querés incorporar. "
                    "Todos comienzan sin seleccionar."
                ).classes("text-sm text-slate-600")
                category_selection_area = ui.column().classes("w-full gap-3")
                category_controls = {}
                ui.button(
                    "Continuar a exportación",
                    on_click=lambda: go_to_step("export"),
                    icon="arrow_forward",
                ).props("color=primary").classes("catalog-primary-action")

        with ui.column() as export_panel:
            with ui.card().classes("w-full p-6 gap-4"):
                ui.label("4. Revisión y exportación").classes(
                    "text-xl font-semibold text-slate-900"
                )
                ui.label(
                    "Revisá el resultado final y descargá el CSV de altas. "
                    "La tienda no se modifica."
                ).classes("text-sm text-slate-600")
                export_area = ui.column().classes("w-full gap-3")
                ui.button(
                    "Volver a selección",
                    on_click=lambda: go_to_step("selection"),
                    icon="arrow_back",
                ).props("outline color=secondary")

        step_panels.update({
            "files": files_panel,
            "validation": validation_panel,
            "selection": selection_panel,
            "export": export_panel,
        })
        go_to_step("files")

        with ui.row().classes("w-full justify-between items-center"):
            ui.label("MVP · Procesamiento local · Sin escritura en WooCommerce").classes(
                "text-xs text-slate-500"
            )
            ui.label("Preparación local · Sin escritura en WooCommerce").classes(
                "text-xs font-medium text-slate-600"
            )


def format_catalog_price(value: str) -> str:
    """Format supplier prices using the shared catalog decimal parser."""
    raw = str(value or "").strip()
    if not raw:
        return "Sin precio"
    amount = parse_non_negative_decimal(value)
    if amount is None:
        return f"$ {raw}"
    localized = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"$ {localized}"


def run_app():
    """Start the local NiceGUI application in a browser."""
    build_ui()
    ui.run(
        title="WooCommerce Catalog Toolkit",
        native=False,
        reload=False,
        show=True,
    )


if __name__ == "__main__":
    run_app()