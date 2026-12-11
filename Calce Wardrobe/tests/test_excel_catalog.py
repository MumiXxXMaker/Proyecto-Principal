import unittest
import json
from bisect import bisect_right
from math import isfinite
from html import escape
from pathlib import Path
import re
import tempfile
from unittest.mock import patch

from medidas.perfil_medidas import PerfilMedidas
from medidas.tallas import RepositorioTallasEstandar, recomendar_tallas
from metricas.calculadora_calce import CalculadoraCalce
from prendas import CatalogoPrendas, RepositorioExcelPrendas, RepositorioVestua
from scripts.importar_catalogo_mujer import (
    _paris_available_sizes,
    _paris_product,
    _paris_search_configuration,
    _preserve_out_of_stock_sizes,
)
import web.servidor as servidor
from web.servidor import (
    CATALOG,
    CATALOG_PRODUCTS,
    CALCULATOR,
    VESTUA_PRODUCTS,
    WOMENSWEAR_DATA,
    WOMENSWEAR_PRODUCTS,
    _is_footwear,
    _load_environment_file,
    _catalog_page_data,
    _catalog_recommendations,
    _reference_for_listing,
    _virtual_try_on_products,
    renderizar_pagina,
)


ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "data" / "Matriz_Medidas_Marcas_Vestua.xlsx"
VESTUA_IMAGES = ROOT / "data" / "vestua_images.json"
STANDARD_SIZES = ROOT / "data" / "Tabla_estandar.xlsx"


