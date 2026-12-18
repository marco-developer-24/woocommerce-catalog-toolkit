import csv
import io
from io import BytesIO

import pytest
from nicegui import ui
from nicegui.testing.user_download import UserDownload
from starlette.datastructures import UploadFile

from src.ui.nicegui_app import build_ui


@pytest.mark.asyncio
async def test_validation_step_is_guarded_until_provider_is_confirmed(user):
    @ui.page("/")
    def page():
        build_ui()

    await user.open("/")
    await user.should_see("Preparación de catálogo")

    user.find("Validación").click()

    await user.should_see(
        "Primero cargá y confirmá el archivo del proveedor."
    )
    await user.should_see("Etapa actual: Archivos")


@pytest.mark.asyncio
async def test_product_selection_checkbox_updates_real_selection_summary(user):
    @ui.page("/")
    def page():
        build_ui()

    await user.open("/")

    csv_content = (
        "SKU;Nombre;Categoría;Precio;Stock\n"
        "TEST-001;Producto de prueba;Accesorios;1250;10\n"
        "TEST-002;Producto hogar;Accesorios;2500;8\n"
    ).encode("utf-8")
    uploads = user.find(ui.upload).elements
    upload = next(
        element
        for element in uploads
        if element.label == "Seleccionar CSV del proveedor"
    )
    upload.handle_uploads([
        UploadFile(filename="catalogo.csv", file=BytesIO(csv_content))
    ])

    await user.should_see("Confirmar mapeo del proveedor")
    user.find("Confirmar mapeo del proveedor").click()
    await user.should_see("Configuración del proveedor confirmada")

    user.find("Continuar sin exportación WooCommerce").click()
    user.find("Validar catálogo").click()
    await user.should_see("Preparación de altas completada")

    user.find("Continuar a selección de productos").click()
    await user.should_see("Producto de prueba")
    await user.should_see("0 seleccionados")

    user.find(kind=ui.checkbox, content="Producto de prueba").click()

    await user.should_see("1 seleccionados")

    search = user.find("Buscar productos")
    search.type("Producto hogar")

    await user.should_see("Producto hogar")
    await user.should_not_see("Producto de prueba")
    await user.should_see("1 seleccionados")

    user.find(kind=ui.checkbox, content="Producto hogar").click()
    await user.should_see("2 productos · 2 seleccionados")
    await user.should_see("2")


@pytest.mark.asyncio
async def test_changing_suggested_destination_clears_confirmation(user):
    @ui.page("/")
    def page():
        build_ui()

    await user.open("/")

    # Keep a single provider category so the suggestion checkbox and
    # destination selector are unambiguous in this interaction test.
    provider_csv = (
        "SKU;Nombre;Categoría;Precio;Stock\n"
        "TEST-001;Producto de prueba;Accesorios;1250;10\n"
        "TEST-002;Producto hogar;Accesorios;2500;8\n"
    ).encode("utf-8")
    uploads = user.find(ui.upload).elements
    provider_upload = next(
        element
        for element in uploads
        if element.label == "Seleccionar CSV del proveedor"
    )
    provider_upload.handle_uploads([
        UploadFile(filename="proveedor.csv", file=BytesIO(provider_csv))
    ])

    await user.should_see("Confirmar mapeo del proveedor")
    user.find("Confirmar mapeo del proveedor").click()
    await user.should_see("Configuración del proveedor confirmada")
    await user.should_see("2 productos listos para comparar")

    store_upload = next(
        element
        for element in user.find(ui.upload).elements
        if element.label == "Seleccionar exportación CSV de WooCommerce"
    )
    store_csv = (
        "SKU,Name,Categories\n"
        "STORE-001,Producto existente,Accesorios\n"
        "STORE-002,Otro producto,Hogar\n"
    ).encode("utf-8")
    store_upload.handle_uploads([
        UploadFile(filename="woocommerce.csv", file=BytesIO(store_csv))
    ])

    await user.should_see("Comparar catálogos")
    user.find("Comparar catálogos").click()
    await user.should_see("Comparación por SKU completada")

    user.find("Validar catálogo").click()
    await user.should_see("Preparación de altas completada")
    user.find("Continuar a selección de productos").click()
    await user.should_see("Producto de prueba")

    await user.should_see("Sugerencia: Accesorios")

    destination_confirmation = next(
        iter(user.find("Confirmo el destino sugerido").elements)
    )
    user.find("Confirmo el destino sugerido").click()
    assert destination_confirmation.value is True

    destination_selector = user.find(
        kind=ui.select,
        content="Categoría de destino en WooCommerce",
    )
    destination_element = next(iter(destination_selector.elements))
    destination_selector.click()
    hogar_option = user.find("Hogar")
    hogar_option.elements = {destination_element}
    hogar_option.click()

    assert destination_element.value == "Hogar"
    assert destination_confirmation.value is False


@pytest.mark.asyncio
async def test_selected_product_can_be_downloaded_as_woocommerce_csv(
    user, monkeypatch
):
    download_calls = []
    original_download = UserDownload.__call__

    def capture_download(download, src, filename=None, media_type=""):
        download_calls.append((src, filename, media_type))
        return original_download(download, src, filename, media_type)

    monkeypatch.setattr(UserDownload, "__call__", capture_download)

    @ui.page("/")
    def page():
        build_ui()

    await user.open("/")

    provider_csv = (
        "SKU;Nombre;Categoría;Precio;Stock\n"
        "NEW-001;Producto seleccionado;Accesorios;1250;10\n"
        "NEW-002;Producto no seleccionado;Accesorios;2500;8\n"
        "OLD-001;Producto existente;Accesorios;3000;5\n"
        "LOW-001;Producto sin stock;Accesorios;900;0\n"
    ).encode("utf-8")
    provider_upload = next(
        element
        for element in user.find(ui.upload).elements
        if element.label == "Seleccionar CSV del proveedor"
    )
    provider_upload.handle_uploads([
        UploadFile(filename="proveedor.csv", file=BytesIO(provider_csv))
    ])

    await user.should_see("Confirmar mapeo del proveedor")
    user.find("Confirmar mapeo del proveedor").click()
    await user.should_see("Configuración del proveedor confirmada")

    store_upload = next(
        element
        for element in user.find(ui.upload).elements
        if element.label == "Seleccionar exportación CSV de WooCommerce"
    )
    store_csv = (
        "SKU,Name,Categories\n"
        "OLD-001,Producto existente,Accesorios\n"
    ).encode("utf-8")
    store_upload.handle_uploads([
        UploadFile(filename="woocommerce.csv", file=BytesIO(store_csv))
    ])

    await user.should_see("Comparar catálogos")
    user.find("Comparar catálogos").click()
    await user.should_see("Comparación por SKU completada")

    user.find("Validar catálogo").click()
    await user.should_see("Preparación de altas completada")
    user.find("Continuar a selección de productos").click()
    await user.should_see("Producto seleccionado")

    await user.should_see("Sugerencia: Accesorios")
    user.find("Confirmo el destino sugerido").click()

    user.find("Producto seleccionado").click()
    await user.should_see("1 seleccionados")
    await user.should_see("Listos para exportar")
    await user.should_see("1")

    user.find("Continuar a exportación").click()
    await user.should_see("Descargar CSV de altas")
    user.find("Descargar CSV de altas").click()

    response = await user.download.next()
    assert len(download_calls) == 1
    assert download_calls[0][1] == "woocommerce-altas.csv"
    csv_bytes = response.content

    rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
    assert [row["SKU"] for row in rows] == ["NEW-001"]
    assert rows[0]["Name"] == "Producto seleccionado"
    assert rows[0]["Regular price"] == "1250"
    assert rows[0]["Published"] == "-1"
    assert rows[0]["Type"] == "simple"
    assert rows[0]["Categories"] == "Accesorios"