class ExcelCatalogTests(unittest.TestCase):
    def setUp(self):
        self.repository = RepositorioExcelPrendas(MATRIX)

    def test_loads_products_and_variables_from_the_workbook(self):
        products = self.repository.cargar_prendas()
        variables = self.repository.cargar_variables()

        self.assertEqual(len(products), 42)
        self.assertEqual(len(variables), 14)
        self.assertEqual((products[0].marca, products[0].linea), ("Zara", "Zara Woman"))
        self.assertEqual(products[0].tolerancia, 1)

    def test_duplicate_products_across_lines_are_removed(self):
        products = self.repository.cargar_prendas()
        identities = {
            self.repository._identidad_prenda(product) for product in products
        }
        catalog = CatalogoPrendas(products)

        self.assertEqual(len(products), len(identities))
        self.assertEqual(len(catalog.marcas()), 6)
        self.assertEqual(len(catalog.categorias()), 7)
        self.assertEqual(len(catalog.filtrar(marca="Zara")), 7)
        self.assertEqual(len(catalog.filtrar(marca="ASOS")), 7)

    def test_recommendation_catalog_omits_unlisted_vestua_combinations(self):
        self.assertEqual(len(CATALOG.prendas), 38)
        for brand, category in (
            ("ASOS", "Polera"),
            ("Levi's", "Blazer"),
            ("Nike", "Jeans"),
            ("Nike", "Blazer"),
        ):
            with self.subTest(brand=brand, category=category):
                self.assertEqual(
                    CATALOG.filtrar(marca=brand, categoria=category), ()
                )

    def test_vestua_snapshot_contains_584_unique_publications(self):
        products = RepositorioVestua(ROOT / "data" / "vestua_catalog.json").cargar()

        self.assertEqual(len(products), 584)
        self.assertEqual(len({product.id for product in products}), 584)
        self.assertEqual(len({product.url for product in products}), 584)
        self.assertEqual(sum(product.precio_clp is None for product in products), 0)
        self.assertTrue(all(product.fecha_consulta == "2026-10-29" for product in products))

    def test_catalog_excludes_all_footwear(self):
        source_products = RepositorioVestua(
            ROOT / "data" / "vestua_catalog.json"
        ).cargar()
        footwear = [product for product in source_products if _is_footwear(product)]

        self.assertEqual(len(footwear), 3)
        self.assertTrue(
            all(
                any(term in product.tipo_prenda.casefold() for term in ("sandalia", "zapatilla"))
                for product in footwear
            )
        )
        self.assertFalse(any(_is_footwear(product) for product in CATALOG_PRODUCTS))

    def test_womenswear_store_snapshot_contains_imported_products(self):
        stores = WOMENSWEAR_DATA["stores"]
        tricot_products = [
            product for product in WOMENSWEAR_DATA["products"]
            if product["store"] == "Tricot"
        ]
        paris_products = [
            product for product in WOMENSWEAR_DATA["products"]
            if product["store"] == "Paris"
        ]

        self.assertEqual(len(tricot_products), stores["Tricot"]["products_collected"])
        self.assertEqual(len(paris_products), stores["Paris"]["products_collected"])
        self.assertEqual(
            len(WOMENSWEAR_PRODUCTS),
            len(tricot_products) + len(paris_products),
        )
        self.assertGreater(len(tricot_products), 2000)
        self.assertTrue(
            all(
                item["url"].startswith(
                    ("https://www.tricot.cl/", "https://www.paris.cl/")
                )
                and item["image_url"].startswith("https://")
                for item in WOMENSWEAR_DATA["products"]
            )
        )
        self.assertFalse(any(_is_footwear(product) for product in WOMENSWEAR_PRODUCTS))

    def test_paris_api_product_mapping_keeps_product_links_and_offer_prices(self):
        page = (
            r'\"searchQueryArgs\":{\"filters\":[{\"key\":\"group_id\",'
            r'\"stringValues\":[\"mujModa\"]}],\"applicationId\":'
            r'\"34bb8686968a85a272a6c546ddcb9860db1ea14ee72f5207ef0c028280a6e7bc\"},'
            r'\"facetsSearchQueryArgs\":{}'
        )
        item = {
            "id": "478798",
            "name": {"es-CL": "Blusa Manga Corta"},
            "slug": {"es-CL": "blusa-manga-corta-478798"},
            "brand": {"es-CL": "Alaniz"},
            "masterVariant": {
                "attributes": [{"name": "size", "value": "S"}],
                "images": [{"url": "https://images.paris.cl/item.jpg"}],
                "prices": {
                    "regular": {"value": {"centAmount": 16990}},
                    "offer": {"value": {"centAmount": 13490}},
                },
            },
            "variants": [
                {"attributes": [{"name": "size", "value": "M"}]},
                {"attributes": [{"name": "size", "value": "L"}]},
                {"attributes": [{"name": "size", "value": "M"}]},
                {"attributes": [{"name": "color", "value": "Azul"}]},
            ],
        }

        self.assertEqual(
            _paris_search_configuration(page),
            (
                "mujModa",
                "34bb8686968a85a272a6c546ddcb9860db1ea14ee72f5207ef0c028280a6e7bc",
            ),
        )
        product = _paris_product(item)
        self.assertIsNotNone(product)
        self.assertEqual(product["url"], "https://www.paris.cl/blusa-manga-corta-478798.html")
        self.assertEqual(product["price_clp"], 13490)
        self.assertEqual(product["image_url"], "https://images.paris.cl/item.jpg")
        self.assertEqual(product["available_sizes"], ["S", "M", "L"])
        self.assertEqual(
            _paris_available_sizes(
                {"variants": [{"attributes": [{"name": "size", "value": ""}]}]}
            ),
            [],
        )
        item["name"] = {"es-CL": "Zapatilla Urbana"}
        self.assertIsNone(_paris_product(item))
        item["name"] = {"es-CL": "Modelo casual"}
        item["categories"] = [{"id": "mujModZapatos"}]
        self.assertIsNone(_paris_product(item))

    def test_importer_preserves_manual_out_of_stock_sizes(self):
        url = "https://www.paris.cl/blusa-prueba.html"
        products = [{
            "store": "Paris",
            "url": url,
            "available_sizes": ["S", "M"],
        }]
        previous_products = [{
            "store": "Paris",
            "url": url,
            "out_of_stock_sizes": ["m", "XL"],
        }]

        _preserve_out_of_stock_sizes(products, previous_products)

        self.assertEqual(products[0]["out_of_stock_sizes"], ["M"])

    def test_catalog_renders_out_of_stock_sizes_disabled(self):
        product = next(
            item for item in WOMENSWEAR_DATA["products"]
            if item["store"] == "Paris" and "M" in item.get("available_sizes", [])
        )
        with patch.dict(
            servidor.CATALOG_OUT_OF_STOCK_SIZES_BY_URL,
            {product["url"]: frozenset({"m"})},
        ):
            cards = _catalog_page_data({"search": product["title"]})["cards"]

        self.assertIn(
            '<option value="M" disabled class="catalog-size-unavailable">'
            'M — Sin stock</option>',
            cards,
        )
        self.assertIn('<option value="S">S</option>', cards)

    def test_parses_elastane_percentages_from_fabric(self):
        products = self.repository.cargar_prendas()

        self.assertEqual(products[0].elasticidad, 0)
        self.assertEqual(products[1].elasticidad, 3)
        self.assertEqual(products[6].elasticidad, 15)

    def test_catalog_filters_excel_rows_and_calculates_pants(self):
        catalog = CatalogoPrendas(self.repository.cargar_prendas())

        blouses = catalog.filtrar(marca="Zara", categoria="Blusa")
        pants = catalog.filtrar(categoria="Pantalon")[0]
        profile = PerfilMedidas(cintura=74, cadera=100)
        fit = CalculadoraCalce().calcular(pants, profile)

        self.assertEqual(len(blouses), 1)
        self.assertEqual(
            [measure.nombre for measure in fit.medidas], ["Cintura", "Cadera"]
        )
        self.assertEqual([measure.holgura for measure in fit.medidas], [2, 2])

    def test_lower_garment_recommendation_uses_only_waist_and_hip(self):
        catalog = CatalogoPrendas(self.repository.cargar_prendas())
        calculator = CalculadoraCalce()
        profile = PerfilMedidas(
            busto=155,
            cintura=74,
            cadera=100,
            largo=40,
        )

        for category in ("Pantalon", "Jeans"):
            garment = catalog.filtrar(categoria=category)[0]
            result = calculator.calcular(garment, profile)
            another_profile = PerfilMedidas(
                busto=45,
                cintura=74,
                cadera=100,
                largo=170,
            )
            result_with_irrelevant_measurements = calculator.calcular(
                garment, another_profile
            )

            with self.subTest(category=category):
                self.assertEqual(
                    [measure.nombre for measure in result.medidas],
                    ["Cintura", "Cadera"],
                )
                self.assertIsNone(result.diferencia_largo)
                self.assertEqual(
                    result.puntuacion,
                    result_with_irrelevant_measurements.puntuacion,
                )

    def test_every_garment_category_uses_only_waist_and_hip(self):
        calculator = CalculadoraCalce()
        profile = PerfilMedidas(
            busto=160,
            cintura=70,
            cadera=96,
            largo=40,
        )
        altered_irrelevant_measures = PerfilMedidas(
            busto=40,
            cintura=70,
            cadera=96,
            largo=170,
        )

        for garment in self.repository.cargar_prendas():
            result = calculator.calcular(garment, profile)
            result_without_irrelevant_measures = calculator.calcular(
                garment, altered_irrelevant_measures
            )
            with self.subTest(category=garment.categoria):
                self.assertEqual(
                    [measure.nombre for measure in result.medidas],
                    ["Cintura", "Cadera"],
                )
                self.assertEqual(
                    result.puntuacion,
                    result_without_irrelevant_measures.puntuacion,
                )

    def test_page_renders_product_data_from_excel(self):
        page = renderizar_pagina(
            {"brand": "Zara", "category": "Blusa", "waist": "70", "hip": "96"}
        )

        self.assertIn("1 referencia", page)
        self.assertIn("<h2>Tus mejores opciones</h2>", page)
        self.assertIn(
            '<section class="wizard-step" data-wizard-panel="2" '
            'aria-labelledby="wizard-measures-title" hidden>',
            page,
        )
        self.assertNotIn("Ver recomendaciones", page)
        self.assertIn("Zara · Zara Woman", page)
        self.assertIn('data-carousel', page)
        self.assertIn('data-recommended', page)
        self.assertIn('data-previous', page)
        self.assertIn('data-next', page)
        self.assertIn('Recomendado · 1 de 1', page)
        self.assertEqual(
            page.split("data-alternative-carousel", 1)[0].count("data-carousel-card"),
            1,
        )
        self.assertIn(
            'class="recommend-badge verdict tight" hidden>Podría quedar estrecha',
            page,
        )
        self.assertIn('<summary>Ver por qué y comparar medidas</summary>', page)
        self.assertIn("podría quedar estrecha", page.lower())
        self.assertIn("las holguras de cintura (0.0 cm) y cadera (0.0 cm) quedan", page)
        self.assertIn("cadera (0.0 cm)", page)
        self.assertIn('class="product-image"', page)
        self.assertIn('href="https://www.vestua.cl/store/product/', page)
        self.assertIn('<div class="product-name">Camisa Zara</div>', page)
        self.assertIn("no necesariamente la misma prenda", page)

    def test_catalog_try_on_photo_save_state_is_shared_with_the_wizard(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        shared_promise = app_script.index(
            "let tryOnPhotoSavePromise = Promise.resolve(true);"
        )
        catalog_handler = app_script.index(
            'tryOnButton.addEventListener("click", async () => {'
        )
        wizard_scope = app_script.index(
            '(() => {\n  const wizard = document.getElementById("style-wizard");'
        )

        self.assertLess(shared_promise, catalog_handler)
        self.assertLess(catalog_handler, wizard_scope)
        self.assertEqual(app_script.count("let tryOnPhotoSavePromise"), 1)

    def test_try_on_renders_named_saved_outfit_controls(self):
        page = renderizar_pagina({"view": "try-on"})
        closet_panel = page.split(
            'data-try-on-tab-panel="closet"', 1
        )[1].split("data-vton-create-folder-dialog", 1)[0]

        self.assertIn("data-vton-save-outfit", page)
        self.assertIn("data-vton-open-saved-outfits", page)
        self.assertIn("data-vton-open-saved-outfits", closet_panel)
        self.assertEqual(page.count("data-vton-open-saved-outfits"), 2)
        self.assertIn("data-vton-save-outfit-dialog", page)
        self.assertIn("data-vton-saved-outfits-dialog", page)
        self.assertIn("data-vton-saved-outfits-list", page)
        self.assertNotIn("data-vton-saved-outfit-filter-occasion", page)
        self.assertNotIn("data-vton-saved-outfit-filter-weather", page)
        self.assertIn("data-vton-saved-outfit-filter-folder", page)
        self.assertIn("Se guardan en este navegador.", page)
        self.assertGreater(
            page.index("data-vton-saved-outfits-dialog"),
            page.index("data-vton-custom-status"),
        )

    def test_saved_outfit_cards_are_collapsible_without_a_tooltip(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        render = app_script.split(
            "const renderSavedOutfits = () => {",
            1,
        )[1].split("updateSavedOutfitCount();", 1)[0]

        self.assertIn('products.className = "saved-outfit-preview";', app_script)
        self.assertIn(
            'products.classList.add("saved-outfit-preview-images");',
            app_script,
        )
        self.assertIn('image.className = "saved-outfit-preview-image";', app_script)
        self.assertIn('image.referrerPolicy = "no-referrer";', app_script)
        self.assertIn('image.src = imageUrl;', app_script)
        self.assertIn('document.createElement("details")', render)
        self.assertIn('document.createElement("summary")', render)
        self.assertIn("card.open = expandedSavedOutfitIds.has(outfit.id);", render)
        self.assertIn('card.addEventListener("toggle"', render)
        self.assertNotIn('products.setAttribute("role", "tooltip");', render)
        self.assertNotIn('title.setAttribute("aria-describedby", products.id);', render)
        self.assertIn("display: grid;", styles.split(
            ".saved-outfit-card ul.saved-outfit-preview {", 1
        )[1].split("}", 1)[0])
        self.assertNotIn(".saved-outfit-card:hover ul.saved-outfit-preview", styles)
        self.assertNotIn(".saved-outfit-card-title:focus ~ ul.saved-outfit-preview", styles)
        self.assertNotIn(".saved-outfit-card:focus-within ul.saved-outfit-preview", styles)
        self.assertIn(".saved-outfit-card-title::before", styles)
        self.assertIn(
            '.saved-outfit-card[open] > .saved-outfit-card-title::before',
            styles,
        )
        self.assertIn(".saved-outfit-preview-image-item", styles)
        self.assertIn(".saved-outfit-preview-image {", styles)

    def test_saved_outfit_pieces_can_be_removed_individually(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        removal = app_script.split(
            "const removeSavedOutfitPiece = async (outfit, piece) =>",
            1,
        )[1].split("const renderSavedOutfits = () =>", 1)[0]

        self.assertIn('removePieceButton.textContent = "-";', app_script)
        self.assertIn(
            "removePieceButton.disabled = pieceCount <= 1;",
            app_script,
        )
        self.assertIn("product.product_url !== piece.product_url", removal)
        self.assertIn("garment.id !== piece.id", removal)
        self.assertIn('.from("user_saved_outfits")\n      .update({', removal)
        self.assertIn('.eq("user_id", account.user.id)', removal)
        self.assertIn('.eq("id", outfit.id)', removal)
        self.assertIn(
            "Cada conjunto debe conservar al menos una prenda.",
            removal,
        )
        self.assertIn(".saved-outfit-piece-remove:disabled", styles)

    def test_saved_garments_keep_image_and_category_when_rendered(self):
        page = renderizar_pagina({"view": "try-on"})
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn('value="upper_body"', page)
        self.assertIn('value="lower_body"', page)
        self.assertIn('value="dresses"', page)
        self.assertIn(
            'const category = tryOnCustomGarmentCategory?.value || "upper_body";',
            app_script,
        )
        self.assertIn("category,\n        image,", app_script)
        self.assertIn(
            "garment.category === category.value && garment.in_wardrobe",
            app_script,
        )
        self.assertIn(
            "const imageUrl = savedClosetGarmentImageUrls.get(garment.id);",
            app_script,
        )

    def test_page_renders_complete_sortable_and_selectable_catalog(self):
        page = renderizar_pagina(
            {
                "view": "catalog",
                "waist": "70",
                "hip": "96",
            }
        )
        catalog = page.split('data-garment-catalog', 1)[1].split("</section>", 1)[0]

        page_size = min(20, len(CATALOG_PRODUCTS))
        self.assertEqual(catalog.count("data-catalog-card"), page_size)
        self.assertEqual(len(CATALOG_PRODUCTS), len(WOMENSWEAR_PRODUCTS) + 6)
        self.assertEqual(catalog.count('class="catalog-image"'), page_size)
        self.assertEqual(
            catalog.count('class="catalog-product-link"'),
            page_size,
        )
        self.assertNotIn("catalog-image-placeholder", catalog)
        self.assertIn('value="price-asc">Precio: menor a mayor</option>', catalog)
        self.assertIn('value="price-desc">Precio: mayor a menor</option>', catalog)
        self.assertIn('value="fit-asc" selected>Mejor calce</option>', catalog)
        self.assertIn('value="fit-desc">Peor calce</option>', catalog)
        self.assertIn('<input type="checkbox" data-catalog-select', catalog)
        self.assertLess(
            catalog.index('class="catalog-product-media"'),
            catalog.index('class="catalog-card-selection-row"'),
        )
        self.assertLess(
            catalog.index('class="catalog-card-selection-row"'),
            catalog.index('class="catalog-item-info"'),
        )
        selection_row = catalog.split(
            'class="catalog-card-selection-row"', 1
        )[1].split("</div>", 1)[0]
        self.assertIn("catalog-select", selection_row)
        self.assertIn("catalog-fit-badge", selection_row)
        self.assertEqual(catalog.count("data-favorite-toggle"), page_size)
        self.assertIn('aria-pressed="false"', catalog)
        self.assertIn("data-catalog-search-form", catalog)
        self.assertIn("data-catalog-brand-filter", catalog)
        self.assertIn("data-catalog-min-price", catalog)
        self.assertIn("data-catalog-max-price", catalog)
        self.assertIn("data-catalog-try-on", catalog)
        self.assertIn("data-catalog-store-filter", catalog)
        for store in ("Paris", "Tricot", "Vestua"):
            self.assertIn(
                f'<option value="{store}">{store}</option>',
                catalog,
            )
        self.assertIn("disabled>Selecciona prendas para probarte</button>", catalog)
        self.assertIn("data-catalog-paris-size-dialog", catalog)
        self.assertIn("¿Qué talla desea llevarse?", catalog)
        self.assertNotIn("aria-describedby=\"catalog-paris-size-help\"", catalog)
        self.assertNotIn("data-catalog-paris-size-product", catalog)
        self.assertNotIn("Selecciona la talla que quieres probarte.", catalog)
        self.assertIn("data-catalog-paris-size-select", catalog)
        self.assertIn("data-catalog-paris-size-text", catalog)
        self.assertNotIn("Probar virtualmente", catalog)
        self.assertNotIn("consulta del 2026-10-29", catalog)
        self.assertNotIn(
            "El calce es una estimación con medidas de referencia",
            catalog,
        )
        self.assertIn("data-catalog-type-filter", catalog)
        self.assertIn("data-catalog-size-filter", catalog)
        self.assertIn('class="catalog-sidebar"', catalog)
        self.assertIn('data-catalog-filters-dialog', catalog)
        self.assertIn("data-catalog-open-filters", catalog)
        self.assertIn("data-catalog-apply-filters", catalog)
        self.assertIn("data-catalog-clear-filters", catalog)
        self.assertIn('data-catalog-view="5"', catalog)
        self.assertIn('data-catalog-view="3"', catalog)
        self.assertIn('data-catalog-view="2"', catalog)
        self.assertIn('data-catalog-page-size="20"', catalog)
        self.assertIn('data-catalog-previous disabled', catalog)
        self.assertIn(
            f"Página 1 de {(len(CATALOG_PRODUCTS) + 19) // 20}",
            catalog,
        )
        self.assertLess(
            catalog.index("data-catalog-result-count"),
            catalog.index("data-catalog-items"),
        )
        self.assertNotIn("Productos e imágenes se consultan en las tiendas enlazadas", catalog)
        self.assertNotIn('data-catalog-card hidden', catalog)
        for store in ("Tricot", "Paris"):
            sample = next(
                product for product in WOMENSWEAR_DATA["products"]
                if product["store"] == store
                and (
                    store != "Paris"
                    or product.get("available_sizes")
                )
            )
            matching_page = _catalog_page_data({"search": sample["title"]})
            self.assertIn(
                f'<a class="catalog-product-link" href="{escape(sample["url"], quote=True)}"',
                matching_page["cards"],
            )
            self.assertIn(
                f'src="{escape(sample["image_url"], quote=True)}"',
                matching_page["cards"],
            )
            self.assertIn(f"Ver ficha en {store}", matching_page["cards"])
            self.assertIn(
                'data-cart-add\n          aria-label=',
                matching_page["cards"],
            )
            self.assertNotIn("data-cart-add-open", matching_page["cards"])
            self.assertIn(
                '<svg aria-hidden="true" viewBox="0 0 24 24" focusable="false">',
                matching_page["cards"],
            )
            self.assertIn(
                f'aria-label="Añadir {escape(sample["title"], quote=True)} al carrito"',
                matching_page["cards"],
            )
            self.assertIn(
                'class="catalog-cart-add-label">Añadir al carrito</span>',
                matching_page["cards"],
            )
            self.assertIn('data-catalog-quantity', matching_page["cards"])
            if store == "Paris":
                self.assertIn(
                    '<select data-catalog-size-choice required>',
                    matching_page["cards"],
                )
                self.assertNotIn("Tallas disponibles:", matching_page["cards"])
                for size in sample["available_sizes"]:
                    self.assertIn(
                        f'<option value="{escape(size, quote=True)}">{escape(size)}</option>',
                        matching_page["cards"],
                    )
            else:
                self.assertIn(
                    'data-catalog-size-choice required',
                    matching_page["cards"],
                )
        vestua_product = next(
            product for product in CATALOG_PRODUCTS
            if product not in WOMENSWEAR_PRODUCTS
        )
        vestua_page = _catalog_page_data({"search": vestua_product.titulo})
        self.assertIn(
            f'data-catalog-id="{escape(vestua_product.id, quote=True)}"',
            vestua_page["cards"],
        )
        self.assertNotIn("data-catalog-quantity", vestua_page["cards"])
        self.assertNotIn("data-catalog-size-choice", vestua_page["cards"])
        self.assertIn("Añadir al carrito", vestua_page["cards"])
        self.assertIn('data-cart-add', vestua_page["cards"])
        self.assertIn("referencia de matriz para", catalog)
        self.assertNotIn("Explora tiendas de ropa de mujer en Chile", catalog)
        self.assertNotIn('class="catalog-shops"', catalog)
        self.assertNotIn("data-catalog-compare", catalog)
        self.assertNotIn("data-catalog-comparison", catalog)
        self.assertIn("catalog-selection-bar", catalog)

    def test_favorites_page_and_user_menu_entry_are_rendered(self):
        catalog_page = renderizar_pagina({"view": "catalog"})
        favorites_page = renderizar_pagina({"view": "favorites"})
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn('href="/?view=favorites"', catalog_page)
        self.assertIn("data-profile-favorites", catalog_page)
        self.assertIn(
            '<section id="favorites-panel" data-page-panel="favorites">',
            favorites_page,
        )
        self.assertIn("<h1>Favoritos</h1>", favorites_page)
        self.assertIn("data-favorites-list", favorites_page)
        self.assertIn(
            'class="catalog-grid favorites-grid" data-favorites-list\n'
            '          data-view="5"',
            favorites_page,
        )
        self.assertIn('"calce-favorite-products"', app_script)
        self.assertIn("createCartButton", app_script)
        self.assertIn("available_sizes", app_script)
        self.assertIn("data-catalog-size-choice", app_script)
        self.assertIn("updateParisSizeSelect(sizeSelect);", app_script)
        self.assertIn("const getParisSizeFitContext =", app_script)
        self.assertIn("parisSizeFitContextCache?.cacheKey === cacheKey", app_script)
        self.assertIn(
            "getParisSizeFitDescription(option.value, context)",
            app_script,
        )
        self.assertIn(
            "fitContext.descriptions.set(normalizedLabel, description)",
            app_script,
        )
        self.assertIn("Sin equivalencia de medidas", app_script)
        self.assertIn("Podría quedar holgada", app_script)
        self.assertIn('if (product.store !== "Paris") info.append(size);', app_script)
        self.assertNotIn("info.append(store, title, size, price, fit)", app_script)
        self.assertIn("profileFavoritesLink.hidden = !user", app_script)

    def test_catalog_search_and_pagination_cover_the_full_snapshot(self):
        first_page = _catalog_page_data({"sort": "fit-asc"})
        second_page = _catalog_page_data({"sort": "fit-asc", "page": "1"})
        first_ids = set(re.findall(r'data-catalog-id="([^"]+)"', first_page["cards"]))
        second_ids = set(re.findall(r'data-catalog-id="([^"]+)"', second_page["cards"]))
        target = next(
            product for product in WOMENSWEAR_DATA["products"]
            if product["store"] == "Paris"
        )
        search_result = _catalog_page_data(
            {"search": target["title"], "type": target["type"]}
        )

        self.assertEqual(first_page["total"], len(CATALOG_PRODUCTS))
        self.assertEqual(first_page["pages"], (len(CATALOG_PRODUCTS) + 19) // 20)
        self.assertEqual(first_page["cards"].count("data-catalog-card"), 20)
        self.assertEqual(second_page["page"], 1)
        self.assertTrue(first_ids.isdisjoint(second_ids))
        self.assertGreaterEqual(search_result["total"], 1)
        self.assertIn(target["url"], search_result["cards"])

    def test_catalog_search_matches_all_whole_words_without_substrings(self):
        search_result = _catalog_page_data({"search": "bata"})
        result_titles = set(re.findall(r"<h3>(.*?)</h3>", search_result["cards"]))
        expected_titles = {
            product.titulo
            for product in CATALOG_PRODUCTS
            if re.search(
                r"\bbata\b",
                servidor.CATALOG_SEARCH_TEXT_BY_URL[product.url],
            )
        }

        self.assertEqual(search_result["total"], len(expected_titles))
        self.assertEqual(result_titles, expected_titles)
        self.assertFalse(any("corbata" in title.casefold() for title in result_titles))

    def test_catalog_garment_filter_uses_search_matching(self):
        filtered_by_type = _catalog_page_data({"type": "Buzo"})
        searched_by_type = _catalog_page_data({"search": "Buzo"})

        self.assertEqual(filtered_by_type["total"], searched_by_type["total"])
        self.assertEqual(filtered_by_type["cards"], searched_by_type["cards"])

    def test_catalog_store_filter_limits_products_and_preserves_choice(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        for store in ("Paris", "Tricot", "Vestua"):
            with self.subTest(store=store):
                result = _catalog_page_data({"store": store})
                card_stores = set(
                    re.findall(r'data-catalog-store="([^"]+)"', result["cards"])
                )
                page = renderizar_pagina({"view": "catalog", "store": store})

                self.assertGreater(result["total"], 0)
                self.assertTrue(card_stores)
                self.assertEqual(card_stores, {store})
                self.assertIn(
                    f'<option value="{store}" selected>{store}</option>',
                    page,
                )
                self.assertIn(
                    f'<input type="hidden" name="store" value="{store}">',
                    page,
                )

        self.assertIn('params.set("store", storeFilter.value)', app_script)
        self.assertIn(
            '"search", "store", "type", "size", "brand", "min_price", "max_price",\n'
            '        "budget",',
            app_script,
        )
        self.assertIn('params.set("budget", budgetFilter.value)', app_script)

    def test_catalog_budget_shows_individual_items_or_affordable_outfits(self):
        budget = 55_000
        upper_prices = sorted(
            product.precio_clp
            for product in CATALOG_PRODUCTS
            if servidor._virtual_try_on_category(product) == "upper_body"
            and servidor._normalize_search_text(product.tipo_prenda)
            not in servidor.BUDGET_OUTFIT_EXCLUDED_UPPER_TYPES
            and product.precio_clp is not None
        )
        lower_prices = sorted(
            product.precio_clp
            for product in CATALOG_PRODUCTS
            if servidor._virtual_try_on_category(product) == "lower_body"
            and product.precio_clp is not None
        )
        expected_outfits = sum(
            bisect_right(lower_prices, budget - price)
            for price in upper_prices
        )

        outfits = _catalog_page_data({
            "budget": str(budget),
            "budget_format": "outfits",
        })
        outfit_totals = [
            int(value)
            for value in re.findall(
                r'data-catalog-budget-total="(\d+)"',
                outfits["cards"],
            )
        ]
        individual_count = sum(
            product.precio_clp is not None and product.precio_clp <= budget
            for product in CATALOG_PRODUCTS
        )
        individuals = _catalog_page_data({"budget": str(budget)})

        self.assertEqual(outfits["item_unit"], "sets")
        self.assertEqual(outfits["total"], expected_outfits)
        self.assertEqual(
            len(outfit_totals),
            min(expected_outfits, servidor.CATALOG_PAGE_SIZE),
        )
        self.assertEqual(outfit_totals, sorted(outfit_totals))
        self.assertTrue(all(total <= budget for total in outfit_totals))
        self.assertNotIn("data-catalog-card", outfits["cards"])
        self.assertEqual(individuals["item_unit"], "products")
        self.assertEqual(individuals["total"], individual_count)
        self.assertTrue(
            all(
                int(price) <= budget
                for price in re.findall(
                    r'data-catalog-price="(\d+)"',
                    individuals["cards"],
                )
            )
        )

    def test_catalog_set_format_requires_a_budget(self):
        data = _catalog_page_data({"budget_format": "outfits"})

        self.assertEqual(data["total"], 0)
        self.assertEqual(data["cards"], "")
        self.assertIn("Ingresa un presupuesto", data["result_text"])

    def test_try_on_product_tooltip_cannot_block_product_selection(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn('tooltip.style.pointerEvents = "none";', app_script)
        self.assertIn('row.className = "try-on-product-row";', app_script)
        self.assertIn(
            'row.addEventListener("pointerleave", hideTryOnGarmentTooltip);',
            app_script,
        )

    def test_catalog_size_filter_limits_products_and_preserves_selection(self):
        size = next(product.talla for product in CATALOG_PRODUCTS if product.talla)
        filtered = _catalog_page_data({"size": size})
        catalog_page = renderizar_pagina({"view": "catalog", "size": size})
        card_sizes = re.findall(r'data-catalog-size="([^"]+)"', filtered["cards"])
        expected_total = sum(product.talla == size for product in CATALOG_PRODUCTS)

        self.assertEqual(filtered["total"], expected_total)
        self.assertTrue(card_sizes)
        self.assertTrue(all(card_size == size for card_size in card_sizes))
        self.assertIn(
            f'<option value="{escape(size, quote=True)}" selected>{escape(size)}</option>',
            catalog_page,
        )

    def test_catalog_brand_and_price_filters_combine(self):
        target = next(
            product for product in CATALOG_PRODUCTS
            if product.marca and product.precio_clp is not None
        )
        price = str(target.precio_clp)
        filtered = _catalog_page_data(
            {"brand": target.marca, "min_price": price, "max_price": price}
        )
        catalog_page = renderizar_pagina(
            {
                "view": "catalog",
                "brand": target.marca,
                "min_price": price,
                "max_price": price,
            }
        )

        self.assertIn(target.url, filtered["cards"])
        self.assertTrue(
            all(
                item.marca == target.marca and item.precio_clp == target.precio_clp
                for item in CATALOG_PRODUCTS
                if item.url in re.findall(
                    r'href="([^"]+)"', filtered["cards"]
                )
            )
        )
        self.assertIn(
            f'<option value="{escape(target.marca, quote=True)}" selected>',
            catalog_page,
        )
        self.assertIn(f'data-catalog-min-price value="{price}"', catalog_page)
        self.assertIn(f'data-catalog-max-price value="{price}"', catalog_page)
        self.assertIn('step="1" data-catalog-min-price', catalog_page)

    def test_catalog_reuses_fit_recommendations_for_the_same_profile(self):
        query = {
            "bust": "103.5",
            "waist": "77.25",
            "hip": "101.75",
            "preference": "loose",
            "search": "blusa",
        }
        first_result = _catalog_page_data(query)
        hits_before_repeat = _catalog_recommendations.cache_info().hits

        repeated_result = _catalog_page_data(query)

        self.assertEqual(repeated_result, first_result)
        self.assertEqual(
            _catalog_recommendations.cache_info().hits,
            hits_before_repeat + 1,
        )

    def test_catalog_badge_uses_home_waist_and_hip_for_fit_diagnosis(self):
        page = _catalog_page_data(
            {"bust": "90", "waist": "70", "hip": "96"}
        )
        first_id = re.search(r'data-catalog-id="([^"]+)"', page["cards"]).group(1)
        product = next(product for product in CATALOG_PRODUCTS if product.id == first_id)
        reference, _ = _reference_for_listing(product)
        profile = PerfilMedidas(busto=90, cintura=70, cadera=96)
        expected = CALCULATOR.calcular(reference, profile)

        self.assertIn(
            f'data-catalog-fit-badge="{expected.diagnostico.etiqueta}"',
            page["cards"],
        )
        self.assertIn(
            f'class="catalog-fit-badge {expected.diagnostico.clase_css}"',
            page["cards"],
        )
        self.assertIn('data-catalog-bust="90.0 cm"', page["cards"])

    def test_paris_catalog_cards_hide_per_garment_sizing_text_but_keep_selector(self):
        paris_product = next(
            product for product in WOMENSWEAR_DATA["products"]
            if product["store"] == "Paris"
            and "S" in product.get("available_sizes", [])
        )
        query = {
            "search": paris_product["title"],
            "bust": "87",
            "waist": "68",
            "hip": "95",
        }

        cards = _catalog_page_data(query)["cards"]

        self.assertIn('<select data-catalog-size-choice required>', cards)
        self.assertNotIn("Tallas disponibles:", cards)
        self.assertNotIn("Talla recomendada:", cards)
        self.assertNotIn("Talla óptima:", cards)
        self.assertNotIn('<span class="catalog-fit">', cards)

    def test_wizard_can_finish_into_catalog_with_measurements_and_fit_preference(self):
        wizard_page = renderizar_pagina({"wizard_step": "3"})
        self.assertRegex(
            wizard_page,
            r'<button class="matices-button matices-button-primary" type="submit"\s+'
            r'name="view" value="catalog">Salir</button>',
        )

        query = {
            "view": "catalog",
            "bust": "90",
            "waist": "74",
            "hip": "100",
            "preference": "loose",
        }
        catalog_page = renderizar_pagina(query)
        cards = _catalog_page_data(query)
        first_id = re.search(
            r'data-catalog-id="([^"]+)"', cards["cards"]
        ).group(1)
        product = next(item for item in CATALOG_PRODUCTS if item.id == first_id)
        reference, _ = _reference_for_listing(product)
        profile = PerfilMedidas(busto=90, cintura=74, cadera=100)
        expected = CALCULATOR.calcular(reference, profile, "loose")

        self.assertIn('id="garment-catalog" data-garment-catalog', catalog_page)
        self.assertIn(
            f'data-catalog-fit-badge="{expected.diagnostico.etiqueta}"',
            cards["cards"],
        )
        self.assertIn('data-catalog-bust="90.0 cm"', cards["cards"])

    def test_catalog_navigation_syncs_current_wizard_measurements(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("const syncCatalogLinkMeasurements = () =>", app_script)
        self.assertIn('url.searchParams.set(name, value)', app_script)
        self.assertIn('url.searchParams.delete(name)', app_script)
        self.assertIn(
            'field.addEventListener("input", () => {\n'
            '      syncCatalogLinkMeasurements();',
            app_script,
        )

    def test_catalog_search_stays_outside_sticky_header(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("if (searchForm && catalogViewActive)", app_script)
        self.assertIn('searchForm.classList.add("catalog-search-form--catalog")', app_script)
        self.assertNotIn("stickyHeader.prepend(searchForm)", app_script)
        self.assertNotIn("catalog-search-form--nav", app_script)
        self.assertNotIn("infoLink.after(searchForm)", app_script)

    def test_mobile_catalog_filters_include_sort_and_view_controls(self):
        page = renderizar_pagina({"view": "catalog"})
        catalog = page.split('data-garment-catalog', 1)[1].split("</section>", 1)[0]
        filter_dialog = catalog.split(
            'data-catalog-filters-dialog', 1
        )[1].split("</dialog>", 1)[0]
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn('data-catalog-display-options hidden', filter_dialog)
        self.assertLess(
            filter_dialog.index("data-catalog-display-options"),
            filter_dialog.index('class="catalog-sidebar"'),
        )
        self.assertIn('window.matchMedia("(max-width: 760px)")', app_script)
        self.assertIn("displayOptions.append(sortLabel, viewControls)", app_script)
        self.assertIn("sortPlaceholder.after(sortLabel)", app_script)
        self.assertIn("viewPlaceholder.after(viewControls)", app_script)

    def test_catalog_search_heading_is_half_size_without_changing_catalog_title(self):
        searched_page = renderizar_pagina(
            {"view": "catalog", "search": "bata"}
        )
        catalog_page = renderizar_pagina({"view": "catalog"})
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn(
            'class="page-title catalog-heading-title catalog-heading-title--search"',
            searched_page,
        )
        self.assertIn('class="page-title catalog-heading-title"', catalog_page)
        self.assertIn(
            ".catalog-heading-title--search { font-size: clamp(15px, 2vw, 23px); }",
            styles,
        )
        self.assertIn(
            'heading.classList.toggle(\n      "catalog-heading-title--search",',
            app_script,
        )

    def test_photo_step_offers_device_camera_and_image_picker(self):
        page = renderizar_pagina({})
        photo_step = page.split(
            'data-wizard-panel="1"', 1
        )[1].split('data-wizard-panel="2"', 1)[0]

        self.assertIn('<div class="wizard-step-heading">', photo_step)
        self.assertIn('<span class="eyebrow">Paso 1</span>', photo_step)
        self.assertIn(
            '<h2 id="wizard-photo-title">Toma o selecciona una foto</h2>',
            photo_step,
        )
        self.assertLess(
            photo_step.index('class="wizard-step-heading"'),
            photo_step.index('class="matices-photo-panel"'),
        )
        self.assertIn(
            '<div class="matices-photo-actions" data-photo-actions>',
            photo_step,
        )
        self.assertIn('data-photo-drop-zone', photo_step)
        self.assertIn("O arrastra una imagen aquí.", photo_step)
        self.assertNotIn(
            "Para continuar al Probador, la foto se guarda temporalmente",
            photo_step,
        )
        self.assertIn("data-camera-open>Tomar foto</button>", photo_step)
        self.assertIn("<span>Elegir foto</span>", photo_step)
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        self.assertIn(".matices-photo-actions[hidden] { display: none; }", styles)
        self.assertIn(".matices-photo-panel.is-drag-over", styles)
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn('photoDropZone?.addEventListener("drop"', app_script)
        self.assertIn('candidate.type.startsWith("image/")', app_script)
        self.assertIn(
            "font-size: clamp(10px, 3vw, 20px);",
            styles,
        )
        self.assertIn('data-camera-panel hidden', photo_step)
        self.assertIn(
            'id="matices-camera-video" class="matices-camera-preview" '
            'autoplay playsinline muted',
            photo_step,
        )
        self.assertIn('data-camera-capture>Capturar foto</button>', photo_step)
        self.assertIn('accept="image/*"', photo_step)
        self.assertIn(
            'class="matices-preview-remove" type="button" data-photo-remove',
            photo_step,
        )
        self.assertIn('aria-label="Eliminar imagen"', photo_step)
        self.assertNotIn('id="matices-remember-row"', photo_step)
        self.assertNotIn("Guardar foto", photo_step)
        self.assertNotIn(
            "Con una cuenta iniciada, la foto, las medidas y la paleta",
            photo_step,
        )
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("Análisis listo. Revisa el resumen de paleta y medidas.", app_script)
        self.assertIn("photoActions.hidden = true;", app_script)
        self.assertIn("photoActions.hidden = false;", app_script)
        self.assertIn("indexedDB.open(rememberedPhotoDatabase, 1)", app_script)
        self.assertIn("restoreRememberedPhoto();", app_script)
        self.assertIn("No se pudo recuperar la foto guardada.", app_script)
        self.assertIn("No se pudo borrar la foto guardada.", app_script)
        self.assertNotIn("Foto lista. Presiona Siguiente para analizarla.", app_script)
        self.assertNotIn(
            "Foto recuperada de tu cuenta y guardada en este navegador.",
            app_script,
        )
        self.assertNotIn(
            "Medidas y paleta guardadas de forma privada en Supabase.",
            app_script,
        )
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        self.assertIn("aspect-ratio: 10 / 4;", styles)
        self.assertIn("object-fit: contain;", styles)

    def test_saved_calce_photos_show_tooltips_and_can_be_named_in_dialog(self):
        page = renderizar_pagina({})
        photo_step = page.split(
            'data-wizard-panel="1"', 1
        )[1].split('data-wizard-panel="2"', 1)[0]
        summary_step = page.split(
            'data-wizard-panel="3"', 1
        )[1].split('data-account-panel', 1)[0]
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        schema = (ROOT / "supabase" / "schema.sql").read_text(encoding="utf-8")

        self.assertLess(
            photo_step.index('class="calce-saved-photos"'),
            photo_step.index('id="wizard-photo-title"'),
        )
        self.assertIn("data-calce-saved-photos-select", photo_step)
        self.assertIn("data-calce-saved-photos-status", photo_step)
        self.assertNotIn("data-calce-saved-photos-list", photo_step)
        self.assertIn(
            'savedCalcePhotosSelect?.addEventListener("change", async () => {',
            app_script,
        )
        self.assertIn(
            "data-calce-open-save-dialog>Guardar</button>",
            summary_step,
        )
        self.assertIn(
            '<button class="matices-button matices-button-primary" type="button"\n'
            '                  data-calce-open-save-dialog>Guardar</button>',
            summary_step,
        )
        self.assertIn(">Salir</button>", summary_step)
        self.assertNotIn('type="checkbox"', summary_step)
        summary_panel = summary_step.split("</section>\n        </form>", 1)[0]
        self.assertNotIn("Guardar Datos", summary_panel)
        self.assertNotIn("data-calce-photo-name", summary_panel)
        self.assertNotIn("Nombre de la foto", summary_panel)
        self.assertIn("data-calce-save-dialog", page)
        self.assertIn("¿Qué nombre le desea colocar a estos datos?", page)
        self.assertIn("data-calce-photo-name", page)
        self.assertIn(
            'data-calce-save-photo-button>Guardar</button>',
            page,
        )
        self.assertNotIn(
            "está lista con su foto, medidas y paleta guardadas.",
            app_script,
        )
        self.assertIn('from("user_calce_photos")', app_script)
        self.assertIn('.select("photo_name")', app_script)
        self.assertIn("normalizeCalcePhotoName(photo.photo_name)", app_script)
        self.assertIn(
            "Ya existe un dato guardado con ese nombre. Elige otro.",
            app_script,
        )
        self.assertIn(
            'calceSaveForm?.addEventListener("submit", async event => {',
            app_script,
        )
        self.assertNotIn("if (saveCalcePhotoCheckbox?.checked)", app_script)
        self.assertIn(
            "No se pudieron cargar los datos guardados. Inténtalo nuevamente más tarde.",
            app_script,
        )
        self.assertNotIn(
            "`No se pudieron cargar las fotos guardadas: ${error.message}`",
            app_script,
        )
        self.assertIn("createSignedUrl(record.photo_path, 3600)", app_script)
        self.assertIn("color_palette: currentPalette", app_script)
        self.assertIn(
            ".calce-saved-photo-picker-option:hover",
            styles,
        )
        self.assertIn(
            ".calce-saved-photo-picker-option:focus-visible",
            styles,
        )
        self.assertIn('setAttribute("role", "combobox")', app_script)
        self.assertIn('setAttribute("role", "listbox")', app_script)
        self.assertIn("create table if not exists public.user_calce_photos", schema)
        self.assertIn("user_calce_photos_user_name_unique_idx", schema)
        self.assertIn("alter table public.user_calce_photos enable row level security", schema)
        self.assertIn("Users can read their own Calce photos", schema)
        self.assertIn("default_calce_photo_id: photo.id", app_script)
        self.assertIn("...userMetadata,", app_script)
        self.assertIn(
            'card.className = "saved-calce-profile-card saved-calce-profile-create";',
            app_script,
        )
        self.assertIn('card.href = "/?view=home";', app_script)
        self.assertIn(".saved-calce-profile-default-button", styles)
        self.assertIn(".saved-calce-profile-create-icon", styles)

    def test_home_wizard_is_embedded_in_page_not_a_floating_dialog(self):
        page = renderizar_pagina({})

        self.assertIn(
            '<section id="style-wizard" class="style-wizard"',
            page,
        )
        self.assertNotIn('<dialog id="style-wizard"', page)
        self.assertNotIn("data-wizard-reopen", page)

    def test_recommendation_factors_are_visible_and_not_collapsible_in_info(self):
        page = renderizar_pagina({"view": "info"})
        info_panel = page.split('<section id="info-panel"', 1)[1].split(
            '<section id="catalog-panel"', 1
        )[0]

        self.assertIn(
            '<h2 id="recommendation-factors-title">'
            "Detrás de cada recomendación</h2>",
            info_panel,
        )
        self.assertIn(
            'class="fit-info-panel fit-info-recommendation-factors"',
            info_panel,
        )
        self.assertIn('class="variable-grid"', info_panel)
        self.assertEqual(info_panel.count('<article class="variable">'), 14)
        self.assertNotIn("<details", info_panel)
        self.assertNotIn('class="variable-details"', info_panel)
        for impact in ("muy-alto", "alto", "medio"):
            self.assertIn(f'class="impact {impact}"', info_panel)
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        for impact in ("muy-alto", "alto", "medio", "bajo"):
            self.assertIn(f".impact.{impact}", styles)

    def test_mobile_size_table_explains_horizontal_scroll_and_is_keyboard_accessible(self):
        page = renderizar_pagina({"view": "info"})

        self.assertIn(
            '<p class="fit-info-table-hint">'
            "Desliza la tabla horizontalmente para ver todas las medidas.</p>",
            page,
        )
        self.assertIn(
            'class="table-scroll" role="region" tabindex="0"',
            page,
        )
        self.assertIn(
            'aria-label="Tabla de tallas; desplaza horizontalmente para ver todas las columnas"',
            page,
        )

    def test_wizard_measurement_step_precedes_summary_step(self):
        page = renderizar_pagina(
            {
                "view": "home",
                "wizard_step": "3",
                "bust": "90",
                "waist": "74",
                "hip": "100",
            }
        )
        wizard = page.split('id="style-wizard"', 1)[1].split("</form>", 1)[0]
        photo_step = wizard.split('data-wizard-panel="1"', 1)[1].split(
            'data-wizard-panel="2"', 1
        )[0]
        measurement_step = wizard.split('data-wizard-panel="2"', 1)[1].split(
            'data-wizard-panel="3"', 1
        )[0]
        summary_step = wizard.split('data-wizard-panel="3"', 1)[1]
        summary_actions = summary_step.split(
            '<div class="wizard-step-actions">', 1
        )[1].split("</div>", 1)[0]

        self.assertIn('<div class="wizard-step-topline">', photo_step)
        self.assertLess(
            photo_step.index('class="wizard-step-actions"'),
            photo_step.index('class="matices-photo-panel"'),
        )
        self.assertLess(
            measurement_step.index('class="wizard-step-actions"'),
            measurement_step.index('class="wizard-filters"'),
        )
        self.assertLess(
            summary_step.index('class="wizard-step-actions"'),
            summary_step.index('class="wizard-summary"'),
        )
        self.assertIn('aria-valuemax="3"', page)
        self.assertNotIn('wizard-palette-title', wizard)
        self.assertNotIn('id="matices-result"', wizard)
        self.assertNotIn("Tu paleta recomendada", summary_step)
        self.assertNotIn("Paso 2 de 3", summary_step)
        self.assertNotIn(
            "Revisa tu paleta y las tallas estimadas según tus medidas.",
            summary_step,
        )
        self.assertIn('<span class="eyebrow">Paso 1</span>', photo_step)
        self.assertIn('<span class="eyebrow">Paso 2</span>', measurement_step)
        self.assertIn('<span class="eyebrow">Paso 3</span>', summary_step)
        self.assertIn('<h2 id="wizard-summary-title">Resumen</h2>', summary_step)
        self.assertIn("Medidas corporales", measurement_step)
        self.assertNotIn('class="remember-me"', measurement_step)
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("Medidas guardadas en este navegador.", app_script)
        self.assertIn('name="waist"', measurement_step)
        self.assertIn('data-wizard-next="3">Siguiente</button>', measurement_step)
        self.assertIn(">Volver</button>", measurement_step)
        for measurement in ("bust", "waist", "hip"):
            self.assertRegex(
                measurement_step,
                rf'name="{measurement}"[^>]*value="">',
            )
        home_link = page.split('id="home-link"', 1)[1].split(">", 1)[0]
        for measurement in ("bust", "waist", "hip", "wizard_step"):
            self.assertNotIn(f"{measurement}=", home_link)
        self.assertIn(
            "rememberCheckbox.checked && !isFreshTuCalceEntry",
            app_script,
        )
        self.assertIn("if (!isFreshTuCalceEntry)", app_script)
        self.assertIn(">Volver</button>", summary_step)
        self.assertIn(">Volver</button>", summary_actions)
        self.assertIn(">Salir</button>", summary_actions)
        self.assertLess(
            summary_actions.index(">Volver</button>"),
            summary_actions.index("data-calce-open-save-dialog>Guardar</button>"),
        )
        self.assertLess(
            summary_actions.index("data-calce-open-save-dialog>Guardar</button>"),
            summary_actions.index(">Salir</button>"),
        )
        self.assertNotIn("Elige los colores que usarías", summary_step)
        self.assertNotIn('name="preferred_color"', summary_step)
        self.assertNotIn("Prendas más recomendadas", summary_step)
        self.assertNotIn('class="wizard-recommendations"', summary_step)
        self.assertNotIn('class="results-panel"', summary_step)
        self.assertNotIn('name="waist"', summary_step)
        self.assertNotIn('name="preference"', summary_step)
        self.assertNotIn('name="category"', summary_step)
        self.assertNotIn('name="brand"', summary_step)
        self.assertNotIn("¿Cómo te gusta el calce?", summary_step)
        self.assertNotIn("Estándar / cómodo", summary_step)
        self.assertNotIn(">Todas</button>", summary_step)
        self.assertNotIn(">Arriba</button>", summary_step)
        self.assertNotIn(">Abajo</button>", summary_step)
        self.assertNotIn("Tipo de prenda", summary_step)
        self.assertNotIn("Marca", summary_step)
        self.assertIn('data-palette-summary', summary_step)
        self.assertIn('data-size-summary', summary_step)
        self.assertNotIn("<details", summary_step)
        self.assertNotIn("<summary>", summary_step)
        self.assertIn("2 · Medidas", page)
        self.assertIn("3 · Resumen", page)
        self.assertNotIn("Prendas a explorar", summary_step)
        self.assertIn(">Salir</button>", page)
        self.assertNotIn(
            "Al continuar, el catálogo usará tus medidas para estimar", summary_step
        )
        self.assertNotIn("Abrir catálogo completo", page)
        self.assertNotIn("Talla(s) según tabla estándar", page)
        self.assertNotIn("14 detalles que cambian el calce", page)
        self.assertIn(
            '<section class="results-panel wizard-page-results" '
            'aria-label="Resultados de calce" hidden>',
            page,
        )
        self.assertIn("Marcas con mejor coincidencia", page)

    def test_wizard_step_three_query_opens_summary_after_measurements(self):
        page = renderizar_pagina({"wizard_step": "3"})

        self.assertIn('<input type="hidden" name="wizard_step" value="3">', page)
        self.assertIn('data-wizard-panel="2"', page)
        self.assertIn('data-wizard-panel="3"', page)

    def test_mobile_app_navigation_links_main_views_and_account_settings(self):
        home_page = renderizar_pagina({})
        profile_page = renderizar_pagina({"view": "profile"})

        def mobile_navigation(page):
            start = page.index('<nav class="mobile-app-nav"')
            end = page.index("</nav>", start) + len("</nav>")
            return page[start:end]

        home_navigation = mobile_navigation(home_page)
        profile_navigation = mobile_navigation(profile_page)
        labels = [
            item.split("<span>", 1)[1].split("</span>", 1)[0]
            for item in home_navigation.split("<a ")[1:]
        ]

        self.assertEqual(
            ["Home", "Catálogo", "Tu Calce", "Probador", "Cuenta", "Info"],
            labels,
        )
        self.assertIn('href="/?view=storefront" aria-current="page"', home_navigation)
        self.assertIn('href="/?view=catalog&amp;preference=regular"', home_navigation)
        self.assertIn('href="/?view=home"', home_navigation)
        self.assertIn('href="/?view=try-on"', home_navigation)
        self.assertIn('href="/?view=info"', home_navigation)
        self.assertIn(
            'href="/?view=profile" aria-current="page"',
            profile_navigation,
        )
        self.assertIn('aria-label="Cuenta, ajustes de cuenta"', profile_navigation)

    def test_account_menu_uses_profile_identity_and_sections(self):
        page = renderizar_pagina({"view": "profile"})
        account_menu = page.split(
            '<aside class="profile-account-menu"', 1
        )[1].split("</aside>", 1)[0]
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn("data-profile-account-avatar", account_menu)
        self.assertIn("data-profile-account-name>Mi Perfil</strong>", account_menu)
        self.assertIn("data-profile-account-email", account_menu)
        self.assertIn('data-profile-tab="account"', account_menu)
        self.assertIn('data-profile-tab="payment"', account_menu)
        self.assertIn('data-profile-tab="address"', account_menu)
        self.assertIn('href="/?view=favorites"', account_menu)
        self.assertIn("<span>Favoritos</span>", account_menu)
        self.assertIn('href="/?view=home"', account_menu)
        self.assertIn("<span>Tu Calce</span>", account_menu)
        self.assertIn("data-open-saved-calce-profiles", account_menu)
        self.assertIn("<span>Perfiles Guardados</span>", account_menu)
        self.assertEqual(
            account_menu.count('class="profile-account-menu-icon"'),
            6,
        )
        self.assertIn('class="profile-account-signout"', account_menu)
        self.assertIn(
            'document.querySelectorAll(\n    "[data-open-saved-calce-profiles]"',
            app_script,
        )
        self.assertEqual(page.count("data-supabase-sign-out"), 2)
        self.assertIn("updateProfileAccountIdentity(", app_script)
        self.assertIn('document.querySelectorAll("[data-supabase-sign-out]")', app_script)

    def test_android_profile_avatar_navigates_to_account_without_dropdown(self):
        app_page = renderizar_pagina(
            {"view": "storefront", "source": "android-app"}
        )
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        avatar_handler = app_script.split(
            'profileMenuSummary?.addEventListener("click", event => {',
            1,
        )[1].split("});", 1)[0]

        self.assertIn(
            'href="/?view=storefront&amp;source=android-app"',
            app_page,
        )
        self.assertIn('const isAndroidAppLaunch = initialPageQuery.get("source") === "android-app";', app_script)
        self.assertIn(
            'window.sessionStorage.setItem("calce-android-app", "true");',
            app_script,
        )
        self.assertIn("event.preventDefault();", avatar_handler)
        self.assertIn('accountUrl.searchParams.set("view", "profile");', avatar_handler)
        self.assertIn('accountUrl.searchParams.set("source", "android-app");', avatar_handler)
        self.assertIn('accountUrl.hash = "profile-account-data";', avatar_handler)
        self.assertIn("window.location.assign(accountUrl.href);", avatar_handler)
        self.assertIn(
            ".profile-menu--account-link .profile-menu-content { display: none; }",
            styles,
        )

    def test_mobile_account_sections_open_separately_and_return_to_menu(self):
        page = renderizar_pagina({"view": "profile"})
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")

        self.assertIn('class="profile-page-layout" data-profile-page-layout', page)
        self.assertEqual(page.count("data-profile-menu-back"), 3)
        self.assertIn(
            'data-profile-menu-back>← Menú de Cuenta</button>',
            page,
        )
        self.assertIn('showSection: true', app_script)
        self.assertIn('profilePageLayout?.classList.remove("is-section-open");', app_script)
        self.assertIn('"#profile-account-data"', app_script)
        self.assertIn(
            ".profile-page-layout.is-section-open .profile-account-menu "
            "{ display: none; }",
            styles,
        )
        self.assertIn(
            ".profile-page-layout:not(.is-section-open) .profile-page-content "
            "{ display: none; }",
            styles,
        )
        self.assertIn(".profile-section-back { display: inline-flex; }", styles)

    def test_supabase_account_controls_and_row_security_schema_are_present(self):
        page = renderizar_pagina({})
        schema = (ROOT / "supabase" / "schema.sql").read_text(encoding="utf-8")

        sign_in_position = page.index('data-open-account="sign-in"')
        sign_up_position = page.index('data-open-account="sign-up"')
        self.assertLess(sign_in_position, sign_up_position)
        self.assertIn('<div class="nav-account-links">', page)
        self.assertIn(
            '<meta name="supabase-url" '
            'content="https://twhszjxhmimqlzthlbgy.supabase.co">',
            page,
        )
        self.assertIn('id="supabase-email" type="email"', page)
        self.assertIn('data-supabase-sign-in', page)
        self.assertIn('data-supabase-sign-up', page)
        self.assertIn('data-supabase-sign-up hidden>Crear cuenta</button>', page)
        self.assertIn('data-auth-mode="sign-in"', page)
        self.assertIn('data-auth-mode="sign-up"', page)
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("authModeTabs.hidden = creatingAccount", app_script)
        self.assertIn('window.addEventListener("calce:open-account"', app_script)
        self.assertIn('window.addEventListener("calce:close-account"', app_script)
        self.assertIn("inlineAccountFormVisible", app_script)
        self.assertIn("button.classList.toggle(\"is-active\", isActive)", app_script)
        remember_position = page.index('<label class="supabase-remember-session"')
        auth_tabs_position = page.index('<div class="supabase-auth-tabs"')
        submit_actions_position = page.index('<div class="supabase-auth-actions">')
        self.assertLess(remember_position, auth_tabs_position)
        self.assertLess(auth_tabs_position, submit_actions_position)
        self.assertIn('id="supabase-password-confirm"', page)
        self.assertIn('data-password-toggle="supabase-password"', page)
        self.assertIn(
            'data-password-toggle="supabase-password-confirm"',
            page,
        )
        self.assertIn('minlength="8"', page)
        self.assertIn(
            '<input id="supabase-remember-session" type="checkbox">',
            page,
        )
        self.assertIn(">Recordar</span>", page)
        self.assertIn("emailRedirectTo", (ROOT / "web" / "app.js").read_text(encoding="utf-8"))
        self.assertIn('data-open-account="sign-in"', page)
        self.assertIn('data-open-account="sign-up"', page)
        self.assertIn('<nav class="page-tabs" aria-label="Secciones principales">', page)
        self.assertNotIn('id="account-link"', page)
        account_links = page.split(
            '<div class="nav-account-links">', 1
        )[1].split("</div>", 1)[0]
        self.assertIn('data-open-account="sign-in"', account_links)
        self.assertIn('data-open-account="sign-up"', account_links)
        self.assertIn('class="profile-menu" data-profile-menu hidden>', page)
        profile_menu = page.split('data-profile-menu hidden>', 1)[1].split('</details>', 1)[0]
        profile_menu_summary = profile_menu.split("</summary>", 1)[0]
        self.assertIn(
            'src="/assets/profile-avatar-default.jpeg?v=2"',
            profile_menu_summary,
        )
        self.assertIn("data-profile-avatar-fallback", profile_menu_summary)
        self.assertIn('<p data-profile-greeting hidden></p>', profile_menu)
        self.assertLess(
            profile_menu.index("data-profile-greeting"),
            profile_menu.index("data-profile-email"),
        )
        self.assertNotIn('data-profile-auth=', profile_menu)
        self.assertNotIn('>Iniciar sesión</a>', profile_menu)
        self.assertNotIn('>Crear cuenta</a>', profile_menu)
        self.assertIn(
            'data-open-saved-calce-profiles>Perfiles Guardados</button>',
            profile_menu,
        )
        self.assertIn('data-saved-calce-profiles-dialog', page)
        self.assertIn('data-saved-calce-profiles-list', page)
        self.assertIn(
            'href="/?view=profile#profile-account-data" data-profile-account hidden>',
            page,
        )
        self.assertIn(
            'href="/?view=profile#profile-address" data-profile-address hidden>',
            page,
        )
        self.assertIn(
            '<div class="profile-tabs" role="tablist" aria-label="Secciones de Mi Perfil">',
            page,
        )
        account_menu = page.split(
            '<aside class="profile-account-menu"', 1
        )[1].split("</aside>", 1)[0]
        self.assertIn("data-profile-account-avatar", account_menu)
        self.assertIn("data-profile-account-name>Mi Perfil</strong>", account_menu)
        self.assertIn("data-profile-account-email", account_menu)
        self.assertIn('class="profile-account-signout"', account_menu)
        self.assertIn('data-profile-tab="account"', page)
        self.assertIn('data-profile-tab="payment"', page)
        self.assertIn('data-profile-tab="address"', page)
        self.assertIn("<span>Dirección</span>", page)
        self.assertIn('role="tabpanel"', page)
        self.assertIn('aria-labelledby="profile-tab-account"', page)
        self.assertIn('data-profile-tab-panel="payment" hidden>', page)
        self.assertIn('id="supabase-last-name"', page)
        self.assertIn('id="profile-phone"', page)
        self.assertIn('id="profile-avatar-input"', page)
        profile_heading = page.split(
            '<header class="profile-page-heading">', 1
        )[1].split("</header>", 1)[0]
        self.assertIn('<div class="profile-avatar-editor">', profile_heading)
        avatar_editor = page.split(
            '<div class="profile-avatar-editor">', 1
        )[1].split("</div>", 1)[0]
        self.assertIn(
            '<label class="profile-avatar-button" for="profile-avatar-input"',
            avatar_editor,
        )
        self.assertIn("profile-avatar-camera-badge", avatar_editor)
        self.assertIn(
            '<span class="visually-hidden">Cambiar foto de perfil</span>',
            avatar_editor,
        )
        self.assertIn("data-remove-profile-avatar hidden", avatar_editor)
        self.assertIn('id="profile-payment"', page)
        self.assertIn('id="profile-address"', page)
        self.assertIn('data-profile-tab-panel="address" hidden', page)
        self.assertIn('data-profile-address-form', page)
        self.assertIn('data-profile-address-list', page)
        for field_id in (
            "profile-address-name",
            "profile-address-street",
            "profile-address-street-number",
            "profile-address-dwelling-type",
            "profile-address-dwelling-number",
            "profile-address-commune",
            "profile-address-region",
            "profile-address-postal-code",
        ):
            self.assertIn(f'id="{field_id}"', page)
        self.assertIn("Demo local, sin cargos.", page)
        self.assertIn("data-payment-add", page)
        self.assertIn("Añadir nueva tarjeta", page)
        self.assertIn("data-payment-method-list", page)
        self.assertIn("data-payment-form", page)
        self.assertIn('id="payment-card-number"', page)
        self.assertIn('maxlength="19"', page)
        self.assertIn(
            'pattern="[0-9]{4} [0-9]{4} [0-9]{4} [0-9]{4}"',
            page,
        )
        self.assertIn('id="payment-card-expiration"', page)
        self.assertIn('placeholder="MM/AA"', page)
        self.assertIn('id="payment-card-cvv"', page)
        self.assertIn('placeholder="CVV"', page)
        self.assertIn('pattern="[0-9]{3}" maxlength="3"', page)
        self.assertIn('id="payment-cardholder-name"', page)
        self.assertIn("data-payment-detected-brand", page)
        self.assertNotIn('autocomplete="cc-number"', page)
        self.assertNotIn('autocomplete="cc-csc"', page)
        self.assertIn('data-supabase-sign-out hidden', page)
        self.assertEqual(page.count("data-supabase-sign-out"), 2)
        self.assertIn('data-profile-email', page)
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("profileMenu.hidden = !user", app_script)
        self.assertIn("profileEditLink.hidden = !user", app_script)
        self.assertIn("renderSavedCalcePhotoTooltip(photo)", app_script)
        self.assertIn("savedCalceProfilesDialog?.showModal()", app_script)
        self.assertIn('document.querySelectorAll("[data-supabase-sign-out]")', app_script)
        self.assertIn("updateProfileAccountIdentity(", app_script)
        self.assertIn("supabaseClient.auth.signOut()", app_script)
        self.assertIn("await handleAuthSession(null)", app_script)
        self.assertIn("clearSelectedCatalogGarments();", app_script)
        self.assertIn(
            'window.dispatchEvent(new Event("calce:clear-shopping-cart"))',
            app_script,
        )
        self.assertIn(
            'window.addEventListener("calce:clear-shopping-cart"',
            app_script,
        )
        self.assertIn(
            'window.addEventListener("calce:catalog-selection-cleared"',
            app_script,
        )
        self.assertIn("selectedTryOnCartUrls.clear()", app_script)
        try_on_loader = app_script.split(
            "const loadInitialTryOnProducts = async () => {", 1
        )[1].split(
            'window.addEventListener("calce:catalog-selection-cleared"', 1
        )[0]
        self.assertLess(
            try_on_loader.index("tryOnProductsController?.abort();"),
            try_on_loader.index("const savedProducts = readSelectedCatalogGarments();"),
        )
        self.assertIn("storage: authStorage", app_script)
        self.assertIn("window.localStorage", app_script)
        self.assertIn("window.sessionStorage", app_script)
        self.assertIn("calce-payment-methods:${userId}", app_script)
        self.assertIn("isDefault: methods.length === 0", app_script)
        self.assertIn("Seleccionar como predeterminada", app_script)
        self.assertIn("formatPaymentCardNumberInput", app_script)
        self.assertIn("formatPaymentExpirationInput", app_script)
        self.assertIn("detectPaymentBrand", app_script)
        self.assertIn("lastFour: cardNumber.slice(-4)", app_script)
        payment_submit = app_script.split(
            'paymentForm?.addEventListener("submit", event => {', 1
        )[1].split("paymentMethodsList?.addEventListener", 1)[0]
        saved_method = payment_submit.split("methods.push({", 1)[1].split("});", 1)[0]
        self.assertIn("cardholderName,", saved_method)
        self.assertNotIn("cardNumber,", saved_method)
        self.assertNotIn("paymentCvvInput", saved_method)
        self.assertNotIn("paymentExpirationInput", saved_method)
        self.assertIn("const activateProfileTab =", app_script)
        self.assertIn('window.location.hash === `#profile-${name}`', app_script)
        self.assertIn('event.key === "ArrowRight"', app_script)
        self.assertIn(
            'if (!window.confirm("¿Quieres quitar tu foto de perfil?")) return;',
            app_script,
        )
        self.assertIn(".update({ avatar_path: null })", app_script)
        self.assertIn(".remove([path])", app_script)
        self.assertIn("rememberSessionRow.hidden = creatingAccount", app_script)
        self.assertIn("first_name: values.firstName", app_script)
        self.assertIn(
            'searchParams.set("return_view", authReturnView)',
            app_script,
        )
        self.assertIn(
            'searchParams.set("return_to", authReturnUrl)',
            app_script,
        )
        self.assertIn("window.location.assign(authReturnUrl)", app_script)
        self.assertIn("profileAvatarPath(user)", app_script)
        self.assertIn('from("user_profiles")', app_script)
        self.assertIn('from("user_addresses")', app_script)
        self.assertIn("loadSavedAddresses", app_script)
        self.assertIn("data-profile-address-action", app_script)
        self.assertIn("new URLSearchParams(window.location.search).get(\"auth_mode\")", app_script)
        measured_page = renderizar_pagina(
            {"bust": "90", "waist": "74", "hip": "100"}
        )
        self.assertIn(
            'href="/?view=account&amp;wizard_step=2&amp;return_view=storefront'
            '&amp;return_to=%2F%3Fview%3Dstorefront%26bust%3D90%26waist%3D74%26hip%3D100'
            '&amp;auth_mode=sign-in"',
            measured_page,
        )
        self.assertIn(
            'href="/?view=account&amp;wizard_step=2&amp;return_view=storefront'
            '&amp;return_to=%2F%3Fview%3Dstorefront%26bust%3D90%26waist%3D74%26hip%3D100'
            '&amp;auth_mode=sign-up"',
            measured_page,
        )
        catalog_page = renderizar_pagina(
            {"view": "catalog", "search": "Buzo", "bust": "90"}
        )
        self.assertIn(
            "return_view=catalog&amp;return_to=%2F%3Fview%3Dcatalog"
            "%26search%3DBuzo%26bust%3D90",
            catalog_page,
        )
        return_page = renderizar_pagina(
            {
                "view": "account",
                "auth_mode": "sign-in",
                "return_view": "try-on",
                "return_to": "/?view=try-on&bust=90&waist=70&hip=96",
            }
        )
        self.assertIn(
            "return_view=try-on&amp;return_to=%2F%3Fview%3Dtry-on"
            "%26bust%3D90%26waist%3D70%26hip%3D96",
            return_page,
        )
        external_return_page = renderizar_pagina(
            {
                "view": "account",
                "auth_mode": "sign-in",
                "return_view": "try-on",
                "return_to": "https://example.invalid/?view=try-on",
            }
        )
        self.assertIn(
            "return_view=try-on&amp;return_to=%2F%3Fview%3Dtry-on",
            external_return_page,
        )
        self.assertIn(
            "target.origin !== window.location.origin",
            app_script,
        )
        account_page = renderizar_pagina({"view": "account", "auth_mode": "sign-up"})
        self.assertIn('<div class="nav-account-links" hidden>', account_page)
        self.assertIn(
            'data-open-account="sign-up" aria-current="page">Crear cuenta</a>',
            account_page,
        )
        self.assertNotIn('data-open-account="sign-in" aria-current="page"', account_page)
        self.assertIn('data-account-panel', account_page)
        self.assertIn('auth_mode=sign-up', account_page)
        self.assertIn(
            '<a class="account-home-button" href="/?view=storefront&amp;auth_mode=sign-up"',
            account_page,
        )
        self.assertIn('aria-label="Volver a Home"', account_page)
        self.assertNotIn("Volver a la guía", account_page)
        self.assertIn(
            '<h1 class="brandmark supabase-auth-logo" aria-label="Calce">',
            account_page,
        )
        self.assertIn('src="/assets/calce-isotipo.png"', account_page)
        self.assertNotIn("Tu estilo, siempre contigo", account_page)
        self.assertNotIn("authDescription.textContent", app_script)
        sign_in_page = renderizar_pagina(
            {"view": "account", "auth_mode": "sign-in"}
        )
        self.assertIn('<div class="nav-account-links" hidden>', sign_in_page)
        self.assertIn('<h1 class="brandmark supabase-auth-logo"', sign_in_page)
        self.assertIn(
            '<a class="account-home-button" href="/?view=storefront&amp;auth_mode=sign-in"',
            sign_in_page,
        )
        self.assertNotIn("Volver a la guía", sign_in_page)

        self.assertNotIn("Recordar medidas", page)
        self.assertNotIn("Guardar medidas", page)
        self.assertIn("alter table public.user_profiles enable row level security", schema)
        self.assertIn("alter table public.user_addresses enable row level security", schema)
        self.assertIn("Users can read their own shipping addresses", schema)
        self.assertIn("Users can insert their own shipping addresses", schema)
        self.assertIn("Users can update their own shipping addresses", schema)
        self.assertIn("Users can delete their own shipping addresses", schema)
        self.assertIn("grant select, insert, update, delete on public.user_addresses to authenticated", schema)
        self.assertIn("(select auth.uid()) = user_id", schema)
        self.assertIn("remember_measurements boolean not null default false", schema)
        self.assertIn("remember_photo boolean not null default false", schema)
        self.assertIn("photo_path text", schema)
        self.assertNotIn("aiuta", schema.lower())
        self.assertFalse(
            (ROOT / "supabase" / "functions" / "aiuta-try-on" / "index.ts").exists()
        )
        self.assertIn("insert into storage.buckets", schema)
        self.assertIn("bucket_id = 'user-profile-photos'", schema)
        self.assertIn("(storage.foldername(name))[1] = (select auth.uid())::text", schema)
        self.assertIn(
            "rememberCheckbox?.checked === true || rememberPhoto",
            app_script,
        )
        self.assertIn("pendingPhotoRemember", app_script)
        self.assertIn("data.remember_photo === true", app_script)
        self.assertIn("upload(profilePhotoPath(user)", app_script)
        self.assertIn(".download(rememberedPhotoPath)", app_script)
        self.assertIn('window.addEventListener("matices:restore-photo"', app_script)
        self.assertNotIn("service_role", schema)

    def test_sign_up_requires_a_strong_password(self):
        page = renderizar_pagina({})
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn('data-password-policy hidden', page)
        self.assertIn("al menos 8 caracteres, una mayúscula, un número", page)
        self.assertIn(
            r"(?=.*[A-ZÁÉÍÓÚÜÑ])(?=.*\d)(?=.*[!”#$%&\/()=?¡.:;])(?=[\s\S]{8})",
            app_script,
        )
        self.assertIn('authMode === "sign-up" && !hasValidSignUpPassword(password)', app_script)

    def test_sign_in_offers_password_recovery_and_update(self):
        page = renderizar_pagina({"view": "account", "auth_mode": "sign-in"})
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")

        self.assertIn(
            "data-supabase-password-reset>¿Olvidaste tu contraseña?</button>",
            page,
        )
        self.assertIn(
            'data-supabase-update-password hidden>Guardar nueva contraseña',
            page,
        )
        self.assertRegex(page, r'data-supabase-password-recovery\s+hidden')
        self.assertIn('id="supabase-recovery-email" type="email"', page)
        self.assertIn('id="supabase-recovery-password" type="password"', page)
        self.assertIn(
            'id="supabase-recovery-password-confirm" type="password"',
            page,
        )
        self.assertIn('data-supabase-send-password-reset', page)
        self.assertIn(
            ".supabase-password-recovery "
            "[data-supabase-recovery-password-fields][hidden]",
            styles,
        )
        self.assertIn("auth.resetPasswordForEmail(email", app_script)
        self.assertIn('error?.code === "over_email_send_rate_limit"', app_script)
        self.assertIn(
            "Supabase limitó el envío de correos de recuperación.",
            app_script,
        )
        self.assertIn("passwordResetRequestMode = true;", app_script)
        self.assertIn('searchParams.set("auth_action", "update-password")', app_script)
        self.assertIn('event === "PASSWORD_RECOVERY"', app_script)
        self.assertIn("auth.updateUser({ password })", app_script)
        self.assertIn("getAuthCaptchaToken()", app_script)
        self.assertIn("resetAuthCaptcha(captchaToken)", app_script)
        self.assertIn("options: { captchaToken }", app_script)
        self.assertIn("captchaToken,", app_script)
        self.assertIn("https://js.hcaptcha.com/1/api.js?render=explicit", app_script)
        self.assertIn(
            "captchaContainer.hidden = !captchaSiteKey || updatingPassword",
            app_script,
        )
        self.assertIn('error?.code === "same_password"', app_script)
        self.assertIn(
            "La nueva contraseña debe ser diferente de la contraseña anterior.",
            app_script,
        )
        self.assertIn("recoveryEmail.toLowerCase()", app_script)
        self.assertIn('scope: "local"', app_script)
        self.assertIn(
            "Contraseña actualizada. Sesión iniciada automáticamente.",
            app_script,
        )
        self.assertIn("setAuthControls(data.user)", app_script)
        self.assertIn("window.location.assign(authReturnUrl)", app_script)
        self.assertIn(
            "if (!passwordRecoveryMode || !signedInUser?.id || !supabaseClient)",
            app_script,
        )

    def test_checkout_is_gated_for_signed_out_customers(self):
        page = renderizar_pagina({"view": "checkout"})
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        cart_link = page.split('<a class="cart-link"', 1)[1].split("</a>", 1)[0]

        self.assertIn('data-checkout-auth-required>', page)
        self.assertIn('data-checkout-auth-sign-in', page)
        self.assertIn('data-checkout-form hidden', page)
        self.assertIn(" hidden", cart_link)
        self.assertIn(".cart-link[hidden]", styles)
        self.assertIn("if (cartNavigationLink) cartNavigationLink.hidden = !user;", app_script)
        self.assertIn("if (checkoutForm) checkoutForm.hidden = !user;", app_script)
        self.assertIn('data-cart-checkout hidden', page)
        self.assertIn('data-cart-sign-in', page)
        self.assertIn("if (cartCheckoutLink) cartCheckoutLink.hidden = !user;", app_script)
        self.assertIn("if (cartSignInLink) cartSignInLink.hidden = Boolean(user);", app_script)
        self.assertIn("setCalceBadgeVisibility(Boolean(user));", app_script)
        self.assertIn("if (!signedInUser?.id)", app_script)
        self.assertIn('cartCheckoutLink?.addEventListener("click"', app_script)

    def test_adding_to_cart_requires_sign_in(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        add_button_handler = app_script.split(
            'document.addEventListener("click", async event => {', 1
        )[1].split("const removeButton =", 1)[0]
        bulk_add_handler = app_script.split(
            'window.addEventListener("calce:add-to-cart", event => {', 1
        )[1].split('window.addEventListener("storage"', 1)[0]
        try_on_add_handler = app_script.split(
            'tryOnCartChoiceConfirmButton?.addEventListener("click", async () => {', 1
        )[1].split('tryOnPaymentYesButton?.addEventListener', 1)[0]

        self.assertIn("await window.calceAuthStateReady", add_button_handler)
        self.assertIn("openSignInPage();", add_button_handler)
        self.assertIn("if (!window.calceAuthenticated)", bulk_add_handler)
        self.assertIn("detail.requiresAuthentication = true;", bulk_add_handler)
        self.assertIn("if (!await window.calceAuthStateReady)", try_on_add_handler)
        self.assertIn("openSignInPage();", try_on_add_handler)

    def test_checkout_clears_cart_and_returns_home_after_confirmation(self):
        checkout_page = renderizar_pagina({"view": "checkout"})
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        checkout_submit_handler = app_script.split(
            'checkoutForm?.addEventListener("submit"', 1
        )[1].split('cartCheckoutLink?.addEventListener', 1)[0]
        clear_cart = 'window.dispatchEvent(new Event("calce:clear-shopping-cart"));'
        return_home = 'window.location.assign("/?view=storefront");'
        show_success = "orderSuccessDialog.showModal();"

        self.assertIn("data-order-success-dialog", checkout_page)
        self.assertIn("Su pedido se ha procesado con éxito", checkout_page)
        self.assertIn("data-order-success-close", checkout_page)
        self.assertIn(clear_cart, checkout_submit_handler)
        self.assertIn(show_success, checkout_submit_handler)
        self.assertNotIn("setTimeout", checkout_submit_handler)
        self.assertIn(return_home, checkout_submit_handler)
        self.assertLess(
            checkout_submit_handler.index(clear_cart),
            checkout_submit_handler.index(show_success),
        )
        self.assertLess(
            checkout_submit_handler.index("Pedido de demostración listo"),
            checkout_submit_handler.index(clear_cart),
        )
        self.assertLess(
            checkout_submit_handler.index(show_success),
            checkout_submit_handler.index("data-order-success-close"),
        )
        self.assertLess(
            checkout_submit_handler.index(show_success),
            checkout_submit_handler.index(return_home),
        )

    def test_profile_and_try_on_panels_include_account_and_product_flow(self):
        profile_page = renderizar_pagina({"view": "profile"})
        try_on_page = renderizar_pagina({"view": "try-on"})
        schema = (ROOT / "supabase" / "schema.sql").read_text(encoding="utf-8")
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")

        self.assertIn('id="profile-panel" data-page-panel="profile" hidden', profile_page)
        self.assertIn('id="profile-panel" data-page-panel="profile" hidden', try_on_page)
        self.assertIn("data-vton-product-select", try_on_page)
        self.assertIn('data-vton-provider', try_on_page)
        self.assertIn("data-vton-closet-provider", try_on_page)
        self.assertIn("data-vton-closet-provider-help", try_on_page)
        self.assertIn("data-vton-closet-gender", try_on_page)
        for provider in (
            "automatic",
            "rapidapi",
            "datatobiz",
            "diffusion",
            "refiner",
            "vton4",
            "clothing_tryon",
        ):
            self.assertEqual(
                try_on_page.count(f'<option value="{provider}">'),
                2,
            )
        self.assertIn('<option value="automatic">Automático</option>', try_on_page)
        self.assertIn('value="diffusion"', try_on_page)
        self.assertIn('value="refiner"', try_on_page)
        self.assertIn('value="vton4"', try_on_page)
        self.assertIn('value="clothing_tryon">Clothing Try-On API</option>', try_on_page)
        self.assertIn("data-vton-gender", try_on_page)
        self.assertIn('<option value="woman" selected>Mujer</option>', try_on_page)
        self.assertIn("data-vton-generate", try_on_page)
        self.assertIn(
            'tryOnClosetProviderSelect?.value || "automatic"',
            app_script,
        )
        self.assertNotIn("Ir a Tu Calce para elegir mi foto", try_on_page)
        self.assertNotIn("data-vton-custom-open-store", try_on_page)
        self.assertNotIn("tryOnCustomOpenStoreButton", app_script)
        self.assertNotIn("data-vton-cart-confirm", try_on_page)
        self.assertNotIn("Confirmar Prendas", try_on_page)
        self.assertIn("data-vton-cart-total", try_on_page)
        self.assertNotIn("data-vton-cart-status", try_on_page)
        self.assertIn("Total en Probador", try_on_page)
        self.assertIn('data-vton-product-options="unsupported"', try_on_page)
        self.assertNotIn("data-vton-cart-selection", try_on_page)
        self.assertIn(
            'data-vton-open-cart-choice aria-haspopup="dialog" '
            'aria-disabled="true" tabindex="-1">Ir a Carrito</a>',
            try_on_page,
        )
        self.assertIn(
            '<dialog class="try-on-cart-choice-dialog" '
            'data-vton-cart-choice-dialog',
            try_on_page,
        )
        self.assertIn(
            '<h2 id="vton-cart-choice-title">¿Qué desea llevar?</h2>',
            try_on_page,
        )
        self.assertIn(
            'data-vton-cart-choice-confirm disabled>Confirmar</button>',
            try_on_page,
        )
        self.assertIn(
            '<dialog class="try-on-cart-choice-dialog try-on-payment-choice-dialog" '
            'data-vton-payment-choice-dialog',
            try_on_page,
        )
        self.assertIn(
            '<h2 id="vton-payment-choice-title">¿Desea ir a pagar?</h2>',
            try_on_page,
        )
        self.assertIn('data-vton-payment-yes>Sí</button>', try_on_page)
        self.assertIn('data-vton-payment-no>No</button>', try_on_page)
        self.assertIn("gap: 3mm;", styles)
        self.assertIn(
            ".try-on-payment-choice-actions .matices-button {\n"
            "  display: inline-flex;\n"
            "  flex: 1 1 0;",
            styles,
        )
        self.assertNotIn("data-vton-cart-choice-tooltip", try_on_page)
        self.assertNotIn("try-on-cart-checkbox", app_script)
        self.assertIn("updateTryOnCartTotal", app_script)
        self.assertIn("if (!tryOnCartProducts.length) return;", app_script)
        self.assertIn("const disabled = tryOnCartProducts.length === 0;", app_script)
        self.assertNotIn("tryOnCartConfirmButton", app_script)
        self.assertIn("renderTryOnCartChoices", app_script)
        self.assertIn('document.addEventListener("pointermove"', app_script)
        self.assertNotIn("tryOnCartChoiceTooltip", app_script)
        self.assertIn(
            "const quantity = item.quantity === undefined ? 1 : item.quantity;",
            app_script,
        )
        self.assertIn("item.price_clp * item.quantity", app_script)
        self.assertIn("product.price_clp * (product.quantity || 1)", app_script)
        self.assertIn('quantityInput.dataset.tryOnCartQuantity = ""', app_script)
        self.assertIn("quantityCaption.textContent = \"Cantidad a llevar\"", app_script)
        self.assertIn(
            'quantityInput.readOnly = product.store !== "Paris"',
            app_script,
        )
        self.assertIn(
            "product.quantity = isValid ? nextQuantity : null",
            app_script,
        )
        self.assertIn(
            "product.store === \"Paris\" && !isValidTryOnCartQuantity(product)",
            app_script,
        )
        self.assertIn(".try-on-cart-choice.has-quantity", styles)
        self.assertIn("data-catalog-quantity", app_script)
        self.assertIn("data-catalog-size-choice", app_script)
        self.assertIn('if (item.dataset.catalogStore !== "Vestua")', app_script)
        self.assertIn('item.dataset.catalogStore === "Paris"', app_script)
        self.assertIn("openCatalogSizeDialog(", app_script)
        self.assertIn(
            "option.disabled = outOfStockSizes.has(normalizeSizeOption(size))",
            app_script,
        )
        self.assertIn("selectedOption && !selectedOption.disabled", app_script)
        self.assertIn("selectedSizeOption?.disabled", app_script)
        self.assertNotIn("Elige la talla de ${productName}", app_script)
        self.assertNotIn("data-catalog-paris-size-product", app_script)
        self.assertIn("parisSizeDialog.showModal()", app_script)
        self.assertIn("pendingSelection.confirmSelection(selectedSize)", app_script)
        self.assertIn("selectedTryOnCartUrls.add(product.product_url)", app_script)
        self.assertIn("calce:add-to-cart", app_script)
        self.assertIn('tryOnPaymentChoiceDialog?.showModal()', app_script)
        self.assertIn(
            'window.location.assign(tryOnGoCartLink?.href || "/?view=cart")',
            app_script,
        )
        self.assertIn(
            'window.location.assign(tryOnCatalogLink?.href || "/?view=catalog")',
            app_script,
        )
        self.assertIn(
            'const supportsTryOn = ["upper_body", "lower_body", "dresses"]',
            app_script,
        )
        self.assertIn('["unsupported", {', app_script)
        self.assertIn("calce:protected-page-visible", app_script)
        self.assertIn("const initializeTryOnPage = () =>", app_script)
        self.assertIn("void loadInitialTryOnProducts();", app_script)
        self.assertLess(
            try_on_page.index("data-vton-generate disabled>Probar</button>"),
            try_on_page.index("try-on-go-cart"),
        )
        self.assertLess(
            try_on_page.index("data-vton-cart-choice-list"),
            try_on_page.index("data-vton-cart-choice-confirm"),
        )
        products = _virtual_try_on_products("")["products"]
        self.assertTrue(products)
        self.assertIn("image_url", products[0])
        self.assertIn("price_clp", products[0])
        self.assertIn("profileFirstNameInput", app_script)
        self.assertIn("provider,", app_script)
        self.assertIn("return_view", app_script)
        self.assertIn("first_name text", schema)
        self.assertIn("last_name text", schema)
        self.assertIn("phone text", schema)
        self.assertIn("avatar_path text", schema)
        self.assertIn("sync_auth_user_profile", schema)
        self.assertIn("enable row level security", schema)

    def test_signed_out_protected_views_hide_content_until_authentication(self):
        home_page = renderizar_pagina({"view": "home"})
        try_on_page = renderizar_pagina({"view": "try-on"})
        profile_page = renderizar_pagina({"view": "profile"})
        account_page = renderizar_pagina({
            "view": "account",
            "auth_mode": "sign-in",
            "return_view": "try-on",
        })

        self.assertIn('data-page-panel="home" hidden', home_page)
        self.assertIn('data-page-panel="try-on" hidden', try_on_page)
        self.assertIn('data-page-panel="profile" hidden', profile_page)
        self.assertIn(
            'id="home-panel" class="is-account-view" data-page-panel="home"',
            account_page,
        )
        self.assertIn('data-style-wizard-form hidden', account_page)
        self.assertIn('aria-label="Acceso a tu cuenta">', account_page)
        self.assertNotIn('aria-label="Acceso a tu cuenta" hidden', account_page)

    def test_try_on_starts_empty_until_a_photo_or_saved_profile_is_selected(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        initializer_start = app_script.index("const initializeTryOnPage = () =>")
        initializer_end = app_script.index(
            'window.addEventListener("calce:protected-page-visible"',
            initializer_start,
        )
        initializer = app_script[initializer_start:initializer_end]

        self.assertIn("tryOnPhotoSelectionMade = false", initializer)
        self.assertIn("selectedTuCalcePhoto = null", initializer)
        self.assertIn("syncTryOnPhoto()", initializer)
        self.assertNotIn("loadTryOnPhotoForSession", initializer)
        self.assertIn(
            'initialView !== "try-on"',
            app_script[app_script.index("const shouldRestoreTryOnPhoto"):]
        )
        self.assertIn(
            "&& tryOnPhotoSelectionMade",
            app_script[
                app_script.index("const syncTryOnPhoto = () =>")
                :app_script.index("const hideTryOnGarmentTooltip")
            ],
        )
        self.assertIn(
            "tryOnPhotoSelectionMade = true;",
            app_script[
                app_script.index(
                    'tryOnSavedCalcePhotosSelect?.addEventListener("change"'
                )
                :app_script.index(
                    'window.addEventListener("calce:protected-page-visible"',
                    app_script.index(
                        'tryOnSavedCalcePhotosSelect?.addEventListener("change"'
                    ),
                )
            ],
        )
        self.assertIn("await tryOnPhotoSavePromise", app_script)

    def test_try_on_hides_photo_panel_after_photo_selection(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        sync_start = app_script.index("const syncTryOnPhoto = () =>")
        sync_end = app_script.index("const hideTryOnGarmentTooltip", sync_start)
        photo_sync = app_script[sync_start:sync_end]

        self.assertIn(
            "tryOnPersonPanel.hidden = hasPhotoForTryOn",
            photo_sync,
        )
        self.assertIn(
            "tryOnChangePhotoButton.hidden = !hasPhotoForTryOn",
            photo_sync,
        )
        self.assertIn('tryOnChangePhotoButton?.addEventListener("click"', app_script)

    def test_try_on_photo_removal_keeps_the_source_photo_for_reload(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        dismiss_start = app_script.index("const dismissTryOnPhoto = () =>")
        dismiss_end = app_script.index(
            '\n\n  window.addEventListener("matices:clear-account-data"',
            dismiss_start,
        )
        dismiss_handler = app_script[dismiss_start:dismiss_end]

        self.assertIn("tryOnPhotoDismissed = true", dismiss_handler)
        self.assertIn("syncTryOnPhoto()", dismiss_handler)
        self.assertNotIn("selectedPhoto = null", dismiss_handler)
        self.assertNotIn("removeTryOnPhotoForSession", dismiss_handler)
        self.assertNotIn("matices:photo-removed", dismiss_handler)
        self.assertIn(
            "tryOnPhotoDismissed = false;",
            app_script[
                app_script.index("const showSelectedPhoto = (")
                :app_script.index("const restoreRememberedPhoto = async")
            ],
        )
        self.assertIn(
            'tryOnRemovePhotoButton?.addEventListener("click", dismissTryOnPhoto);',
            app_script,
        )

    def test_try_on_photo_picker_uses_the_selected_file_without_home_redirect(self):
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        handler_start = app_script.index("const handleTryOnPhotoSelection = event =>")
        handler_end = app_script.index(
            "removePhotoButton?.addEventListener",
            handler_start,
        )
        handler = app_script[handler_start:handler_end]

        self.assertIn("showSelectedPhoto(file, true, true, false)", handler)
        self.assertIn("tryOnPhotoSelectionMade = true;", handler)
        self.assertIn("tryOnGalleryPhotoInput?.addEventListener", handler)
        self.assertIn(
            'tryOnCameraOpenButton?.addEventListener("click", async () => {',
            app_script,
        )
        self.assertIn(
            'tryOnCameraCaptureButton?.addEventListener("click", () => {',
            app_script,
        )
        self.assertNotIn("location.assign", handler)

    def test_render_blueprint_is_public_and_free(self):
        render_config = (ROOT.parent / "render.yaml").read_text(encoding="utf-8")
        self.assertIn("plan: free", render_config)
        self.assertIn("name: calce-matices-publica", render_config)
        self.assertIn("healthCheckPath: /healthz", render_config)
        self.assertNotIn("APP_ACCESS_PASSWORD", render_config)
        self.assertIn("rootDir: Calce Wardrobe", render_config)

    def test_local_env_file_loads_values_without_overriding_existing_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            env_path.write_text(
                "# local settings\n"
                "export SUPABASE_URL='https://local.example'\n"
                "SUPABASE_PUBLISHABLE_KEY=\"public-key\"\n"
                "IGNORED_LINE\n",
                encoding="utf-8",
            )
            environment = {"SUPABASE_URL": "https://from-shell.example"}

            _load_environment_file(env_path, environment)
            _load_environment_file(Path(directory) / "missing.env", environment)

        self.assertEqual(environment["SUPABASE_URL"], "https://from-shell.example")
        self.assertEqual(environment["SUPABASE_PUBLISHABLE_KEY"], "public-key")
        self.assertNotIn("IGNORED_LINE", environment)

    def test_catalog_fit_badge_is_hidden_without_measurements(self):
        product = next(item for item in WOMENSWEAR_DATA["products"] if item["store"] == "Paris")
        no_measurements = _catalog_page_data({"search": product["title"]})
        partial_measurements = _catalog_page_data(
            {"search": product["title"], "waist": "70"}
        )
        complete_measurements = _catalog_page_data(
            {
                "search": product["title"],
                "bust": "90",
                "waist": "70",
                "hip": "96",
            }
        )

        self.assertNotIn('class="catalog-fit-badge', no_measurements["cards"])
        self.assertIn(
            'data-catalog-fit-badge="Completa cintura y cadera"',
            partial_measurements["cards"],
        )
        self.assertIn('class="catalog-fit-badge', complete_measurements["cards"])
        self.assertRegex(
            complete_measurements["cards"],
            r'class="catalog-fit-badge [^"]+" hidden>',
        )

    def test_catalog_without_fit_measurements_offers_form_in_filters(self):
        catalog_page = renderizar_pagina(
            {"view": "catalog", "preference": "loose"}
        )
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

        filter_dialog_start = catalog_page.index(
            'data-catalog-filters-dialog'
        )
        filter_dialog_end = catalog_page.index("</dialog>", filter_dialog_start)
        measurement_prompt = catalog_page.index(
            'class="catalog-measurement-prompt"'
        )
        self.assertLess(filter_dialog_start, measurement_prompt)
        self.assertLess(measurement_prompt, filter_dialog_end)
        filter_dialog = catalog_page[filter_dialog_start:filter_dialog_end]
        self.assertIn(
            '<details class="catalog-filter-section catalog-measurement-section">'
            '<summary>Medidas corporales</summary>',
            filter_dialog,
        )
        self.assertIn(
            '<details class="catalog-filter-section" '
            'data-catalog-type-filter-section><summary>Tipo de prenda</summary>',
            filter_dialog,
        )
        self.assertIn(
            "if (typeFilterSection) typeFilterSection.open = false;",
            app_script,
        )
        self.assertIn(
            'class="catalog-measurement-prompt"',
            filter_dialog,
        )
        self.assertIn(
            'data-catalog-measurement-form aria-label="Ingresa pecho/busto, cintura y cadera"',
            filter_dialog,
        )
        self.assertIn('name="view" value="catalog"', catalog_page)
        self.assertIn('name="preference" value="loose"', catalog_page)
        self.assertIn('name="bust"', catalog_page)
        self.assertIn('name="waist"', catalog_page)
        self.assertIn('name="hip"', catalog_page)
        self.assertIn(
            "Para estimar cómo te quedan las prendas, necesitamos tus medidas de pecho/busto, cintura y cadera.",
            catalog_page,
        )

        partial_page = renderizar_pagina(
            {"view": "catalog", "waist": "70"}
        )
        self.assertIn(
            "Para estimar cómo te quedan las prendas, necesitamos tus medidas de pecho/busto y cadera.",
            partial_page,
        )
        self.assertIn(
            'id="catalog-measurement-bust" name="bust" type="number" '
            'min="40" max="200" step="0.5" placeholder="p. ej. 90" '
            'value="" required',
            partial_page,
        )
        self.assertIn("<span>Pecho/Busto (cm)</span>", partial_page)
        self.assertIn(
            'id="catalog-measurement-waist" name="waist" type="number" '
            'min="40" max="180" step="0.5" placeholder="p. ej. 74" '
            'value="70" required',
            partial_page,
        )
        complete_page = renderizar_pagina(
            {
                "view": "catalog",
                "bust": "90",
                "waist": "70",
                "hip": "96",
            }
        )
        complete_filter_dialog = complete_page[
            complete_page.index('data-catalog-filters-dialog'):
            complete_page.index(
                "</dialog>",
                complete_page.index('data-catalog-filters-dialog'),
            )
        ]
        self.assertIn(
            'class="catalog-filter-section catalog-measurement-section"',
            complete_filter_dialog,
        )
        for field, value in (("bust", "90"), ("waist", "70"), ("hip", "96")):
            self.assertIn(
                f'name="{field}" type="number"',
                complete_filter_dialog,
            )
            self.assertIn(f'value="{value}" required', complete_filter_dialog)

        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn(
            "const syncCatalogMeasurementForm = measurements =>",
            app_script,
        )
        self.assertIn("syncCatalogMeasurementForm(profileMeasures);", app_script)
        self.assertIn(
            'new Event("calce:catalog-profile-measurements-loaded")',
            app_script,
        )
        self.assertIn(
            'window.addEventListener("calce:catalog-profile-measurements-loaded"',
            app_script,
        )

    def test_catalog_cards_keep_fit_details_without_comparison_data(self):
        product = next(item for item in WOMENSWEAR_DATA["products"] if item["store"] == "Paris")
        search_result = _catalog_page_data({"search": product["title"]})

        self.assertIn('data-catalog-size="No indicada"', search_result["cards"])
        self.assertIn('data-catalog-bust="Ingresa medida"', search_result["cards"])
        self.assertNotIn('data-comparison-measure="Cintura"', search_result["cards"])
        self.assertNotIn('data-measure-garment=', search_result["cards"])
        self.assertNotIn('data-measure-body=', search_result["cards"])
        self.assertNotIn('data-measure-ease=', search_result["cards"])
        self.assertNotIn(
            "Ingresa tus medidas para comparar tu cuerpo con las medidas de esta prenda.",
            search_result["cards"],
        )
        self.assertNotIn("Referencia usada:", search_result["cards"])

    def test_home_storefront_sections_are_hidden_on_mobile_only(self):
        storefront_page = renderizar_pagina({})
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        mobile_styles = styles.rsplit("@media (max-width: 760px) {", 1)[1]

        self.assertIn('<span class="eyebrow">Explora por estilo</span>', storefront_page)
        self.assertIn('<span class="eyebrow">Nuestra forma de verlo</span>', storefront_page)
        self.assertRegex(
            mobile_styles,
            r"#storefront-panel \.storefront-section,\s*"
            r"#storefront-panel \.storefront-story\s*\{\s*display: none;\s*\}",
        )
        self.assertRegex(
            mobile_styles,
            r"\.android-app-download-nav,\s*"
            r"#storefront-panel > \.android-app-download\s*\{\s*display: none;\s*\}",
        )
        self.assertNotIn("#storefront-panel .storefront-how-to", mobile_styles)
        self.assertNotIn("#storefront-panel .storefront-promise", mobile_styles)

    def test_catalog_and_home_are_separate_linked_views(self):
        storefront_page = renderizar_pagina({})
        home_page = renderizar_pagina({"view": "home"})
        catalog_page = renderizar_pagina({"view": "catalog"})
        cart_page = renderizar_pagina({"view": "cart"})
        checkout_page = renderizar_pagina({"view": "checkout"})
        try_on_page = renderizar_pagina({"view": "try-on"})
        info_page = renderizar_pagina({"view": "info"})

        self.assertIn('action="/"', home_page)
        self.assertNotIn("Ver catálogo completo", home_page)
        self.assertIn('href="/?view=catalog&amp;preference=regular"', home_page)
        self.assertIn('href="/?view=try-on">Probador</a>', home_page)
        self.assertNotIn(
            "se guarda temporalmente en este navegador por hasta una hora",
            home_page,
        )
        self.assertNotIn("aiuta", home_page.lower())
        self.assertIn('<h1 class="page-title" id="wizard-title">Tu Calce</h1>', home_page)
        self.assertIn('<nav class="page-tabs" aria-label="Secciones principales">', home_page)
        nav = home_page.split(
            '<nav class="page-tabs" aria-label="Secciones principales">', 1
        )[1].split("</nav>", 1)[0]
        self.assertLess(nav.index(">Catálogo</a>"), nav.index(">Tu Calce</a>"))
        self.assertIn('href="/?view=home" aria-current="page">Tu Calce</a>', home_page)
        self.assertIn('href="/?view=storefront" aria-current="page">Home</a>', storefront_page)
        self.assertIn('src="/assets/calce-isotipo.png"', storefront_page)
        self.assertIn("<title>Calce Wardrobe</title>", storefront_page)
        self.assertIn(
            '<link rel="icon" type="image/png" href="/assets/calce-isotipo.png">',
            storefront_page,
        )
        self.assertIn('id="storefront-title"', storefront_page)
        self.assertIn(
            '<span class="eyebrow">Calce · estilo personal</span>',
            storefront_page,
        )
        self.assertIn(
            '<h2 id="storefront-how-to-title">¿Qué es “Tu Calce” y cómo se usa?</h2>',
            storefront_page,
        )
        how_to = storefront_page.split(
            '<section class="storefront-how-to"', 1
        )[1].split("</section>", 1)[0]
        hero = storefront_page.split(
            '<section class="storefront-hero"', 1
        )[1].split("</section>", 1)[0]
        calce_button = (
            '<a class="matices-button matices-button-primary" '
            'href="/?view=home">Tu Calce</a>'
        )
        self.assertNotIn(calce_button, hero)
        self.assertIn("Tu Calce es una guía personal", how_to)
        self.assertEqual(how_to.count("<li>"), 5)
        self.assertLess(how_to.rindex("</ol>"), how_to.index(calce_button))
        self.assertLess(
            storefront_page.index('<section class="storefront-how-to"'),
            storefront_page.index('<section class="storefront-promise"'),
        )
        self.assertIn("Productos destacados", storefront_page)
        outfit_section = storefront_page.split(
            '<section class="storefront-section storefront-outfit-section"', 1
        )[1].split("</section>", 1)[0]
        self.assertIn("Recomendaciones de conjuntos", outfit_section)
        self.assertIn("no en colores o estilos", outfit_section)
        self.assertEqual(
            len(re.findall(r'<article class="storefront-outfit">', outfit_section)),
            3,
        )
        outfit_product_urls = re.findall(
            r'<a class="storefront-outfit-piece"\s+href="([^"]+)"',
            outfit_section,
        )
        self.assertEqual(len(outfit_product_urls), 6)
        self.assertTrue(
            all(
                product_url in {product.url for product in CATALOG_PRODUCTS}
                for product_url in outfit_product_urls
            )
        )
        self.assertIn('data-page-panel="storefront"', storefront_page)
        self.assertNotIn("Conocer mi calce", storefront_page)
        self.assertIn('data-page-panel="storefront" hidden', home_page)
        self.assertIn("Cómo comparamos las prendas", info_page)
        self.assertIn("0,2 × distancia media al objetivo", info_page)
        info_content = info_page.split(
            '<section id="info-panel"', 1
        )[1].split('<section id="catalog-panel"', 1)[0]
        self.assertIn(
            '<h2 id="standard-size-table-title">Tabla estándar de tallas</h2>',
            info_content,
        )
        self.assertIn("<th scope=\"col\">Busto / pecho (cm)</th>", info_content)
        self.assertIn("<td>82-86</td>", info_content)
        self.assertIn('href="/?view=info" aria-current="page">Info</a>', info_page)
        self.assertIn(
            'href="/?view=catalog&amp;preference=regular" aria-current="page">Catálogo</a>',
            catalog_page,
        )
        sticky_header_start = catalog_page.index('data-catalog-sticky-header')
        sticky_header_end = catalog_page.index(
            '<div class="catalog-view-bar"', sticky_header_start
        )
        sticky_header = catalog_page[sticky_header_start:sticky_header_end]
        for control in (
            "data-catalog-open-filters",
            "data-catalog-sort",
        ):
            self.assertIn(control, sticky_header)
        for control in (
            "data-catalog-heading",
            "data-catalog-result-count",
            "catalog-view-bar",
            "data-catalog-search-form",
            "data-catalog-selection-bar",
            "data-catalog-try-on",
        ):
            self.assertNotIn(control, sticky_header)
        self.assertGreater(
            catalog_page.index('data-catalog-search-form'), sticky_header_end
        )
        self.assertGreater(
            catalog_page.index('data-catalog-selection-bar'), sticky_header_end
        )
        self.assertIn('href="/?view=cart" aria-current="page"', cart_page)
        self.assertIn('id="cart-panel" data-page-panel="cart"', cart_page)
        self.assertIn(
            'href="/?view=checkout" data-cart-checkout hidden>Confirmar Pago</a>',
            cart_page,
        )
        self.assertIn('data-cart-sign-in>Inicia sesión para pagar</a>', cart_page)
        self.assertIn("ni se procesan pagos", cart_page)
        self.assertNotIn("data-cart-confirmation", cart_page)
        self.assertIn(
            '<section id="checkout-panel" data-page-panel="checkout">',
            checkout_page,
        )
        self.assertIn('data-page-panel="cart" hidden', checkout_page)
        for field_id in (
            "checkout-street",
            "checkout-street-number",
            "checkout-dwelling-type",
            "checkout-dwelling-number",
            "checkout-commune",
            "checkout-region",
            "checkout-postal-code",
        ):
            self.assertIn(f'id="{field_id}"', checkout_page)
        self.assertIn('data-checkout-payment-select required', checkout_page)
        self.assertIn(
            'data-checkout-payment-add disabled>Añadir tarjeta</button>',
            checkout_page,
        )
        self.assertGreater(
            checkout_page.index('<dialog class="profile-payment-dialog"'),
            checkout_page.index("</main>"),
        )
        self.assertIn('data-payment-form autocomplete="off"', checkout_page)
        self.assertIn("no se envían ni se guardan", checkout_page)
        self.assertIn('data-checkout-address-select', checkout_page)
        self.assertIn('data-checkout-address-manage', checkout_page)
        self.assertIn('data-checkout-form', checkout_page)
        self.assertIn("return_view=checkout", checkout_page)
        checkout_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("renderCheckoutPaymentMethods", checkout_script)
        self.assertIn(
            'checkoutAddPaymentButton?.addEventListener("click"',
            checkout_script,
        )
        self.assertIn("openPaymentDialog(true);", checkout_script)
        self.assertIn('openedFromCheckout ? paymentMethodId : ""', checkout_script)
        self.assertIn('checkoutForm?.addEventListener("submit"', checkout_script)
        home_navigation = home_page.split(
            '<nav class="page-tabs"', 1
        )[1].split("</nav>", 1)[0]
        self.assertNotIn('role="tablist"', home_navigation)
        self.assertNotIn('data-page-tab-link', home_page)
        self.assertIn('data-page-panel="catalog"', home_page)
        self.assertIn('data-page-panel="home"', catalog_page)
        self.assertIn('data-page-panel="catalog" hidden', storefront_page)
        self.assertIn('data-page-panel="home" hidden', catalog_page)
        self.assertIn('data-page-panel="catalog"', catalog_page)
        self.assertIn('href="/?view=try-on">Probador</a>', catalog_page)
        self.assertNotIn("aiuta", catalog_page.lower())
        self.assertIn('data-page-panel="try-on" hidden', home_page)
        self.assertIn(
            'href="/?view=try-on" aria-current="page">Probador</a>',
            try_on_page,
        )
        self.assertIn('data-virtual-try-on', try_on_page)
        self.assertNotIn(
            "Usaremos la foto seleccionada en Inicio y una prenda del catálogo.",
            try_on_page,
        )
        self.assertNotIn("data-vton-product-search", try_on_page)
        self.assertIn(
            '<option value="">Selecciona una prenda desde Catálogo</option>',
            try_on_page,
        )
        self.assertIn(
            'data-vton-product-list aria-labelledby="vton-product-list-label"',
            try_on_page,
        )
        self.assertIn('data-vton-garment-tooltip role="tooltip"', try_on_page)
        self.assertIn(
            'data-vton-status role="status" aria-live="polite"></p>',
            try_on_page,
        )
        self.assertNotIn(
            "Selecciona una prenda. Se requiere iniciar sesión para generar la prueba.",
            try_on_page,
        )
        self.assertNotIn("¿No tienes sesión?", try_on_page)
        self.assertIn(
            'data-vton-generate disabled>Probar</button>',
            try_on_page,
        )
        self.assertLess(
            try_on_page.index("data-vton-product-list"),
            try_on_page.index("data-vton-generate disabled>Probar</button>"),
        )
        self.assertLess(
            try_on_page.index("data-vton-person-preview"),
            try_on_page.index("data-vton-output"),
        )
        self.assertLess(
            try_on_page.index("data-vton-output"),
            try_on_page.index("data-vton-product-select"),
        )
        self.assertIn('data-page-panel="try-on" hidden', try_on_page)
        self.assertNotIn("data-vton-cart-confirm", try_on_page)
        self.assertNotIn("data-vton-cart-selection", try_on_page)
        self.assertNotIn("data-vton-confirmation", try_on_page)
        self.assertIn('data-page-panel="home" hidden', try_on_page)
        self.assertNotIn("aiuta", try_on_page.lower())
        self.assertIn('id="garment-catalog" data-garment-catalog', catalog_page)
        self.assertIn('id="home-panel"', catalog_page)
        self.assertIn("Toma o selecciona una foto", catalog_page)
        self.assertNotIn("data-startup-dialog", catalog_page)
        self.assertNotIn("data-startup-dialog", home_page)
        self.assertNotIn("Tu guía de calce personal", home_page)
        self.assertNotIn("fashion-modish-sample.png", catalog_page)
        self.assertNotIn("welcome-font-sample", catalog_page)
        self.assertNotIn("Encuentra prendas que podrían quedarte bien.", home_page)
        self.assertNotIn("RECOMENDACIÓN ORIENTATIVA", catalog_page)
        self.assertNotIn("Tu cuerpo, tus preferencias.", home_page)
        self.assertNotIn('data-dismiss-dialog', catalog_page)
        self.assertNotIn(
            "Comparamos cintura y cadera con referencias de medidas disponibles",
            catalog_page,
        )

    def test_home_has_no_timed_startup_dialog_or_visual_waits(self):
        home_page = renderizar_pagina({"view": "home"})
        app_script = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        styles = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")

        self.assertNotIn("data-startup-dialog", home_page)
        self.assertNotIn("Tu guía de calce personal", home_page)
        self.assertNotIn("Tu cuerpo, tus preferencias.", home_page)
        self.assertNotIn("showStartupDialog", app_script)
        self.assertNotIn('behavior: "smooth"', app_script)
        self.assertIn("animation-duration: 0s !important", styles)
        self.assertIn("transition-duration: 0s !important", styles)

    def test_page_hides_best_options_heading_until_a_filter_is_selected(self):
        page = renderizar_pagina({})
        home_panel = page.split('id="catalog-panel"', 1)[0]

        self.assertNotIn("Tus mejores opciones", home_panel)
        self.assertNotIn('data-carousel', home_panel)
        self.assertNotIn('data-carousel-card', home_panel)
        self.assertNotIn("Ingresa tus medidas", home_panel)
        self.assertIn(
            '<section class="wizard-step" data-wizard-panel="2" '
            'aria-labelledby="wizard-measures-title" hidden>',
            home_panel,
        )
        self.assertNotIn("Ver recomendaciones", home_panel)
        self.assertNotIn("Coloca tus medidas", page)
        self.assertNotIn("Abrir catálogo completo", page)
        self.assertNotIn('name="brand"', page)

        filtered_page = renderizar_pagina({"category": "Blusa"})
        self.assertIn("<h2>Tus mejores opciones</h2>", filtered_page)
        self.assertIn('data-carousel', filtered_page)
        self.assertIn('class="results-content" aria-live="polite"', filtered_page)
        self.assertNotIn("Coloca tus medidas", filtered_page)

    def test_product_carousel_waits_for_measurements_or_garment_filters(self):
        preference_page = renderizar_pagina({"preference": "loose"})
        self.assertNotIn('data-carousel', preference_page)
        self.assertNotIn("alternative-recommendations", preference_page)

        measurement_page = renderizar_pagina(
            {"bust": "85", "waist": "67", "hip": "93"}
        )
        self.assertIn('data-carousel', measurement_page)
        self.assertIn("alternative-recommendations", measurement_page)

        brand_page = renderizar_pagina({"brand": "Zara"})
        self.assertIn('data-carousel', brand_page)

    def test_home_includes_tricot_and_paris_listing_recommendations(self):
        page = renderizar_pagina(
            {"bust": "85", "waist": "67", "hip": "93"}
        )

        self.assertIn(
            '<h2 id="store-listing-title">Prendas de tiendas que podrían quedarte bien</h2>',
            page,
        )
        store_section = page.split(
            'id="store-listing-recommendations"', 1
        )[1].split("</section>", 1)[0]
        self.assertIn("Paris", store_section)
        self.assertIn("Tricot", store_section)
        self.assertIn('class="product-image"', store_section)
        self.assertIn('class="catalog-buy-link"', store_section)
        self.assertIn("Talla publicada:", store_section)
        self.assertIn("Referencia estimada:", store_section)
        self.assertIn("Ver medidas comparadas", store_section)
        self.assertNotIn('class="size-chart"', page)

    def test_product_color_family_preserves_accent_and_word_matching(self):
        self.assertEqual(
            servidor._product_color_family("Pantalón marrón"),
            "neutro",
        )
        self.assertEqual(
            servidor._product_color_family("Blusa azul marino"),
            "azul",
        )
        self.assertEqual(
            servidor._product_color_family("Vestido negroide"),
            "",
        )

    def test_storefront_uses_white_reference_image_without_changing_catalog_photo(self):
        storefront = servidor._storefront_content()
        target_url = "https://www.paris.cl/vestido-kathy-mesh-147860.html"
        original_image_url = servidor.CATALOG_IMAGES_BY_URL[target_url]
        white_image_url = servidor.STOREFRONT_IMAGE_OVERRIDES[target_url]
        hero_visual = storefront.split(
            '<div class="storefront-hero-visual">', 1
        )[1].split("</div>", 1)[0]
        image_links = re.findall(
            r'<a class="(?:storefront-product-image|storefront-hero-visual)"'
            r'[^>]*>.*?</a>',
            storefront,
            flags=re.DOTALL,
        )
        target_image_links = [
            link for link in image_links if target_url in link
        ]

        self.assertIn(white_image_url, hero_visual)
        self.assertNotIn(target_url, hero_visual)
        self.assertNotIn("<a ", hero_visual)
        self.assertNotIn("image-source", hero_visual)
        self.assertTrue(target_image_links)
        self.assertTrue(all(white_image_url in link for link in target_image_links))
        self.assertTrue(all(original_image_url not in link for link in target_image_links))
        self.assertIn("Imagen referencial · vestido blanco", storefront)
        self.assertEqual(original_image_url, servidor.CATALOG_IMAGES_BY_URL[target_url])

    def test_home_store_recommendations_respect_selected_garment_category(self):
        page = renderizar_pagina(
            {"bust": "85", "waist": "67", "hip": "93", "category": "Jeans"}
        )
        store_section = page.split(
            'id="store-listing-recommendations"', 1
        )[1].split("</section>", 1)[0]

        self.assertIn("Jeans", store_section)
        self.assertNotIn("Vestido", store_section)

    def test_wizard_removes_fit_and_garment_filter_controls(self):
        expected = (
            ("__all__", "38 referencias"),
            ("__top__", "27 referencias"),
            ("__bottom__", "11 referencias"),
        )
        for category_filter, count in expected:
            with self.subTest(category_filter=category_filter):
                page = renderizar_pagina(
                    {"brand": "", "category_group": category_filter}
                )

                self.assertIn(f'<span class="count">{count}</span>', page)
                wizard = page.split('id="style-wizard"', 1)[1].split("</form>", 1)[0]
                summary_step = wizard.split('data-wizard-panel="3"', 1)[1]
                self.assertNotIn('data-category-filter=', summary_step)
                self.assertNotIn('name="preference"', summary_step)
                self.assertNotIn('name="category"', summary_step)
                self.assertNotIn('name="brand"', summary_step)

    def test_category_tabs_limit_alternative_recommendations_to_selected_group(self):
        page = renderizar_pagina(
            {
                "brand": "Zara",
                "category_group": "__top__",
                "bust": "85",
                "waist": "67",
                "hip": "93",
            }
        )
        alternative_section = page.split(
            'id="alternative-recommendations"', 1
        )[1].split("</section>", 1)[0]

        if alternative_section:
            self.assertNotIn("Jeans · Fit", alternative_section)
            self.assertNotIn("Pantalon · Fit", alternative_section)

    def test_alternative_fit_carousel_excludes_main_filter_without_size_table(self):
        page = renderizar_pagina(
            {
                "bust": "85",
                "waist": "67",
                "hip": "93",
                "brand": "Zara",
                "category": "Blusa",
            }
        )

        self.assertIn(
            '<h2 id="alternative-title">Otras opciones que podrían quedarte bien</h2>',
            page,
        )
        self.assertIn("Holgura al límite", page)
        self.assertNotIn('class="size-chart"', page)
        alternative_section = page.split(
            'id="alternative-recommendations"', 1
        )[1].split("</section>", 1)[0]
        cards = alternative_section.split('<article class="product-card carousel-card"')
        self.assertFalse(
            any(
                "Zara · Zara Woman" in card and "Blusa · Fit" in card
                for card in cards
            )
        )
        self.assertIn("H&amp;M", alternative_section)
        self.assertIn("data-alternative-carousel", page)
        alternative_cards = re.findall(
            r'class="recommend-badge verdict [^"]+" hidden>(.*?)</span>',
            alternative_section,
        )
        self.assertTrue(alternative_cards)
        self.assertTrue(
            all(
                badge in {
                    "Podría quedarte bien",
                    "Ajuste al límite",
                    "Holgura al límite",
                }
                for badge in alternative_cards
            )
        )

    def test_brand_and_category_summary_reports_all_closest_ties(self):
        profile = PerfilMedidas(busto=85, cintura=67, cadera=93)
        preference = "regular"
        matches = tuple(
            (product, result)
            for product in CATALOG.prendas
            if (
                (result := CalculadoraCalce().calcular(product, profile, preference))
            ).diagnostico.etiqueta != "Revisión parcial"
            and isfinite(result.puntuacion)
        )
        minimum_score = min(result.puntuacion for _, result in matches)
        closest_matches = tuple(
            (product, result)
            for product, result in matches
            if abs(result.puntuacion - minimum_score) < 1e-9
        )
        closest_brands = tuple(
            dict.fromkeys(product.marca for product, _ in closest_matches)
        )
        closest_categories = tuple(
            dict.fromkeys(product.categoria for product, _ in closest_matches)
        )
        page = renderizar_pagina(
            {"bust": "85", "waist": "67", "hip": "93"}
        )

        self.assertIn(
            '<div><span>Marcas con mejor coincidencia</span><strong>'
            f'{", ".join(escape(brand) for brand in closest_brands)}</strong>',
            page,
        )
        self.assertIn(
            '<div><span>Tipo de ropa recomendado</span><strong>'
            f'{", ".join(escape(category) for category in closest_categories)}</strong></div>',
            page,
        )
        self.assertIn("Hay un empate entre marcas", page)
        self.assertIn("estos datos no permiten distinguir", page.lower())

    def test_vestua_image_references_cover_each_brand(self):
        catalog = CatalogoPrendas(self.repository.cargar_prendas())
        with VESTUA_IMAGES.open(encoding="utf-8") as image_file:
            image_references = json.load(image_file)

        self.assertEqual(set(image_references), set(catalog.marcas()))
        for brand, category_references in image_references.items():
            self.assertTrue(category_references)
            for category, reference in category_references.items():
                self.assertIn(category, catalog.categorias())
                self.assertIn(brand.lower(), reference["product_title"].lower())
                self.assertTrue(reference["product_size"])
                self.assertTrue(reference["image_url"].startswith("https://"))
                self.assertTrue(
                    reference["product_url"].startswith(
                        "https://www.vestua.cl/store/product/"
                    )
                )

    def test_product_images_match_the_selected_brand_and_category(self):
        with VESTUA_IMAGES.open(encoding="utf-8") as image_file:
            image_references = json.load(image_file)

        for brand, category in (("Levi's", "Jeans"), ("Nike", "Top Deportivo")):
            with self.subTest(brand=brand, category=category):
                page = renderizar_pagina({"brand": brand, "category": category})
                reference = image_references[brand][category]
                self.assertIn(
                    f'aria-label="Ver referencia de {escape(brand, quote=True)} '
                    f'{escape(category, quote=True)} en Vestua"',
                    page,
                )
                self.assertIn(
                    f'href="{reference["product_url"]}"',
                    page,
                )
                self.assertIn(
                    f'alt="Imagen referencial de '
                    f'{escape(reference["product_title"], quote=True)} en Vestua"',
                    page,
                )
                self.assertIn(
                    f'<span class="vestua-size">Talla Vestua: '
                    f'<strong>{escape(reference["product_size"])}</strong></span>',
                    page,
                )

    def test_missing_brand_category_product_does_not_use_another_brand_photo(self):
        page = renderizar_pagina(
            {
                "brand": "Nike",
                "category": "Jeans",
                "bust": "85",
                "waist": "67",
                "hip": "93",
            }
        )

        self.assertIn("No encontramos referencias con esos filtros.", page)
        self.assertNotIn("Referencia Jeans · Nike", page)
        self.assertNotIn("Nike · Nike", page)
        self.assertNotIn("data-carousel-card", page.split("data-alternative-carousel", 1)[0])
        self.assertNotIn("class=\"product-image-placeholder\"", page)

    def test_wizard_omits_brand_filters_without_changing_recommendation_details(self):
        page = renderizar_pagina(
            {"brand": "Zara", "category": "Blusa", "bust": "88", "waist": "70"}
        )
        wizard = page.split('id="style-wizard"', 1)[1].split("</form>", 1)[0]
        summary_step = wizard.split('data-wizard-panel="3"', 1)[1]

        self.assertNotIn('name="brand"', summary_step)
        self.assertNotIn('name="category"', summary_step)
        self.assertNotIn("Molde europeo / Inditex", summary_step)
        self.assertIn("Molde europeo / Inditex", page)
        self.assertNotIn('value="Europeo"', page)

    def test_fit_explanation_says_when_measurements_are_in_range(self):
        page = renderizar_pagina(
            {"brand": "Zara", "category": "Blusa", "waist": "67", "hip": "93"}
        )

        self.assertIn("dentro del rango orientativo de 2 a 8 cm", page)
        self.assertIn("tu cuerpo 67.0 cm", page)
        self.assertIn("prenda 70.0 cm", page)

    def test_profile_parses_optional_measurements(self):
        profile = PerfilMedidas.desde_formulario(
            {"bust": "92,5", "waist": "", "hip": "nan", "length": "65"}
        )

        self.assertEqual(profile.busto, 92.5)
        self.assertIsNone(profile.cintura)
        self.assertIsNone(profile.cadera)
        self.assertEqual(profile.largo, 65)

    def test_standard_size_reference_is_loaded_and_recommends_matching_size(self):
        sizes = RepositorioTallasEstandar(STANDARD_SIZES).cargar()
        recommended, exact_match = recomendar_tallas(
            PerfilMedidas(busto=87, cintura=68, cadera=95), sizes
        )

        self.assertEqual(
            [
                (
                    size.etiqueta,
                    size.europea,
                    size.estadounidense,
                    size.busto,
                    size.cintura,
                    size.cadera,
                )
                for size in sizes
            ],
            [
                ("XXS", "30/32", "00/0", "76-82", "54-62", "84-88"),
                ("XS", "34", "2/4", "82-86", "62-66", "88-92"),
                ("S", "36/38", "4/6", "86-90", "66-70", "92-98"),
                ("M", "38/40", "8/10", "90-96", "70-76", "98-102"),
                ("L", "42/44", "12/14", "96-102", "76-82", "102-108"),
                ("XL", "46/48", "16/18", "102-110", "82-90", "108-116"),
                ("XXL", "50/52", "20/22", "110-118", "90-98", "116-124"),
            ],
        )
        self.assertEqual([size.etiqueta for size in recommended], ["S"])
        self.assertTrue(exact_match)

    def test_standard_size_reference_reports_closest_size_when_measures_conflict(self):
        sizes = RepositorioTallasEstandar(STANDARD_SIZES).cargar()
        recommended, exact_match = recomendar_tallas(
            PerfilMedidas(busto=80, cintura=98, cadera=124), sizes
        )

        self.assertEqual([size.etiqueta for size in recommended], ["XXL"])
        self.assertFalse(exact_match)
        page = renderizar_pagina({"bust": "80", "waist": "99", "hip": "124"})
        self.assertIn("Son las tallas más cercanas.", page)
        self.assertNotIn("tus medidas no coinciden todas con un mismo rango", page)

    def test_bust_alone_selects_size_without_rendering_the_standard_table(self):
        sizes = RepositorioTallasEstandar(STANDARD_SIZES).cargar()
        recommended, exact_match = recomendar_tallas(
            PerfilMedidas(busto=84), sizes
        )
        page = renderizar_pagina({"bust": "84"})

        self.assertEqual([size.etiqueta for size in recommended], ["XS"])
        self.assertTrue(exact_match)
        self.assertIn('data-size-label="XS"', page)
        self.assertIn('data-size-bust-min="82.0"', page)
        self.assertNotIn('class="size-chart"', page)

    def test_page_renders_recommendations_without_the_standard_size_table(self):
        page = renderizar_pagina(
            {"bust": "85", "waist": "67", "hip": "93", "brand": "Zara"}
        )

        self.assertIn("Marcas con mejor coincidencia", page)
        self.assertIn("Tipo de ropa recomendado", page)
        self.assertNotIn("Talla(s) según tabla estándar", page)
        self.assertIn(
            "La talla se estima con busto/pecho, cintura y cadera. El cálculo de "
            "calce de las prendas considera cintura y cadera, ya que las fichas "
            "importadas de Vestua no publican medidas físicas exactas.</span>",
            page,
        )
        self.assertIn('aria-describedby="recommendations-help"', page)
        self.assertNotIn(">?</button>", page)
        self.assertIn('data-size-bust-min="76.0"', page)
        self.assertIn('data-size-waist-max="62.0"', page)
        self.assertIn('data-size-hip-max="88.0"', page)
        self.assertIn('<h4 class="wizard-summary-heading">Tallas estimadas</h4>', page)
        self.assertIn('data-palette-summary-colors', page)
        self.assertNotIn(
            '<p class="sub">Filtra por marca o tipo de prenda para comparar',
            page,
        )
        self.assertIn("<strong>S (EU 36/38) (EE.UU. 4/6)</strong>", page)
        self.assertNotIn("Tabla Estándar de Tallas", page)
        self.assertNotIn('class="size-chart"', page)
        self.assertNotIn("Medidas corporales en centímetros", page)
        self.assertNotIn("El archivo adjunto no contiene tablas oficiales por marca", page)
        self.assertNotIn("Esta referencia estándar no garantiza equivalencia con una marca", page)
        self.assertIn('data-size-eu="30/32"', page)
        self.assertIn('data-size-us="00/0"', page)
        for size, us_size in (
            ("XXS", "00/0"),
            ("XS", "2/4"),
            ("S", "4/6"),
            ("M", "8/10"),
            ("L", "12/14"),
            ("XL", "16/18"),
            ("XXL", "20/22"),
        ):
            self.assertIn(f'data-size-label="{size}"', page)
            self.assertIn(f'data-size-us="{us_size}"', page)
        self.assertIn('id="measurement-bust"', page)
        self.assertIn("parte más amplia del pecho", page)
        self.assertNotIn("Ver catálogo completo", page)
        self.assertNotIn("Guardar medidas", page)
        self.assertNotIn('class="remember-me"', page)
        self.assertIn(
            "Mide alrededor de la parte más estrecha de la cintura "
            "(usualmente justo por encima del ombligo)",
            page,
        )
        self.assertIn(
            "Junta los pies y mide alrededor de la parte más ancha de las "
            "caderas y glúteos.",
            page,
        )
        self.assertEqual(page.count('class="measurement-help-trigger"'), 4)
        self.assertEqual(page.count('class="measurement-tooltip"'), 4)
        self.assertNotIn('class="measurement-help">', page)
        for field in ("bust", "waist", "hip"):
            self.assertIn(f'id="measurement-{field}"', page)
        self.assertNotIn('id="measurement-length"', page)
        self.assertIn('data-standard-size-ranges hidden', page)


if __name__ == "__main__":
    unittest.main()