@pytest.mark.asyncio
async def test_product_selection_persists_when_changing_catalog_pages(user):
    @ui.page("/")
    def page():
        build_ui()

    await user.open("/")

    rows = [
        "SKU;Nombre;Categoría;Precio;Stock",
        *[
            f"TEST-{index:03d};Producto {index:03d};Accesorios;{1000 + index};10"
            for index in range(1, 52)
        ],
    ]
    csv_content = "\n".join(rows).encode("utf-8")
    provider_upload = next(
        element
        for element in user.find(ui.upload).elements
        if element.label == "Seleccionar CSV del proveedor"
    )
    provider_upload.handle_uploads([
        UploadFile(filename="catalogo-grande.csv", file=BytesIO(csv_content))
    ])

    await user.should_see("Confirmar mapeo del proveedor")
    user.find("Confirmar mapeo del proveedor").click()
    await user.should_see("Configuración del proveedor confirmada")

    user.find("Continuar sin exportación WooCommerce").click()
    user.find("Validar catálogo").click()
    await user.should_see("Preparación de altas completada")

    user.find("Continuar a selección de productos").click()
    await user.should_see("Producto 001")
    await user.should_see("Página 1 de 2")

    user.find(kind=ui.checkbox, content="Producto 001").click()
    await user.should_see("1 seleccionados")

    user.find("Siguiente").click()
    await user.should_see("Página 2 de 2")
    await user.should_see("Producto 051")

    user.find(kind=ui.checkbox, content="Producto 051").click()
    await user.should_see("2 seleccionados")

    user.find("Anterior").click()
    await user.should_see("Página 1 de 2")
    await user.should_see("2 seleccionados")

    first_product_checkbox = user.find(
        kind=ui.checkbox,
        content="Producto 001",
    )
    assert next(iter(first_product_checkbox.elements)).value is True


@pytest.mark.asyncio
async def test_product_selection_persists_when_sort_order_changes(user):
    @ui.page("/")
    def page():
        build_ui()

    await user.open("/")

    csv_content = (
        "SKU;Nombre;Categoría;Precio;Stock\n"
        "TEST-001;Producto Alfa;Accesorios;1250;10\n"
        "TEST-002;Producto Beta;Accesorios;2500;8\n"
    ).encode("utf-8")
    provider_upload = next(
        element
        for element in user.find(ui.upload).elements
        if element.label == "Seleccionar CSV del proveedor"
    )
    provider_upload.handle_uploads([
        UploadFile(filename="catalogo.csv", file=BytesIO(csv_content))
    ])

    await user.should_see("Confirmar mapeo del proveedor")
    user.find("Confirmar mapeo del proveedor").click()
    await user.should_see("Configuración del proveedor confirmada")

    user.find("Continuar sin exportación WooCommerce").click()
    user.find("Validar catálogo").click()
    await user.should_see("Preparación de altas completada")
    user.find("Continuar a selección de productos").click()
    await user.should_see("Producto Alfa")

    user.find(kind=ui.checkbox, content="Producto Alfa").click()
    await user.should_see("1 seleccionados")

    sort_selector = user.find(kind=ui.select, content="Ordenar por")
    sort_element = next(iter(sort_selector.elements))
    sort_selector.click()
    descending_option = user.find("Nombre: Z → A")
    descending_option.elements = {sort_element}
    descending_option.click()

    await user.should_see("Producto Beta")
    await user.should_see("1 seleccionados")

    selected_checkbox = user.find(
        kind=ui.checkbox,
        content="Producto Alfa",
    )
    assert next(iter(selected_checkbox.elements)).value is True


@pytest.mark.asyncio
async def test_product_selection_persists_when_status_filter_changes(user):
    @ui.page("/")
    def page():
        build_ui()

    await user.open("/")

    provider_csv = (
        "SKU;Nombre;Categoría;Precio;Stock\n"
        "READY-001;Producto elegible;Accesorios;1250;10\n"
        "BLOCKED-001;Producto sin stock;Accesorios;900;0\n"
    ).encode("utf-8")
    provider_upload = next(
        element
        for element in user.find(ui.upload).elements
        if element.label == "Seleccionar CSV del proveedor"
    )
    provider_upload.handle_uploads([
        UploadFile(filename="catalogo-estados.csv", file=BytesIO(provider_csv))
    ])

    await user.should_see("Confirmar mapeo del proveedor")
    user.find("Confirmar mapeo del proveedor").click()
    await user.should_see("Configuración del proveedor confirmada")

    user.find("Continuar sin exportación WooCommerce").click()
    user.find("Validar catálogo").click()
    await user.should_see("Preparación de altas completada")
    user.find("Continuar a selección de productos").click()
    await user.should_see("Producto elegible")

    user.find(kind=ui.checkbox, content="Producto elegible").click()
    await user.should_see("1 seleccionados")

    status_selector = user.find(kind=ui.select, content="Filtrar estado")
    status_element = next(iter(status_selector.elements))
    status_selector.click()
    review_option = user.find("En revisión")
    review_option.elements = {status_element}
    review_option.click()

    await user.should_see("Producto sin stock")
    await user.should_not_see("Producto elegible")
    await user.should_see("1 seleccionados")

    status_selector.click()
    ready_option = user.find("Elegibles")
    ready_option.elements = {status_element}
    ready_option.click()

    await user.should_see("Producto elegible")
    await user.should_not_see("Producto sin stock")
    await user.should_see("1 seleccionados")

    selected_checkbox = user.find(
        kind=ui.checkbox,
        content="Producto elegible",
    )
    assert next(iter(selected_checkbox.elements)).value is True

@pytest.mark.asyncio
async def test_product_selection_persists_when_changing_supplier_categories(user):
    @ui.page("/")
    def page():
        build_ui()

    await user.open("/")

    provider_csv = (
        "SKU;Nombre;Categoría;Precio;Stock\\n"
        "ACC-001;Producto accesorios;Accesorios;1250;10\\n"
        "HOG-001;Producto hogar;Hogar;2500;8\\n"
    ).encode("utf-8")
    provider_upload = next(
        element
        for element in user.find(ui.upload).elements
        if element.label == "Seleccionar CSV del proveedor"
    )
    provider_upload.handle_uploads([
        UploadFile(filename="catalogo-categorias.csv", file=BytesIO(provider_csv))
    ])

    await user.should_see("Confirmar mapeo del proveedor")
    user.find("Confirmar mapeo del proveedor").click()
    await user.should_see("Configuración del proveedor confirmada")

    user.find("Continuar sin exportación WooCommerce").click()
    user.find("Validar catálogo").click()
    await user.should_see("Preparación de altas completada")
    user.find("Continuar a selección de productos").click()
    await user.should_see("Producto accesorios")

    user.find(kind=ui.checkbox, content="Producto accesorios").click()
    await user.should_see("1 seleccionados")

    category_selector = user.find(
        kind=ui.select,
        content="Categoría del proveedor",
    )
    category_element = next(iter(category_selector.elements))
    category_selector.click()
    home_option = user.find("Hogar")
    home_option.elements = {category_element}
    home_option.click()

    await user.should_see("Producto hogar")
    await user.should_not_see("Producto accesorios")
    await user.should_see("1 seleccionados")

    category_selector.click()
    accessories_option = user.find("Accesorios")
    accessories_option.elements = {category_element}
    accessories_option.click()

    await user.should_see("Producto accesorios")
    await user.should_not_see("Producto hogar")
    await user.should_see("1 seleccionados")

    selected_checkbox = user.find(
        kind=ui.checkbox,
        content="Producto accesorios",
    )
    assert next(iter(selected_checkbox.elements)).value is True

