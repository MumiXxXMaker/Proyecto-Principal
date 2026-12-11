import base64
import binascii
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from heapq import heappop, heappush
from html import escape
from http.client import IncompleteRead
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from pathlib import Path
from dataclasses import replace
from functools import lru_cache
import gzip
import io
import json
from math import isfinite
import os
import re
import socket
from statistics import median
import struct
import subprocess
import sys
import time
import uuid
from typing import Dict, MutableMapping, Optional, Tuple
import unicodedata
from urllib.parse import parse_qs, quote, urlencode, urlparse
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import webbrowser

from medidas.perfil_medidas import PerfilMedidas
from medidas.tallas import RepositorioTallasEstandar, recomendar_tallas
from metricas.calculadora_calce import CalculadoraCalce, PREFERENCIAS_CALCE
from metricas.resultado_calce import ResultadoCalce
from prendas import (
    CatalogoPrendas,
    Prenda,
    ProductoVestua,
    RepositorioExcelPrendas,
    RepositorioVestua,
)


ROOT = Path(__file__).resolve().parents[1]
WEB_DIRECTORY = Path(__file__).resolve().parent
ANDROID_APK_PATH = WEB_DIRECTORY / "downloads" / "CalceWardrobe.apk"
ASSET_LINKS_PATH = WEB_DIRECTORY / ".well-known" / "assetlinks.json"


@lru_cache(maxsize=16)
def _cached_static_asset(
    path: str,
    modified_ns: int,
    size: int,
) -> bytes:
    return Path(path).read_bytes()


@lru_cache(maxsize=16)
def _cached_gzip_static_asset(
    path: str,
    modified_ns: int,
    size: int,
) -> bytes:
    return gzip.compress(
        _cached_static_asset(path, modified_ns, size),
        compresslevel=5,
        mtime=0,
    )


def _load_environment_file(
    path: Path,
    environment: Optional[MutableMapping[str, str]] = None,
) -> None:
    try:
        contents = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return
    except OSError as error:
        raise RuntimeError(f"No se pudo leer la configuración local {path}.") from error

    target_environment = os.environ if environment is None else environment
    for line in contents.splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("export "):
            entry = entry[len("export "):].lstrip()
        key, separator, value = entry.partition("=")
        key = key.strip()
        if not separator or not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        target_environment.setdefault(key, value)


_load_environment_file(ROOT / ".env")
MATRIX_PATH = ROOT / "data" / "Matriz_Medidas_Marcas_Vestua.xlsx"
SIZE_CHART_PATH = ROOT / "data" / "Tabla_estandar.xlsx"
HOST = "127.0.0.1"
PORT = 4173
IS_RENDER = os.environ.get("RENDER", "").lower() == "true"
SUPABASE_URL = os.environ.get(
    "SUPABASE_URL", "https://twhszjxhmimqlzthlbgy.supabase.co"
).rstrip("/")
SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
SUPABASE_CAPTCHA_SITE_KEY = os.environ.get(
    "SUPABASE_CAPTCHA_SITE_KEY", ""
).strip()
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
CLAMAV_HOST = os.environ.get("CLAMAV_HOST", "").strip()
try:
    CLAMAV_PORT = int(os.environ.get("CLAMAV_PORT", "3310"))
except ValueError as error:
    raise RuntimeError("CLAMAV_PORT debe ser un puerto válido.") from error
if not 1 <= CLAMAV_PORT <= 65535:
    raise RuntimeError("CLAMAV_PORT debe ser un puerto válido.")
CLAMAV_REQUIRED_DEFAULT = "true" if IS_RENDER else "false"
CLAMAV_REQUIRED_VALUE = os.environ.get(
    "CLAMAV_REQUIRED",
    CLAMAV_REQUIRED_DEFAULT,
).strip().lower()
if CLAMAV_REQUIRED_VALUE not in {"true", "false"}:
    raise RuntimeError("CLAMAV_REQUIRED debe ser true o false.")
CLAMAV_REQUIRED = CLAMAV_REQUIRED_VALUE == "true"
RAPIDAPI_KEY = os.environ.get("RAPIDAPI_KEY", "").strip()
RAPIDAPI_DIFFUSION_KEY = (
    os.environ.get("RAPIDAPI_DIFFUSION_KEY", "").strip() or RAPIDAPI_KEY
)
RAPIDAPI_REFINER_KEY = (
    os.environ.get("RAPIDAPI_REFINER_KEY", "").strip() or RAPIDAPI_KEY
)
RAPIDAPI_VTON4_KEY = (
    os.environ.get("RAPIDAPI_VTON4_KEY", "").strip() or RAPIDAPI_KEY
)
RAPIDAPI_CLOTHING_TRYON_KEY = (
    os.environ.get("RAPIDAPI_CLOTHING_TRYON_KEY", "").strip() or RAPIDAPI_KEY
)
RAPIDAPI_HOST = "try-on-clothes-pro.p.rapidapi.com"
RAPIDAPI_ENDPOINT = (
    f"https://{RAPIDAPI_HOST}/portrait/editing/try-on-clothes-pro"
)
RAPIDAPI_TASK_RESULT_ENDPOINT = (
    f"https://{RAPIDAPI_HOST}/api/rapidapi/query-async-task-result"
)
DATATOBIZ_RAPIDAPI_KEY = os.environ.get("DATATOBIZ_RAPIDAPI_KEY", "").strip()
DATATOBIZ_RAPIDAPI_HOST = "virtual-try-on2.p.rapidapi.com"
DATATOBIZ_RAPIDAPI_ENDPOINT = (
    f"https://{DATATOBIZ_RAPIDAPI_HOST}/clothes-virtual-tryon"
)
DIFFUSION_RAPIDAPI_HOST = "try-on-diffusion.p.rapidapi.com"
DIFFUSION_RAPIDAPI_ENDPOINT = (
    f"https://{DIFFUSION_RAPIDAPI_HOST}/try-on-file"
)
REFINER_RAPIDAPI_HOST = "try-on-clothes-refiner.p.rapidapi.com"
REFINER_RAPIDAPI_ENDPOINT = (
    f"https://{REFINER_RAPIDAPI_HOST}/portrait/enhance/try-on-clothes-refiner"
)
REFINER_RAPIDAPI_TASK_RESULT_ENDPOINT = (
    f"https://{REFINER_RAPIDAPI_HOST}/api/rapidapi/query-async-task-result"
)
VTON4_RAPIDAPI_HOST = "virtual-try-on4.p.rapidapi.com"
VTON4_RAPIDAPI_ENDPOINT = f"https://{VTON4_RAPIDAPI_HOST}/tryon"
CLOTHING_TRYON_RAPIDAPI_HOST = (
    "clothing-try-on-api-see-how-clothes-look-on-a-person.p.rapidapi.com"
)
CLOTHING_TRYON_RAPIDAPI_ENDPOINT = (
    f"https://{CLOTHING_TRYON_RAPIDAPI_HOST}/v1/try-on/clothes"
)
MAX_VTON_IMAGE_BYTES = 5 * 1024 * 1024
MAX_VTON_REQUEST_BYTES = 8 * 1024 * 1024
MAX_CATALOG_IMAGE_BYTES = 20 * 1024 * 1024
MAX_RAPIDAPI_IMAGE_BYTES = 5 * 1024 * 1024
MAX_RAPIDAPI_RESPONSE_BYTES = 1024 * 1024
MAX_DATATOBIZ_RESPONSE_BYTES = 20 * 1024 * 1024
MAX_PRIVATE_IMAGE_BYTES = 10 * 1024 * 1024
MAX_PRIVATE_IMAGE_PIXELS = 30_000_000
PRIVATE_IMAGE_BUCKET = "user-profile-photos"
RAPIDAPI_EARLY_POLL_INTERVALS_SECONDS = (1, 2, 2)
RAPIDAPI_POLL_INTERVAL_SECONDS = 5


class TryOnProvidersError(Exception):
    def __init__(
        self,
        primary_error: Exception,
        fallback_error: Exception,
        primary_name: str = "Try on Clothes Pro",
        fallback_name: str = "DataToBiz",
    ):
        self.primary_error = primary_error
        self.fallback_error = fallback_error
        self.primary_name = primary_name
        self.fallback_name = fallback_name
        super().__init__("Fallaron la API principal y la alternativa.")


class TryOnAutomaticProvidersError(Exception):
    def __init__(self, failures: Tuple[Tuple[str, Exception], ...]):
        self.failures = failures
        super().__init__("Fallaron los proveedores disponibles del modo Automático.")


REPOSITORY = RepositorioExcelPrendas(MATRIX_PATH)
VARIABLES = REPOSITORY.cargar_variables()
STANDARD_SIZES = RepositorioTallasEstandar(SIZE_CHART_PATH).cargar()
VESTUA_IMAGES_PATH = ROOT / "data" / "vestua_images.json"
with VESTUA_IMAGES_PATH.open(encoding="utf-8") as image_file:
    VESTUA_IMAGES = json.load(image_file)
VESTUA_CATALOG_PATH = ROOT / "data" / "vestua_catalog.json"
VESTUA_PRODUCTS = RepositorioVestua(VESTUA_CATALOG_PATH).cargar()
VESTUA_IMAGES_BY_URL = {
    reference["product_url"]: reference
    for brand_references in VESTUA_IMAGES.values()
    for reference in brand_references.values()
    if reference.get("product_url")
}
WOMENSWEAR_CATALOG_PATH = ROOT / "data" / "tiendas_mujer.json"
with WOMENSWEAR_CATALOG_PATH.open(encoding="utf-8") as catalog_file:
    WOMENSWEAR_DATA = json.load(catalog_file)
WOMENSWEAR_PRODUCTS = tuple(
    ProductoVestua(
        id=item["id"],
        titulo=item["title"],
        categorias_catalogo=item["catalog_categories"],
        tipo_prenda=item["type"],
        marca=item["brand"],
        categoria_referencia=item["reference_category"],
        talla=item["size"],
        precio_clp=item["price_clp"],
        url=item["url"],
        fecha_consulta=WOMENSWEAR_DATA["checked_at"],
    )
    for item in WOMENSWEAR_DATA["products"]
)
WOMENSWEAR_IMAGES_BY_URL = {
    item["url"]: item["image_url"] for item in WOMENSWEAR_DATA["products"]
}
WOMENSWEAR_STORES_BY_URL = {
    item["url"]: item["store"] for item in WOMENSWEAR_DATA["products"]
}
CATALOG_SIZES_BY_URL = {
    item["url"]: tuple(
        size.strip()
        for size in item.get("available_sizes", [])
        if isinstance(size, str) and size.strip()
    )
    for item in WOMENSWEAR_DATA["products"]
    if item["store"] == "Paris"
}
CATALOG_OUT_OF_STOCK_SIZES_BY_URL = {
    item["url"]: frozenset(
        size.strip().casefold()
        for size in (
            item.get("out_of_stock_sizes")
            if isinstance(item.get("out_of_stock_sizes"), list)
            else []
        )
        if isinstance(size, str) and size.strip()
    )
    for item in WOMENSWEAR_DATA["products"]
    if item["store"] == "Paris"
}
CATALOG_IMAGES_BY_URL = {
    **{
        url: reference["image_url"]
        for url, reference in VESTUA_IMAGES_BY_URL.items()
    },
    **WOMENSWEAR_IMAGES_BY_URL,
}
CATALOG_STORES_BY_URL = {
    **{url: "Vestua" for url in VESTUA_IMAGES_BY_URL},
    **WOMENSWEAR_STORES_BY_URL,
}
CATALOG_STORES = tuple(sorted(set(CATALOG_STORES_BY_URL.values())))
STOREFRONT_IMAGE_OVERRIDES = {
    "https://www.paris.cl/vestido-kathy-mesh-147860.html": (
        "https://cl-cenco-pim-resizer.ecomm.cencosud.com/unsafe/adaptive-fit-in/"
        "792x1068/prd-cl/product-medias/9173ec32-7a10-4c4d-92c8-a74376f84fad/"
        "MKV9BF9277/MKV9BF9277-1/1757196623064-MKV9BF9277-1-1.jpg"
    ),
}


def _is_footwear(product: ProductoVestua) -> bool:
    product_details = " ".join(
        (product.titulo, product.tipo_prenda, product.categorias_catalogo)
    )
    normalized_details = _normalize_search_text(product_details)
    return bool(
        re.search(
            r"\b(?:calzad\w*|zapat\w*|sandali\w*|botin\w*|bota\w*|"
            r"mocasin\w*|alpargat\w*|pantufl\w*|tacon\w*|taco\w*|"
            r"stiletto\w*|oxford\w*|loafer\w*|sneaker\w*|shoe\w*|"
            r"boot\w*|heel\w*|sandal\w*|slipper\w*|chancl\w*|"
            r"chala\w*|ojota\w*)\b",
            normalized_details,
        )
    )


def _is_mens_or_childrenswear(product: ProductoVestua) -> bool:
    details = " ".join(
        (product.titulo, product.tipo_prenda, product.categorias_catalogo)
    )
    # “Baby tee” es el nombre de un corte de polera de mujer, no una prenda para bebé.
    details = re.sub(r"\bbaby[ -]+tee\b", " ", details, flags=re.IGNORECASE)
    normalized_details = _normalize_search_text(details)
    explicitly_menswear = re.search(
        r"\b(?:hombres?|masculin[oa]s?|men|mens|male|caballeros?)\b",
        normalized_details,
    )
    explicitly_childrenswear = re.search(
        r"\b(?:niñ[oa]s?|ninos?|infantil(?:es)?|kids|juniors?|baby|babies|"
        r"bebes?|toddlers?|children|child|boys|girls)\b",
        details,
        re.IGNORECASE,
    ) or re.search(
        r"\b(?:niños?|ninos?|infantil(?:es)?|kids|juniors?|baby|babies|"
        r"bebes?|toddlers?|children|child|boys|girls)\b",
        normalized_details,
    ) or re.search(
        r"\b(?:para|de|hasta)\s+ninas?\b|\bninas?\s+hasta\s+\d+\s+anos?\b",
        normalized_details,
    ) or re.search(
        r"\bboy\b(?!\s+short\s+bikini\b)",
        normalized_details,
    )
    return bool(explicitly_menswear or explicitly_childrenswear)


@lru_cache(maxsize=1_024)
def _normalize_search_text(value: str) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFD", value.casefold())
        if unicodedata.category(character) != "Mn"
    )


def _catalog_search_matches(searchable: str, query: str) -> bool:
    return all(
        re.search(rf"\b{re.escape(term)}\b", searchable)
        for term in query.split()
    )


_PRODUCT_COLOR_FAMILIES = tuple(
    (_normalize_search_text(term), family)
    for term, family in {
        "negro": "oscuro", "negra": "oscuro", "negros": "oscuro",
        "blanco": "claro", "blanca": "claro", "marfil": "claro",
        "crudo": "claro", "beige": "neutro", "arena": "neutro",
        "camel": "neutro", "cafe": "neutro", "marron": "neutro",
        "chocolate": "neutro", "gris": "neutro", "azul": "azul",
        "celeste": "azul", "marino": "azul", "denim": "azul",
        "rojo": "rojo", "burdeo": "rojo", "vino": "rojo",
        "rosado": "rosa", "rosa": "rosa", "verde": "verde",
        "oliva": "verde", "amarillo": "amarillo", "ocre": "amarillo",
        "naranjo": "naranja", "lila": "violeta", "morado": "violeta",
    }.items()
)


@lru_cache(maxsize=16_384)
def _product_color_family(title: str) -> str:
    title_words = set(re.findall(r"\w+", _normalize_search_text(title)))
    return next(
        (family for term, family in _PRODUCT_COLOR_FAMILIES if term in title_words),
        "",
    )


VTON_UPPER_BODY_TYPES = frozenset(
    _normalize_search_text(value)
    for value in (
        "Accesorio",
        "Bata",
        "Blazer",
        "Blusa",
        "Body",
        "Camisa",
        "Camisola",
        "Cardigan",
        "Chaleco",
        "Chaqueta",
        "Corset",
        "Enterito",
        "Kimono",
        "Parka",
        "Peto",
        "Pijama",
        "Polera",
        "Polerón",
        "Sweater",
        "Top",
    )
)
VTON_LOWER_BODY_TYPES = frozenset(
    _normalize_search_text(value)
    for value in (
        "Buzo",
        "Calza",
        "Falda",
        "Jeans",
        "Pantalón",
        "Shorts",
    )
)
BUDGET_OUTFIT_EXCLUDED_UPPER_TYPES = frozenset(
    _normalize_search_text(value)
    for value in ("Accesorio", "Enterito", "Pijama")
)
EXCLUDED_CATALOG_FILTER_TYPES = frozenset(
    _normalize_search_text(value)
    for value in ("Ropa interior", "Ropa de playa", "Ropa")
)


CATALOG_PRODUCTS = tuple(
    product
    for product in (*VESTUA_PRODUCTS, *WOMENSWEAR_PRODUCTS)
    if not _is_footwear(product)
    and not _is_mens_or_childrenswear(product)
    and (
        (image_url := CATALOG_IMAGES_BY_URL.get(product.url))
        and urlparse(image_url).scheme == "https"
        and urlparse(image_url).netloc
    )
)
CATALOG_PRODUCTS_BY_URL = {product.url: product for product in CATALOG_PRODUCTS}
CATALOG_SEARCH_TEXT_BY_URL = {
    product.url: _normalize_search_text(
        " ".join(
            (
                CATALOG_STORES_BY_URL.get(product.url, "Vestua"),
                product.titulo,
                product.marca,
                product.categorias_catalogo,
                product.tipo_prenda,
            )
        )
    )
    for product in CATALOG_PRODUCTS
}
CATALOG_TYPES = tuple(sorted(
    {
        product_type
        for product_type in {product.tipo_prenda for product in CATALOG_PRODUCTS}
        if _normalize_search_text(product_type) not in EXCLUDED_CATALOG_FILTER_TYPES
    },
    key=str.casefold,
))
CATALOG_SIZES = tuple(sorted(
    {product.talla or "No indicada" for product in CATALOG_PRODUCTS},
    key=str.casefold,
))
CATALOG_BRANDS = tuple(sorted(
    {product.marca or "No indicada" for product in CATALOG_PRODUCTS},
    key=str.casefold,
))
WOMENSWEAR_STORES = (
    ("Paris", "https://www.paris.cl/mujer/"),
    ("Tricot", "https://www.tricot.cl/mujer"),
)
CATALOG_PAGE_SIZE = 20
CATALOG_SORT_OPTIONS = (
    ("fit-asc", "Mejor calce"),
    ("fit-desc", "Peor calce"),
    ("price-asc", "Precio: menor a mayor"),
    ("price-desc", "Precio: mayor a menor"),
)


def _virtual_try_on_category_for_type(product_type: str) -> str:
    normalized_type = _normalize_search_text(product_type)
    if normalized_type in EXCLUDED_CATALOG_FILTER_TYPES:
        return "excluded"
    if normalized_type == "vestido":
        return "dresses"
    if normalized_type in VTON_UPPER_BODY_TYPES:
        return "upper_body"
    if normalized_type in VTON_LOWER_BODY_TYPES:
        return "lower_body"
    return "other"


def _virtual_try_on_category(product: ProductoVestua) -> str:
    return _virtual_try_on_category_for_type(product.tipo_prenda)


def _catalog_type_filter_groups(
    types: Tuple[str, ...],
) -> Tuple[Tuple[str, Tuple[str, ...]], ...]:
    categories = (
        ("Prendas superiores", "upper_body"),
        ("Prendas inferiores", "lower_body"),
        ("Vestidos", "dresses"),
        ("Otras prendas", "other"),
    )
    return tuple(
        (
            label,
            tuple(
                product_type
                for product_type in types
                if _virtual_try_on_category_for_type(product_type) == category
            ),
        )
        for label, category in categories
    )


def _has_vestua_listing(prenda) -> bool:
    reference = VESTUA_IMAGES.get(prenda.marca, {}).get(prenda.categoria, {})
    product_url = urlparse(reference.get("product_url", ""))
    image_url = urlparse(reference.get("image_url", ""))
    path_parts = product_url.path.strip("/").split("/")
    return bool(
        reference.get("product_title")
        and product_url.scheme == "https"
        and product_url.netloc == "www.vestua.cl"
        and len(path_parts) >= 3
        and path_parts[:2] == ["store", "product"]
        and path_parts[2].isdigit()
        and image_url.scheme == "https"
        and reference.get("image_url")
    )


CATALOG = CatalogoPrendas(
    prenda for prenda in REPOSITORY.cargar_prendas() if _has_vestua_listing(prenda)
)
CALCULATOR = CalculadoraCalce()
_CATEGORY_REFERENCES = {}
for _category in CATALOG.categorias():
    _category_references = CATALOG.filtrar(categoria=_category)
    if _category_references:
        _representative = _category_references[0]
        _CATEGORY_REFERENCES[_category] = replace(
            _representative,
            cintura=median(item.cintura for item in _category_references),
            cadera=median(item.cadera for item in _category_references),
        )
_BRAND_CATEGORY_REFERENCES = {
    (prenda.marca, prenda.categoria): prenda
    for prenda in CATALOG.prendas
}
MEASUREMENT_FIELDS = (
    ("bust", "Pecho/Busto", "40", "200", "0.5", "p. ej. 90"),
    ("waist", "Cintura", "40", "180", "0.5", "p. ej. 74"),
    ("hip", "Cadera", "40", "200", "0.5", "p. ej. 100"),
)
BRAND_MOLD_ORIGINS = {
    "Zara": "europeo / Inditex",
    "H&M": "europeo",
    "Mango": "europeo / Inditex",
    "ASOS": "europeo / británico",
    "Levi's": "americano",
    "Nike": "americano",
}
CATEGORY_GROUPS = {
    "__all__": CATALOG.categorias(),
    "__top__": ("Blusa", "Polera", "Top Deportivo", "Blazer", "Vestido"),
    "__bottom__": ("Pantalon", "Pantalón", "Jeans"),
}
IMPACT_PRIORITY = {"Muy Alto": 0, "Alto": 1, "Medio": 2, "Bajo": 3}
MEASUREMENT_HELP = {
    "bust": (
        "Mide alrededor de la parte más amplia del pecho, manteniendo la cinta "
        "horizontal y sin apretar."
    ),
    "waist": (
        "Mide alrededor de la parte más estrecha de la cintura "
        "(usualmente justo por encima del ombligo)"
    ),
    "hip": (
        "Junta los pies y mide alrededor de la parte más ancha de las "
        "caderas y glúteos."
    ),
}


def _reference_for_listing(
    product: ProductoVestua,
) -> Tuple[Optional[Prenda], str]:
    category = product.categoria_referencia
    if category is None:
        return None, ""
    reference = _BRAND_CATEGORY_REFERENCES.get((product.marca, category))
    if reference is not None:
        return reference, f"{category} · referencia de matriz para {product.marca}"
    reference = _CATEGORY_REFERENCES.get(category)
    if reference is None:
        return None, ""
    return reference, f"{category} · referencia promedio del catálogo"


@lru_cache(maxsize=512)
def _calculate_fit(
    prenda: Prenda,
    perfil: PerfilMedidas,
    preferencia: str,
) -> ResultadoCalce:
    return CALCULATOR.calcular(prenda, perfil, preferencia)


def _option(value: str, label: str, selected: str) -> str:
    selected_attribute = " selected" if value == selected else ""
    return (
        f'<option value="{escape(value, quote=True)}"'
        f'{selected_attribute}>{escape(label)}</option>'
    )


def _measurement_fields(query: Dict[str, str]) -> str:
    fields = []
    for key, label, minimum, maximum, step, placeholder in MEASUREMENT_FIELDS:
        optional = " <small>cm</small>"
        value = escape(query.get(key, ""), quote=True)
        help_text = MEASUREMENT_HELP.get(key)
        help_button = (
            f'<button class="measurement-help-trigger" type="button" '
            f'aria-label="Ayuda para {escape(label, quote=True)}" '
            f'aria-describedby="measurement-help-{key}">'
            '<svg class="measurement-help-icon" aria-hidden="true" viewBox="0 0 12 12">'
            '<path d="M6 5.3v3.2M6 3.5h.01"/></svg></button>'
            f'<span class="measurement-tooltip" id="measurement-help-{key}" role="tooltip">'
            f'{escape(help_text)}</span>'
            if help_text
            else ""
        )
        fields.append(
            f'<div class="measurement-field"><div class="field-label">'
            f'<label for="measurement-{key}">{escape(label)}{optional}</label>'
            f'{help_button}</div>'
            f'<input class="measurement-input" id="measurement-{key}" name="{key}" '
            f'type="number" min="{minimum}" max="{maximum}" '
            f'step="{step}" placeholder="{placeholder}" inputmode="decimal" value="{value}">'
            '</div>'
        )
    return "".join(fields)


def _personal_recommendations(
    perfil: PerfilMedidas,
    preferencia: str,
    catalog_url: str = "/?view=catalog",
) -> str:
    coincidencias = []
    for prenda in CATALOG.prendas:
        resultado = CALCULATOR.calcular(prenda, perfil, preferencia)
        if not isfinite(resultado.puntuacion) or resultado.diagnostico.etiqueta == "Revisión parcial":
            continue
        coincidencias.append((prenda, resultado))

    tallas, coincide_todo = recomendar_tallas(perfil, STANDARD_SIZES)
    if not coincidencias:
        summary = (
            '<p class="sub">Completa medidas corporales para comparar las marcas '
            "y tipos de prenda que cuentan con datos suficientes.</p>"
        )
        brand = "Aún sin datos suficientes"
        category = "Aún sin datos suficientes"
        brand_origin = None
        brand_label = "Marca más recomendada"
        category_label = "Tipo de ropa recomendado"
    else:
        puntuacion_minima = min(
            resultado.puntuacion for _, resultado in coincidencias
        )
        mejores = tuple(
            (prenda, resultado)
            for prenda, resultado in coincidencias
            if abs(resultado.puntuacion - puntuacion_minima) < 1e-9
        )
        marcas = tuple(dict.fromkeys(prenda.marca for prenda, _ in mejores))
        categorias = tuple(dict.fromkeys(prenda.categoria for prenda, _ in mejores))
        brand = ", ".join(escape(marca) for marca in marcas)
        category = ", ".join(escape(tipo) for tipo in categorias)
        brand_origin = BRAND_MOLD_ORIGINS.get(marcas[0]) if len(marcas) == 1 else None
        brand_label = (
            "Marcas con mejor coincidencia"
            if len(marcas) > 1
            else "Marca más recomendada"
        )
        category_label = (
            "Tipos de ropa con mejor coincidencia"
            if len(categorias) > 1
            else "Tipo de ropa recomendado"
        )
        summary = (
            '<p class="sub">Las referencias mostradas tienen la menor diferencia '
            "respecto a tus medidas.</p>"
            if len(marcas) == 1
            else '<p class="sub">Hay un empate entre marcas. La matriz repite las '
            "mismas medidas por categoría, así que estos datos no permiten "
            "distinguir el calce entre ellas.</p>"
        )

    if not tallas:
        sizes = "Ingresa busto, cintura o cadera"
        size_note = ""
    else:
        sizes = ", ".join(
            escape(talla.etiqueta)
            + (
                f" (EU {escape(talla.europea)})"
                if talla.europea
                else ""
            )
            + (
                f" (EE.UU. {escape(talla.estadounidense)})"
                if talla.estadounidense
                else ""
            )
            for talla in tallas
        )
        size_note = (
            "Todas las medidas ingresadas están dentro de estos rangos."
            if coincide_todo
            else "Son las tallas más cercanas."
        )
    brand_origin_markup = (
        f'<small class="brand-mold-origin">Molde {escape(brand_origin)}</small>'
        if coincidencias and brand_origin
        else ""
    )

    return (
        '<section class="personal-recommendations" aria-label="Resumen de recomendaciones">'
        '<div class="help-heading">'
        '<button class="measurement-help-trigger" type="button" '
        'aria-label="Ayuda sobre recomendaciones según tus medidas" '
        'aria-describedby="recommendations-help">'
        '<svg class="measurement-help-icon" aria-hidden="true" viewBox="0 0 12 12">'
        '<path d="M6 5.3v3.2M6 3.5h.01"/></svg></button>'
        '<span class="measurement-tooltip" id="recommendations-help" role="tooltip">'
        "La talla se estima con busto/pecho, cintura y cadera. El cálculo de "
        "calce de las prendas considera cintura y cadera, ya que las fichas "
        "importadas de Vestua no publican medidas físicas exactas.</span></div>"
        f"{summary}"
        '<div class="recommendation-summary">'
        f'<div><span>{brand_label}</span><strong>{brand}</strong>'
        f'{brand_origin_markup}</div>'
        f'<div><span>{category_label}</span><strong>{category}</strong></div>'
        f'<div><span>Talla alfa</span><strong>{sizes}</strong>'
        f'<small>{escape(size_note)}</small></div>'
        "</div>"
        "</section>"
    )


def _format_price(price: Optional[int]) -> str:
    if price is None:
        return "Precio no disponible"
    return f"${price:,}".replace(",", ".")


def _catalog_product_card(
    product: ProductoVestua,
    reference: Optional[object],
    result: Optional[ResultadoCalce],
    reference_label: str,
    indice: int,
    preferencia: str,
    perfil: PerfilMedidas,
    show_fit_summary: bool = False,
) -> str:
    store = CATALOG_STORES_BY_URL.get(product.url, "Vestua")
    available_sizes = CATALOG_SIZES_BY_URL.get(product.url, ())
    out_of_stock_sizes = CATALOG_OUT_OF_STOCK_SIZES_BY_URL.get(
        product.url,
        frozenset(),
    )
    image_url = CATALOG_IMAGES_BY_URL.get(product.url, "")
    price_value = "" if product.precio_clp is None else str(product.precio_clp)
    image = (
        f'<img class="catalog-image" src="{escape(image_url, quote=True)}" '
        f'alt="Imagen referencial de {escape(product.titulo, quote=True)}" loading="lazy" '
        'referrerpolicy="no-referrer">'
        if image_url
        else '<span class="catalog-image-placeholder">Imagen no disponible</span>'
    )
    fit_score = (
        f"{result.puntuacion:.6f}"
        if result and isfinite(result.puntuacion)
        else ""
    )
    fit_label = (
        f"Estimación: {result.diagnostico.etiqueta}"
        if result
        else "Sin referencia para comparar cintura y cadera"
    )
    has_measurements = any(
        value is not None
        for value in (perfil.busto, perfil.cintura, perfil.cadera)
    )
    fit_badge_label = (
        result.diagnostico.etiqueta
        if result and has_measurements
        else "Sin referencia de calce" if has_measurements else ""
    )
    if (
        has_measurements
        and result
        and result.diagnostico.etiqueta == "Ingresa tus medidas"
    ):
        fit_badge_label = "Ingresa tus medidas"
    elif (
        has_measurements
        and result
        and result.diagnostico.etiqueta == "Revisión parcial"
    ):
        fit_badge_label = "Completa cintura y cadera"
    fit_badge_class = (
        result.diagnostico.clase_css
        if result and result.diagnostico.clase_css
        else "partial"
    )
    fit_badge_markup = (
        f'<span class="catalog-fit-badge {escape(fit_badge_class, quote=True)}" hidden>'
        f'{escape(fit_badge_label)}</span>'
        if fit_badge_label
        else ""
    )
    fit_summary = ""
    if show_fit_summary and result:
        comparisons = [
            f"{measure.nombre}: tú {_format_measure(measure.cuerpo)}, "
            f"prenda {_format_measure(measure.prenda)} "
            f"(holgura {_format_difference(measure.holgura)})"
            for measure in result.medidas
            if measure.cuerpo is not None
        ]
        missing_measures = [
            measure.nombre.lower()
            for measure in result.medidas
            if measure.cuerpo is None
        ]
        summary_text = (
            "Comparación referencial con tus medidas: " + " · ".join(comparisons)
            if comparisons
            else "Ingresa tus medidas para estimar cómo podría quedarte esta prenda."
        )
        if missing_measures:
            summary_text += f" · Falta ingresar {', '.join(missing_measures)}."
        fit_summary = f'<p class="catalog-fit-description recommendation-fit-summary">{escape(summary_text)}</p>'
    def render_size_option(size: str) -> str:
        out_of_stock = size.casefold() in out_of_stock_sizes
        attributes = ' disabled class="catalog-size-unavailable"' if out_of_stock else ""
        label = f"{size} — Sin stock" if out_of_stock else size
        return (
            f'<option value="{escape(size, quote=True)}"{attributes}>'
            f'{escape(label)}</option>'
        )

    size_field = (
        '<label class="catalog-purchase-field"><span>Talla a llevar</span>'
        '<select data-catalog-size-choice required>'
        '<option value="" selected disabled>Selecciona una talla</option>'
        + "".join(
            render_size_option(size) for size in available_sizes
        )
        + '</select></label>'
        if store == "Paris" and available_sizes
        else (
            '<label class="catalog-purchase-field"><span>Talla a llevar</span>'
            '<input type="text" maxlength="32" autocomplete="off" placeholder="Ej.: M" '
            'data-catalog-size-choice required></label>'
        )
    )
    purchase_controls = (
        '<div class="catalog-purchase-controls">'
        '<label class="catalog-purchase-field"><span>Cantidad</span>'
        '<input type="number" min="1" step="1" value="1" inputmode="numeric" '
        'data-catalog-quantity></label>'
        f'{size_field}'
        '</div>'
        if store != "Vestua"
        else ""
    )
    published_size = (
        f"Talla publicada: {product.talla or 'No indicada'}"
        if store != "Paris"
        else ""
    )
    published_size_markup = (
        f'<span class="catalog-product-size">{escape(published_size)}</span>'
        if published_size
        else ""
    )
    return f"""<article class="catalog-item" data-catalog-card
      data-catalog-id="{escape(product.id, quote=True)}"
      data-catalog-size="{escape(product.talla or 'No indicada', quote=True)}"
      data-catalog-bust="{escape(_format_measure(perfil.busto), quote=True)}"
      data-catalog-store="{escape(store, quote=True)}"
      data-catalog-brand="{escape(product.marca or 'No indicada', quote=True)}"
      data-catalog-fit-label="{escape(fit_label, quote=True)}"
      data-catalog-fit-badge="{escape(fit_badge_label, quote=True)}"
      data-catalog-reference="{escape(reference_label or 'Sin referencia', quote=True)}"
      data-catalog-price="{price_value}" data-catalog-fit-score="{fit_score}"
      data-catalog-index="{indice}" data-catalog-type="{escape(product.tipo_prenda, quote=True)}"
      data-catalog-try-on-category="{_virtual_try_on_category(product)}"
      data-catalog-searchable="{escape((store + ' ' + product.titulo + ' ' + product.marca + ' ' + product.categorias_catalogo).casefold(), quote=True)}">
      <div class="catalog-product-media">
        <a class="catalog-product-link" href="{escape(product.url, quote=True)}"
          target="_blank" rel="noopener noreferrer">{image}</a>
        <button class="catalog-favorite-toggle" type="button"
          data-favorite-toggle data-product-title="{escape(product.titulo, quote=True)}"
          aria-label="Agregar {escape(product.titulo, quote=True)} a Favoritos"
          aria-pressed="false" title="Agregar a Favoritos">
          <svg aria-hidden="true" viewBox="0 0 24 24" focusable="false">
            <path d="M20.8 4.6a5.6 5.6 0 0 0-7.9 0L12 5.5l-.9-.9a5.6 5.6 0 0 0-7.9 7.9L12 21l8.8-8.5a5.6 5.6 0 0 0 0-7.9z"/>
          </svg>
          <span class="visually-hidden">Agregar a Favoritos</span>
        </button>
      </div>
      <div class="catalog-card-selection-row">
        <label class="catalog-select">
          <input type="checkbox" data-catalog-select
            aria-label="Seleccionar {escape(product.titulo, quote=True)} para el Probador">
          <span>Seleccionar</span>
        </label>
        {fit_badge_markup}
      </div>
      <div class="catalog-item-info">
        <span class="catalog-brand">{escape(store)} · {escape(product.marca)} · {escape(product.tipo_prenda)}</span>
        <h3>{escape(product.titulo)}</h3>
        {fit_summary}
        {published_size_markup}
        <strong class="catalog-price">{_format_price(product.precio_clp)}</strong>
        {purchase_controls}
        <button class="catalog-cart-add" type="button" data-cart-add
          aria-label="Añadir {escape(product.titulo, quote=True)} al carrito"
          title="Añadir al carrito">
          <span class="catalog-cart-add-label">Añadir al carrito</span>
          <svg aria-hidden="true" viewBox="0 0 24 24" focusable="false">
            <path d="M3 4h2l2.2 11.1a2 2 0 0 0 2 1.6h8.6a2 2 0 0 0 1.9-1.4L22 9H7"/>
            <circle cx="10" cy="20" r="1.25"/>
            <circle cx="18" cy="20" r="1.25"/>
          </svg>
        </button>
        <a class="catalog-buy-link" href="{escape(product.url, quote=True)}"
          target="_blank" rel="noopener noreferrer">Ver ficha en {escape(store)}</a>
      </div>
    </article>"""


def _catalog_measurement_prompt(
    perfil: PerfilMedidas,
    preferencia: str,
    query: Dict[str, str],
) -> str:
    missing = [
        label
        for value, label in (
            (perfil.busto, "pecho/busto"),
            (perfil.cintura, "cintura"),
            (perfil.cadera, "cadera"),
        )
        if value is None
    ]
    if not missing:
        message = (
            "Ajusta tus medidas para actualizar la estimación de calce."
        )
    elif len(missing) == 1:
        message = (
            "Para estimar cómo te queda cada prenda, completa también la "
            f"medida de {missing[0]}."
        )
    elif len(missing) == 2:
        missing_labels = f"{missing[0]} y {missing[1]}"
        message = (
            "Para estimar cómo te quedan las prendas, necesitamos tus medidas "
            f"de {missing_labels}."
        )
    else:
        message = (
            "Para estimar cómo te quedan las prendas, necesitamos tus medidas "
            "de pecho/busto, cintura y cadera."
        )

    field_config = {
        key: (label, minimum, maximum, step, placeholder)
        for key, label, minimum, maximum, step, placeholder in MEASUREMENT_FIELDS
    }
    measurement_inputs = []
    for measure in ("bust", "waist", "hip"):
        label, minimum, maximum, step, placeholder = field_config[measure]
        measurement_inputs.append(
            '<label class="catalog-measurement-field" '
            f'for="catalog-measurement-{measure}">'
            f'<span>{escape(label)} (cm)</span>'
            f'<input id="catalog-measurement-{measure}" name="{measure}" '
            f'type="number" min="{minimum}" max="{maximum}" step="{step}" '
            f'placeholder="{escape(placeholder, quote=True)}" '
            f'value="{escape(query.get(measure, ""), quote=True)}" required>'
            '</label>'
        )
    preserved_filters = "".join(
        f'<input type="hidden" name="{name}" '
        f'value="{escape(query[name], quote=True)}">'
        for name in (
            "search", "sort", "type", "size", "store", "brand", "min_price",
            "max_price", "budget", "budget_format",
        )
        if query.get(name)
    )
    return (
        '<details class="catalog-filter-section catalog-measurement-section">'
        '<summary>Medidas corporales</summary>'
        '<aside class="catalog-measurement-prompt" '
        'aria-label="Datos para estimar el calce">'
        f"<p>{message}</p>"
        '<form class="catalog-measurement-form" action="/" method="get" '
        'data-catalog-measurement-form aria-label="Ingresa pecho/busto, cintura y cadera">'
        '<input type="hidden" name="view" value="catalog">'
        f'<input type="hidden" name="preference" '
        f'value="{escape(preferencia, quote=True)}">'
        f'{preserved_filters}'
        '<div class="catalog-measurement-fields">'
        f'{"".join(measurement_inputs)}</div>'
        '<button type="submit">Ver cómo quedan</button>'
        '</form>'
        "</aside>"
        "</details>"
    )


def _garment_catalog(
    perfil: PerfilMedidas,
    preferencia: str,
    visible: bool = False,
    query: Optional[Dict[str, str]] = None,
) -> str:
    query = query or {}
    catalog_data = _catalog_page_data(query, perfil, preferencia)
    type_options = _option("", "Todos los tipos", query.get("type", "")) + "".join(
        f'<optgroup label="{escape(group_label, quote=True)}">'
        + "".join(
            _option(product_type, product_type, query.get("type", ""))
            for product_type in grouped_types
        )
        + "</optgroup>"
        for group_label, grouped_types in _catalog_type_filter_groups(
            catalog_data["types"]
        )
        if grouped_types
    )
    size_options = _option("", "Todas las tallas", query.get("size", "")) + "".join(
        _option(size, size, query.get("size", ""))
        for size in catalog_data["sizes"]
    )
    store_options = _option(
        "", "Todas las tiendas", query.get("store", "")
    ) + "".join(
        _option(store, store, query.get("store", ""))
        for store in catalog_data["stores"]
    )
    brand_options = _option("", "Todas las marcas", query.get("brand", "")) + "".join(
        _option(brand, brand, query.get("brand", ""))
        for brand in catalog_data["brands"]
    )
    sort_options = "".join(
        _option(value, label, query.get("sort", "fit-asc"))
        for value, label in CATALOG_SORT_OPTIONS
    )
    page_number = catalog_data["page"] + 1
    page_count = catalog_data["pages"]
    visibility = "" if visible else " hidden"
    budget_outfits = catalog_data["item_unit"] == "sets"
    budget_outfit_class = " showing-budget-outfits" if budget_outfits else ""
    item_count_label = "conjuntos" if budget_outfits else "prendas"
    apply_count_label = "conjuntos" if budget_outfits else "productos"
    search_term = query.get("search", "").strip()
    heading_class = "page-title catalog-heading-title"
    if search_term:
        heading_class += " catalog-heading-title--search"
    heading = (
        f'Tus resultados de búsqueda para <strong>{escape(search_term)}</strong>'
        if search_term
        else "Catálogo"
    )
    measurement_prompt = _catalog_measurement_prompt(perfil, preferencia, query)
    return (
        f'<section class="garment-catalog{budget_outfit_class}" '
        'id="garment-catalog" data-garment-catalog '
        f'data-catalog-page-index="{catalog_data["page"]}" '
        f'aria-labelledby="garment-catalog-title"{visibility}>'
        '<div class="catalog-shell">'
        '<div class="catalog-main">'
        '<div class="catalog-heading"><div>'
        f'<h2 class="{heading_class}" id="garment-catalog-title" '
        f'data-catalog-heading>{heading}</h2>'
        '<p class="catalog-result-count" data-catalog-result-count '
        f'aria-live="polite">{escape(catalog_data["result_text"])}</p>'
        '<p class="catalog-favorite-status" data-catalog-favorite-status '
        'role="status" aria-live="polite"></p></div></div>'
        '<div class="catalog-sticky-header" data-catalog-sticky-header>'
        '<div class="catalog-toolbar-actions">'
        '<button class="catalog-filter-trigger" type="button" '
        'data-catalog-open-filters aria-haspopup="dialog" '
        'aria-controls="catalog-filter-dialog" aria-expanded="false">'
        '<svg aria-hidden="true" viewBox="0 0 20 20"><path d="M3 5h14M5.5 10h9M8 15h4"/></svg>'
        '<span>Filtros</span><span class="catalog-filter-count" '
        'data-catalog-filter-count>0</span></button>'
        '<label class="catalog-sort-label" for="catalog-sort"><span>Ordenar por</span>'
        '<select id="catalog-sort" data-catalog-sort>'
        f'{sort_options}</select></label></div>'
        '</div>'
        '<div class="catalog-view-bar"><span class="catalog-view-count">'
        f'{catalog_data["total"]} {item_count_label}</span>'
        '<div class="catalog-view-controls" role="group" aria-label="Vista de productos">'
        '<span>Vista</span>'
        '<button type="button" data-catalog-view="5" aria-label="Vista de cinco columnas" '
        'aria-pressed="true"><svg aria-hidden="true" viewBox="0 0 20 20">'
        '<path d="M2 3h4v14H2zM8 3h4v14H8zM14 3h4v14h-4z"/></svg></button>'
        '<button type="button" data-catalog-view="3" aria-label="Vista de tres columnas" '
        'aria-pressed="false"><svg aria-hidden="true" viewBox="0 0 20 20">'
        '<path d="M2 3h7v14H2zM11 3h7v14h-7z"/></svg></button>'
        '<button type="button" data-catalog-view="2" aria-label="Vista de dos columnas" '
        'aria-pressed="false"><svg aria-hidden="true" viewBox="0 0 20 20">'
        '<path d="M2 2h7v7H2zM11 2h7v7h-7zM2 11h7v7H2zM11 11h7v7h-7z"/></svg></button>'
        '</div></div>'
        '<form class="catalog-search-form" data-catalog-search-form action="/" method="get">'
        '<input type="hidden" name="view" value="catalog">'
        '<label class="visually-hidden" for="catalog-search">Buscar prendas</label>'
        '<input id="catalog-search" type="search" name="search" data-catalog-search '
        f'value="{escape(query.get("search", ""), quote=True)}" '
        'placeholder="Buscar prendas" autocomplete="off">'
        '<button type="submit">Buscar</button></form>'
        '<dialog class="catalog-filter-dialog" id="catalog-filter-dialog" '
        'data-catalog-filters-dialog aria-labelledby="catalog-filter-title">'
        '<div class="catalog-filter-dialog-content">'
        '<header class="catalog-filter-dialog-header"><h2 id="catalog-filter-title">Filtros</h2>'
        '<button type="button" data-catalog-clear-filters>Limpiar filtros</button>'
        '<button class="catalog-filter-close" type="button" '
        'data-catalog-close-filters aria-label="Cerrar filtros">×</button></header>'
        '<div class="catalog-filter-display-options" '
        'data-catalog-display-options hidden></div>'
        '<aside class="catalog-sidebar"><div class="catalog-filter-card"><div class="catalog-filters">'
        f'{measurement_prompt}'
        '<details class="catalog-filter-section"><summary>Tienda</summary>'
        '<label class="catalog-filter-field"><span>Tienda</span><select data-catalog-store-filter>'
        f'{store_options}</select></label></details>'
        '<details class="catalog-filter-section" data-catalog-type-filter-section>'
        '<summary>Tipo de prenda</summary>'
        '<label class="catalog-filter-field"><span>Tipo</span><select data-catalog-type-filter>'
        f'{type_options}</select></label></details>'
        '<details class="catalog-filter-section"><summary>Talla</summary>'
        '<label class="catalog-filter-field"><span>Talla</span><select data-catalog-size-filter>'
        f'{size_options}</select></label></details>'
        '<details class="catalog-filter-section"><summary>Marca</summary>'
        '<label class="catalog-filter-field"><span>Marca</span><select data-catalog-brand-filter>'
        f'{brand_options}</select></label></details>'
        '<details class="catalog-filter-section"><summary>Precio</summary>'
        '<fieldset class="catalog-price-range"><legend>Rango en CLP</legend>'
        '<label>Desde<input type="number" min="0" step="1" '
        f'data-catalog-min-price value="{escape(query.get("min_price", ""), quote=True)}"></label>'
        '<label>Hasta<input type="number" min="0" step="1" '
        f'data-catalog-max-price value="{escape(query.get("max_price", ""), quote=True)}"></label>'
        '</fieldset></details>'
        '<details class="catalog-filter-section"><summary>Presupuesto</summary>'
        '<div class="catalog-budget-fields">'
        '<label class="catalog-filter-field"><span>Presupuesto total (CLP)</span>'
        '<input type="number" min="0" max="1000000000" step="1" '
        'inputmode="numeric" placeholder="Ej.: 50000" data-catalog-budget '
        f'value="{escape(query.get("budget", ""), quote=True)}"></label>'
        '<label class="catalog-filter-field"><span>Mostrar como</span>'
        '<select data-catalog-budget-format>'
        f'{_option("individual", "Prendas individuales", query.get("budget_format", "individual"))}'
        f'{_option("outfits", "Conjuntos (superior + inferior)", query.get("budget_format", "individual"))}'
        '</select></label>'
        '<p class="catalog-budget-note">Los conjuntos combinan una prenda superior '
        'y una inferior, y se ordenan por precio total. El despacho no está incluido.</p>'
        '</div></details></div></div></aside>'
        '<footer class="catalog-filter-dialog-footer"><button type="button" '
        'data-catalog-apply-filters '
        f'data-catalog-total="{catalog_data["total"]}" '
        f'data-catalog-item-unit="{catalog_data["item_unit"]}">'
        f'Mostrar {catalog_data["total"]} {apply_count_label}</button></footer>'
        '</div></dialog>'
        f'<div class="catalog-grid" data-catalog-items '
        f'data-catalog-page-size="{CATALOG_PAGE_SIZE}" data-view="5">'
        f'{catalog_data["cards"]}</div>'
        '<nav class="catalog-pagination" data-catalog-pagination '
        'aria-label="Paginación del catálogo">'
        f'<button type="button" data-catalog-previous'
        f'{" disabled" if page_number <= 1 else ""}>← Anterior</button>'
        f'<span data-catalog-page aria-live="polite">'
        f'{escape(catalog_data["page_text"])}</span>'
        '<button type="button" data-catalog-next'
        f'{" disabled" if page_number >= page_count else ""}>Siguiente →</button>'
        '</nav>'
        '<div class="catalog-selection-bar" data-catalog-selection-bar hidden>'
        '<span data-catalog-selection-status aria-live="polite">Ninguna prenda seleccionada</span>'
        '<button class="catalog-try-on-button" type="button" data-catalog-try-on '
        'disabled>Selecciona prendas para probarte</button></div>'
        '<dialog class="catalog-paris-size-dialog" data-catalog-paris-size-dialog '
        'aria-labelledby="catalog-paris-size-title">'
        '<div class="catalog-paris-size-content">'
        '<header class="catalog-paris-size-header"><div>'
        '<h2 id="catalog-paris-size-title">¿Qué talla desea llevarse?</h2>'
        '</div>'
        '<button class="catalog-paris-size-close" type="button" '
        'data-catalog-paris-size-close aria-label="Cerrar">×</button></header>'
        '<label class="catalog-paris-size-field" '
        'data-catalog-paris-size-select-field hidden>'
        '<span>Talla para probarte</span>'
        '<select data-catalog-paris-size-select required>'
        '<option value="" selected disabled>Selecciona una talla</option>'
        '</select></label>'
        '<label class="catalog-paris-size-field" '
        'data-catalog-paris-size-text-field hidden>'
        '<span>Talla para probarte</span>'
        '<input type="text" maxlength="32" autocomplete="off" '
        'placeholder="Ej.: M" data-catalog-paris-size-text required>'
        '</label>'
        '<p class="catalog-paris-size-status" data-catalog-paris-size-status '
        'role="status" aria-live="polite"></p>'
        '<footer class="catalog-paris-size-actions">'
        '<button class="catalog-paris-size-cancel" type="button" '
        'data-catalog-paris-size-cancel>Cancelar</button>'
        '<button class="catalog-paris-size-confirm" type="button" '
        'data-catalog-paris-size-confirm disabled>Confirmar talla</button>'
        '</footer>'
        '</div></dialog>'
        '</div></div></section>'
    )


def _virtual_try_on_panel() -> str:
    saved_outfit_dialogs = (
        '<dialog class="try-on-cart-choice-dialog saved-outfit-name-dialog" '
        'data-vton-create-folder-dialog aria-labelledby="vton-create-folder-title">'
        '<form class="saved-outfit-name-form" data-vton-create-folder-form>'
        '<header class="try-on-cart-choice-header">'
        '<div><span class="eyebrow">Mis conjuntos</span>'
        '<h2 id="vton-create-folder-title">Crear carpeta</h2>'
        '<p>Organiza tus conjuntos guardados con un nombre fácil de reconocer.</p>'
        '</div><button class="try-on-cart-choice-close" type="button" '
        'data-vton-create-folder-close aria-label="Cerrar">×</button>'
        '</header>'
        '<label class="saved-outfit-name-field" for="vton-create-folder-name">'
        'Nombre de la carpeta'
        '<input id="vton-create-folder-name" name="folder" type="text" '
        'maxlength="40" autocomplete="off" required '
        'placeholder="Ej.: Oficina"></label>'
        '<p class="try-on-cart-choice-status" data-vton-create-folder-status '
        'role="status" aria-live="polite"></p>'
        '<footer class="try-on-cart-choice-footer saved-outfit-form-actions">'
        '<button class="matices-button" type="button" '
        'data-vton-create-folder-cancel>Cancelar</button>'
        '<button class="matices-button matices-button-primary" type="submit">'
        'Crear carpeta</button>'
        '</footer></form></dialog>'
        '<dialog class="try-on-cart-choice-dialog saved-outfits-dialog" '
        'data-vton-saved-outfits-dialog aria-labelledby="vton-saved-outfits-title">'
        '<div class="saved-outfits-dialog-content">'
        '<header class="try-on-cart-choice-header">'
        '<div><span class="eyebrow">Tu selección</span>'
        '<h2 id="vton-saved-outfits-title">Mis conjuntos</h2>'
        '<p>Se guardan en este navegador.</p></div>'
        '<button class="try-on-cart-choice-close" type="button" '
        'data-vton-saved-outfits-close aria-label="Cerrar">×</button>'
        '</header>'
        '<div class="saved-outfit-filters" aria-label="Filtrar conjuntos">'
        '<label for="vton-saved-outfit-filter-folder">Carpeta'
        '<select id="vton-saved-outfit-filter-folder" '
        'data-vton-saved-outfit-filter-folder>'
        '<option value="todos">Todas las carpetas</option>'
        '</select></label>'
        '<button class="matices-button" type="button" '
        'data-vton-create-folder-open>Crear carpeta</button>'
        '</div>'
        '<div class="saved-outfit-list" data-vton-saved-outfits-list></div>'
        '<p class="try-on-cart-choice-empty saved-outfit-empty" '
        'data-vton-saved-outfits-empty hidden>'
        'Aún no has guardado conjuntos. Selecciona prendas y guárdalas desde el Probador.'
        '</p>'
        '<p class="try-on-cart-choice-status" data-vton-saved-outfits-status '
        'role="status" aria-live="polite"></p>'
        '</div></dialog>'
    )
    return (
        '<section class="try-on-panel" data-virtual-try-on '
        'aria-labelledby="virtual-try-on-title">'
        '<header class="try-on-heading">'
        '<div><span class="eyebrow">Prueba con tu foto</span>'
        '<h1 class="page-title" id="virtual-try-on-title">Probador</h1></div>'
        '</header>'
        '<section class="calce-saved-photos try-on-saved-calce-photos" '
        'aria-labelledby="try-on-saved-calce-photos-title">'
        '<div class="calce-saved-photos-heading">'
        '<h2 id="try-on-saved-calce-photos-title">Datos Guardados</h2>'
        '<p data-vton-saved-calce-description>'
        'Selecciona un perfil para usar su foto, medidas y paleta en el Probador.'
        '</p>'
        '</div>'
        '<p class="calce-saved-photos-status" data-vton-saved-calce-photos-status '
        'role="status" aria-live="polite">Inicia sesión para ver tus datos guardados.</p>'
        '<div class="calce-saved-photos-selector" '
        'data-vton-saved-calce-photos-selector>'
        '<label for="vton-saved-calce-photos-select">Datos disponibles</label>'
        '<select id="vton-saved-calce-photos-select" '
        'data-vton-saved-calce-photos-select '
        'aria-label="Datos guardados de Tu Calce en el Probador" '
        'aria-describedby="vton-saved-calce-photo-tooltip" disabled>'
        '<option value="">Cargando tus datos guardados…</option></select>'
        '<div class="calce-saved-photo-tooltip" '
        'data-vton-saved-calce-photo-tooltip '
        'id="vton-saved-calce-photo-tooltip" role="tooltip" hidden></div>'
        '</div></section>'
        '<div class="profile-tabs try-on-tabs" role="tablist" '
        'aria-label="Secciones del Probador">'
        '<button id="try-on-tab-store" class="profile-tab" type="button" '
        'role="tab" aria-controls="try-on-store-panel" aria-selected="true" '
        'tabindex="0" data-try-on-tab="store">Tienda</button>'
        '<button id="try-on-tab-closet" class="profile-tab" type="button" '
        'role="tab" aria-controls="try-on-closet-panel" aria-selected="false" '
        'tabindex="-1" data-try-on-tab="closet">Mis Prendas</button>'
        '</div>'
        '<section id="try-on-store-panel" role="tabpanel" '
        'aria-labelledby="try-on-tab-store" data-try-on-tab-panel="store">'
        '<div class="try-on-layout">'
        '<div class="try-on-person" data-vton-person-panel>'
        '<h2>Tu Foto</h2>'
        '<button class="matices-preview-remove try-on-photo-remove" type="button" '
        'data-vton-photo-remove aria-label="Eliminar foto de Tu Foto" '
        'title="Eliminar foto" hidden>−</button>'
        '<img data-vton-person-preview alt="Tu foto seleccionada para el Probador" hidden>'
        '<p data-vton-person-empty>No hay una foto seleccionada. '
        'Toma una foto con la cámara o elígela de tu galería.</p>'
        '<div class="try-on-photo-actions" data-vton-photo-actions>'
        '<button class="matices-button matices-button-primary" type="button" '
        'data-vton-camera-open>Tomar foto</button>'
        '<label class="matices-upload-box try-on-photo-picker" '
        'for="vton-gallery-photo-input">'
        '<input id="vton-gallery-photo-input" type="file" accept="image/*" '
        'data-vton-gallery-photo>'
        '<span>Elegir foto</span></label></div>'
        '<div class="matices-camera" data-vton-camera-panel hidden>'
        '<video class="matices-camera-preview" data-vton-camera-video '
        'autoplay playsinline muted aria-label="Vista en vivo de la cámara">'
        '</video>'
        '<div class="matices-camera-actions">'
        '<button class="matices-button matices-button-primary" type="button" '
        'data-vton-camera-capture>Capturar foto</button>'
        '<button class="matices-button" type="button" '
        'data-vton-camera-cancel>Cancelar</button>'
        '</div></div>'
        '</div>'
        '<section class="try-on-output" data-vton-output '
        'aria-labelledby="try-on-result-title" aria-live="polite">'
        '<h2 class="try-on-output-title" id="try-on-result-title">'
        'Resultado Probador</h2>'
        '<div class="try-on-output-frame" data-vton-result-frame '
        'aria-label="Resultado Probador">'
        '<div class="try-on-result-placeholder" aria-hidden="true"></div>'
        '<figure class="try-on-result" data-vton-result hidden>'
        '<figcaption data-vton-result-status></figcaption>'
        '<img data-vton-result-image alt="Resultado de la prueba virtual">'
        '</figure>'
        '</div>'
        '</section></div>'
        '<div class="try-on-controls">'
        '<button class="matices-button" type="button" '
        'data-vton-store-products-open aria-haspopup="dialog" '
        'aria-controls="vton-store-products-dialog">'
        'Seleccionar prendas (<span data-vton-store-products-count>0</span>)'
        '</button>'
        '<dialog class="try-on-cart-choice-dialog try-on-product-picker-dialog" '
        'id="vton-store-products-dialog" data-vton-store-products-dialog '
        'aria-labelledby="vton-product-picker-title">'
        '<div class="try-on-product-picker-content">'
        '<header class="try-on-cart-choice-header">'
        '<div><span class="eyebrow">Tienda</span>'
        '<h2 id="vton-product-picker-title">Seleccionar prendas</h2>'
        '<p>Elige las prendas del catálogo que quieres probar.</p></div>'
        '<button class="try-on-cart-choice-close" type="button" '
        'data-vton-store-products-close aria-label="Cerrar">×</button>'
        '</header>'
        '<div class="try-on-product-picker-list">'
        '<span class="try-on-product-label" id="vton-product-list-label">'
        'Prendas disponibles</span>'
        '<div class="try-on-product-list" data-vton-product-list '
        'aria-labelledby="vton-product-list-label">'
        '<section class="try-on-product-group" '
        'data-vton-product-group="upper_body" '
        'aria-labelledby="vton-upper-products-label">'
        '<h3 id="vton-upper-products-label">Prendas superiores</h3>'
        '<div class="try-on-product-options" '
        'data-vton-product-options="upper_body"></div>'
        '</section>'
        '<section class="try-on-product-group" '
        'data-vton-product-group="lower_body" '
        'aria-labelledby="vton-lower-products-label">'
        '<h3 id="vton-lower-products-label">Prendas inferiores</h3>'
        '<div class="try-on-product-options" '
        'data-vton-product-options="lower_body"></div>'
        '</section>'
        '<section class="try-on-product-group" '
        'data-vton-product-group="unsupported" hidden '
        'aria-labelledby="vton-unsupported-products-label">'
        '<h3 id="vton-unsupported-products-label">'
        'No disponibles para prueba virtual</h3>'
        '<div class="try-on-product-options" '
        'data-vton-product-options="unsupported"></div>'
        '</section>'
        '</div>'
        '<p class="try-on-selection-hint">Puedes combinar una prenda '
        'superior y una inferior.</p>'
        '</div>'
        '<footer class="try-on-cart-choice-footer">'
        '<button class="matices-button matices-button-primary" type="button" '
        'data-vton-store-products-close>Listo</button>'
        '</footer></div></dialog>'
        '<label class="try-on-provider-label" for="vton-provider">'
        'Proveedor de prueba'
        '<select id="vton-provider" data-vton-provider>'
        '<option value="automatic">Automático</option>'
        '<option value="rapidapi">Try on Clothes Pro</option>'
        '<option value="datatobiz">DataToBiz</option>'
        '<option value="diffusion">Try-On Diffusion</option>'
        '<option value="refiner">Try on Clothes Refiner</option>'
        '<option value="vton4">Virtual Try On 4</option>'
        '<option value="clothing_tryon">Clothing Try-On API</option>'
        '</select>'
        '</label>'
        '<p class="try-on-provider-hint" id="vton-provider-help">'
        'DataToBiz admite una sola prenda superior.</p>'
        '<label class="try-on-provider-label" data-vton-gender-field hidden>'
        'Género para Clothes Refiner'
        '<select data-vton-gender>'
        '<option value="woman" selected>Mujer</option>'
        '<option value="man">Hombre</option>'
        '</select>'
        '</label>'
        '<select id="vton-product-select" data-vton-product-select multiple '
        'hidden aria-hidden="true" tabindex="-1">'
        '<option value="">Selecciona una prenda desde Catálogo</option>'
        '</select>'
        '<div class="try-on-hover-tooltip" data-vton-garment-tooltip '
        'role="tooltip" hidden>'
        '<img data-vton-tooltip-image alt="">'
        '<span data-vton-tooltip-title></span>'
        '</div>'
        '<div class="try-on-actions">'
        '<button class="matices-button matices-button-primary" type="button" '
        'data-vton-generate disabled>Probar</button>'
        '<button class="matices-button" type="button" '
        'data-vton-change-photo hidden>Cambiar foto</button>'
        '<button class="matices-button" type="button" '
        'data-vton-save-outfit disabled>Guardar conjunto</button>'
        '<button class="matices-button" type="button" '
        'data-vton-open-saved-outfits="store">Mis conjuntos '
        '(<span data-vton-saved-outfit-count="store">0</span>)</button>'
        '</div>'
        '<a class="matices-button matices-button-primary try-on-go-cart" '
        'href="/?view=cart" data-vton-open-cart-choice aria-haspopup="dialog" '
        'aria-disabled="true" tabindex="-1">'
        'Ir a Carrito</a>'
        '<dialog class="try-on-cart-choice-dialog saved-outfit-name-dialog" '
        'data-vton-save-outfit-dialog aria-labelledby="vton-save-outfit-title" '
        'aria-describedby="vton-save-outfit-help">'
        '<form class="saved-outfit-name-form" data-vton-save-outfit-form>'
        '<header class="try-on-cart-choice-header">'
        '<div><span class="eyebrow">Tu selección</span>'
        '<h2 id="vton-save-outfit-title">Guardar conjunto</h2>'
        '<p id="vton-save-outfit-help">Ponle un nombre para encontrarlo '
        'fácilmente después.</p></div>'
        '<button class="try-on-cart-choice-close" type="button" '
        'data-vton-save-outfit-close aria-label="Cerrar">×</button>'
        '</header>'
        '<label class="saved-outfit-name-field" for="vton-saved-outfit-name">'
        'Nombre del conjunto'
        '<input id="vton-saved-outfit-name" name="name" type="text" '
        'maxlength="60" autocomplete="off" required '
        'placeholder="Ej.: Look para la oficina"></label>'
        '<div class="saved-outfit-fields">'
        '<label class="saved-outfit-name-field" for="vton-saved-outfit-occasion">'
        'Ocasión'
        '<select id="vton-saved-outfit-occasion" name="occasion">'
        '<option value="general" selected>Uso general</option>'
        '<option value="trabajo">Trabajo</option>'
        '<option value="evento">Eventos</option>'
        '<option value="casual">Salida casual</option>'
        '</select></label>'
        '<label class="saved-outfit-name-field" for="vton-saved-outfit-weather">'
        'Clima'
        '<select id="vton-saved-outfit-weather" name="weather">'
        '<option value="general" selected>Todos los climas</option>'
        '<option value="frio">Días fríos</option>'
        '<option value="templado">Clima templado</option>'
        '<option value="calido">Clima cálido</option>'
        '</select></label>'
        '<label class="saved-outfit-name-field" for="vton-saved-outfit-folder">'
        'Carpeta'
        '<select id="vton-saved-outfit-folder" name="folder" '
        'data-vton-save-outfit-folder>'
        '<option value="">Sin carpeta</option>'
        '</select></label>'
        '</div>'
        '<p class="try-on-cart-choice-status" data-vton-save-outfit-status '
        'role="status" aria-live="polite"></p>'
        '<footer class="try-on-cart-choice-footer saved-outfit-form-actions">'
        '<button class="matices-button" type="button" '
        'data-vton-save-outfit-cancel>Cancelar</button>'
        '<button class="matices-button matices-button-primary" type="submit">'
        'Guardar conjunto</button>'
        '</footer></form></dialog>'
        '<dialog class="try-on-cart-choice-dialog" data-vton-cart-choice-dialog '
        'aria-labelledby="vton-cart-choice-title" '
        'aria-describedby="vton-cart-choice-help">'
        '<div class="try-on-cart-choice-content">'
        '<header class="try-on-cart-choice-header">'
        '<div><span class="eyebrow">Tu selección</span>'
        '<h2 id="vton-cart-choice-title">¿Qué desea llevar?</h2>'
        '<p id="vton-cart-choice-help">Selecciona las prendas que quieres '
        'agregar al carrito. Puedes desmarcar las que prefieres dejar fuera.</p>'
        '</div>'
        '<button class="try-on-cart-choice-close" type="button" '
        'data-vton-cart-choice-close aria-label="Cerrar">×</button>'
        '</header>'
        '<div class="try-on-cart-choice-list" data-vton-cart-choice-list '
        'aria-label="Prendas para agregar al carrito"></div>'
        '<p class="try-on-cart-choice-empty" data-vton-cart-choice-empty hidden>'
        'No hay prendas seleccionadas en Catálogo.</p>'
        '<p class="try-on-cart-choice-status" data-vton-cart-choice-status '
        'role="status" aria-live="polite"></p>'
        '<footer class="try-on-cart-choice-footer">'
        '<button class="matices-button matices-button-primary" type="button" '
        'data-vton-cart-choice-confirm disabled>Confirmar</button>'
        '</footer>'
        '</div></dialog>'
        '<dialog class="try-on-cart-choice-dialog try-on-payment-choice-dialog" '
        'data-vton-payment-choice-dialog aria-labelledby="vton-payment-choice-title">'
        '<div class="try-on-payment-choice-content">'
        '<h2 id="vton-payment-choice-title">¿Desea ir a pagar?</h2>'
        '<div class="try-on-payment-choice-actions">'
        '<button class="matices-button matices-button-primary" type="button" '
        'data-vton-payment-yes>Sí</button>'
        '<button class="matices-button" type="button" '
        'data-vton-payment-no>No</button>'
        '</div></div></dialog>'
        '<p class="try-on-cart-total" data-vton-cart-total aria-live="polite">'
        '<span>Total en Probador</span><strong>CLP 0</strong></p>'
        '</div>'
        '<p class="try-on-status" data-vton-status role="status" aria-live="polite"></p>'
        '</section>'
        '<section id="try-on-closet-panel" class="try-on-closet-panel" '
        'role="tabpanel" aria-labelledby="try-on-tab-closet" '
        'data-try-on-tab-panel="closet" hidden>'
        '<header class="try-on-closet-heading" data-vton-closet-heading>'
        '<span class="eyebrow">Tu guardarropa</span>'
        '<h2>Mis Prendas</h2>'
        '<p class="sub">Toma o elige una foto personal, arrástrala a Tu Foto '
        'o usa la que seleccionaste en Tu Calce.</p>'
        '</header>'
        '<div class="try-on-layout">'
        '<section class="try-on-person try-on-closet-person" '
        'aria-label="Tu foto personal y tu prenda">'
        '<div class="try-on-closet-images">'
        '<section class="try-on-closet-person-photo" '
        'data-vton-closet-person-drop-zone '
        'aria-labelledby="closet-person-title">'
        '<h2 id="closet-person-title">Tu Foto</h2>'
        '<button class="matices-preview-remove try-on-photo-remove" '
        'type="button" data-vton-closet-person-remove '
        'aria-label="Quitar foto de Mis Prendas" title="Quitar foto" '
        'hidden>−</button>'
        '<img data-vton-closet-person-preview '
        'alt="Foto personal seleccionada para Mis Prendas" hidden>'
        '<p data-vton-closet-person-empty>Toma una foto, elige una de tu galería '
        'o arrastra una foto aquí.</p>'
        '<div class="try-on-photo-actions" data-vton-closet-person-actions>'
        '<label class="matices-button matices-button-primary try-on-photo-picker" '
        'for="vton-closet-person-camera">'
        '<input id="vton-closet-person-camera" type="file" accept="image/*" '
        'capture="user" data-vton-closet-person-camera hidden>'
        '<span>Tomar foto</span></label>'
        '<label class="matices-upload-box try-on-photo-picker" '
        'for="vton-closet-person-gallery">'
        '<input id="vton-closet-person-gallery" type="file" accept="image/*" '
        'data-vton-closet-person-gallery>'
        '<span>Elegir foto</span></label>'
        '</div>'
        '</section>'
        '<button class="matices-button try-on-closet-person-change" '
        'type="button" data-vton-closet-person-change hidden>Cambiar foto</button>'
        '<section class="try-on-custom-garment-drop-zone" '
        'data-vton-custom-garment-drop-zone '
        'aria-labelledby="closet-garment-title">'
        '<h2 id="closet-garment-title">Tu Prenda</h2>'
        '<img data-vton-custom-garment-preview alt="Vista previa de tu prenda" hidden>'
        '<p data-vton-custom-garment-empty>Elige una prenda bien iluminada, '
        'extendida y visible completa, o arrastra una imagen aquí.</p>'
        '<label for="vton-custom-garment-name">Nombre de la prenda'
        '<input id="vton-custom-garment-name" type="text" maxlength="60" '
        'autocomplete="off" placeholder="Ej.: Polera azul" '
        'data-vton-custom-garment-name></label>'
        '<label>Tipo de prenda'
        '<select data-vton-custom-garment-category>'
        '<option value="upper_body">Superior (polera, blusa, chaqueta)</option>'
        '<option value="lower_body">Inferior (pantalón, falda, shorts)</option>'
        '<option value="dresses">Vestido / prenda completa</option>'
        '</select></label>'
        '<div class="try-on-photo-actions" data-vton-custom-garment-actions>'
        '<label class="matices-button matices-button-primary try-on-photo-picker" '
        'for="vton-custom-garment-camera">'
        '<input id="vton-custom-garment-camera" type="file" accept="image/*" '
        'capture="environment" data-vton-custom-garment-camera hidden>'
        '<span>Tomar foto</span></label>'
        '<label class="matices-upload-box try-on-photo-picker" '
        'for="vton-custom-garment-gallery">'
        '<input id="vton-custom-garment-gallery" type="file" accept="image/*" '
        'data-vton-custom-garment-gallery>'
        '<span>Elegir foto</span></label>'
        '</div>'
        '<button class="matices-button" type="button" '
        'data-vton-custom-garment-remove hidden>Quitar prenda</button>'
        '<button class="matices-upload-box try-on-photo-picker '
        'try-on-custom-garment-save" type="button" '
        'data-vton-custom-garment-save disabled>Guardar en Mis Prendas</button>'
        '</section>'
        '</div>'
        '</section>'
        '<section class="try-on-output" aria-labelledby="closet-result-title">'
        '<h2 class="try-on-output-title" id="closet-result-title">Resultado Probador</h2>'
        '<div class="try-on-output-frame">'
        '<div class="try-on-result-placeholder" aria-hidden="true"></div>'
        '<figure class="try-on-result" data-vton-custom-result hidden>'
        '<figcaption data-vton-custom-result-status></figcaption>'
        '<img data-vton-custom-result-image alt="Resultado de la prueba con tu prenda">'
        '</figure></div>'
        '</section></div>'
        '<div class="try-on-controls">'
        '<div class="try-on-actions">'
        '<button class="matices-button matices-button-primary" type="button" '
        'data-vton-custom-generate disabled>Probar mi prenda</button>'
        '<button class="matices-button" type="button" '
        'data-vton-closet-outfit-open aria-haspopup="dialog" '
        'aria-controls="vton-closet-outfit-dialog">Seleccionar prendas</button>'
        '<button class="matices-button" type="button" '
        'data-vton-open-saved-outfits="closet">Mis conjuntos '
        '(<span data-vton-saved-outfit-count="closet">0</span>)</button>'
        '</div>'
        '<label class="try-on-provider-label" for="vton-closet-provider">'
        'Proveedor de prueba'
        '<select id="vton-closet-provider" data-vton-closet-provider>'
        '<option value="automatic">Automático</option>'
        '<option value="rapidapi">Try on Clothes Pro</option>'
        '<option value="datatobiz">DataToBiz</option>'
        '<option value="diffusion">Try-On Diffusion</option>'
        '<option value="refiner">Try on Clothes Refiner</option>'
        '<option value="vton4">Virtual Try On 4</option>'
        '<option value="clothing_tryon">Clothing Try-On API</option>'
        '</select>'
        '</label>'
        '<p class="try-on-provider-hint" data-vton-closet-provider-help>'
        'Para probar dos prendas juntas, usa Automático, Try on Clothes Pro o '
        'Clothes Refiner.</p>'
        '<label class="try-on-provider-label" data-vton-closet-gender-field hidden>'
        'Género para Clothes Refiner'
        '<select data-vton-closet-gender>'
        '<option value="woman" selected>Mujer</option>'
        '<option value="man">Hombre</option>'
        '</select>'
        '</label>'
        '<p class="try-on-status" data-vton-custom-status role="status" '
        'aria-live="polite"></p>'
        '</div>'
        '<section class="try-on-closet-management" aria-label="Administrar prendas y conjuntos">'
        '<section class="try-on-closet-library" aria-labelledby="closet-library-title">'
        '<h2 id="closet-library-title">Mis prendas guardadas</h2>'
        '<ul class="closet-garment-legend" aria-label="Significado de los símbolos">'
        '<li><span class="closet-garment-legend-symbol" aria-hidden="true">↻</span>'
        '<span>Probar la prenda</span></li>'
        '<li><span class="closet-garment-legend-symbol" aria-hidden="true">+</span>'
        '<span>Seleccionar para un conjunto</span></li>'
        '<li><span class="closet-garment-legend-symbol" aria-hidden="true">✓</span>'
        '<span>Prenda seleccionada; tocar para quitarla</span></li>'
        '<li><span class="closet-garment-legend-symbol closet-garment-legend-remove" '
        'aria-hidden="true">-</span><span>Retirar de Mis Prendas</span></li>'
        '</ul>'
        '<div class="closet-garment-groups">'
        '<section class="closet-garment-group" aria-labelledby="closet-upper-title">'
        '<h3 id="closet-upper-title">Prenda Superior</h3>'
        '<div class="closet-garment-list" data-vton-saved-garments="upper_body">'
        '<p>Aún no has guardado prendas superiores.</p></div></section>'
        '<section class="closet-garment-group" aria-labelledby="closet-lower-title">'
        '<h3 id="closet-lower-title">Prenda Inferior</h3>'
        '<div class="closet-garment-list" data-vton-saved-garments="lower_body">'
        '<p>Aún no has guardado prendas inferiores.</p></div></section>'
        '<section class="closet-garment-group" aria-labelledby="closet-full-title">'
        '<h3 id="closet-full-title">Prenda Completa</h3>'
        '<div class="closet-garment-list" data-vton-saved-garments="dresses">'
        '<p>Aún no has guardado prendas completas.</p></div></section>'
        '</div></section></section>'
        '<dialog class="try-on-cart-choice-dialog closet-outfit-dialog" '
        'id="vton-closet-outfit-dialog" data-vton-closet-outfit-dialog '
        'aria-labelledby="closet-outfit-builder-title">'
        '<form class="closet-outfit-form" data-vton-closet-outfit-form>'
        '<header class="try-on-cart-choice-header">'
        '<div><span class="eyebrow">Mis Prendas</span>'
        '<h2 id="closet-outfit-builder-title">Seleccionar prendas</h2>'
        '<p>Elige prendas guardadas para probarlas. También puedes combinar '
        'una prenda superior y una inferior o guardarlas como conjunto.</p></div>'
        '<button class="try-on-cart-choice-close" type="button" '
        'data-vton-closet-outfit-close aria-label="Cerrar">×</button>'
        '</header>'
        '<label class="saved-outfit-name-field" for="vton-closet-outfit-name">'
        'Nombre del conjunto'
        '<input id="vton-closet-outfit-name" name="name" type="text" '
        'maxlength="60" autocomplete="off" required placeholder="Ej.: Oficina" '
        'data-vton-closet-outfit-name>'
        '</label>'
        '<fieldset class="closet-outfit-garment-picker" '
        'data-vton-closet-outfit-garments>'
        '<legend>Prendas</legend>'
        '<div class="closet-outfit-garment-groups">'
        '<section class="closet-outfit-category-card" '
        'aria-labelledby="closet-outfit-upper-title">'
        '<h3 id="closet-outfit-upper-title">Prendas superiores</h3>'
        '<div class="closet-outfit-garment-options" '
        'data-vton-closet-outfit-options="upper_body"></div></section>'
        '<section class="closet-outfit-category-card" '
        'aria-labelledby="closet-outfit-lower-title">'
        '<h3 id="closet-outfit-lower-title">Prendas inferiores</h3>'
        '<div class="closet-outfit-garment-options" '
        'data-vton-closet-outfit-options="lower_body"></div></section>'
        '<section class="closet-outfit-category-card" '
        'aria-labelledby="closet-outfit-full-title">'
        '<h3 id="closet-outfit-full-title">Prendas completas</h3>'
        '<div class="closet-outfit-garment-options" '
        'data-vton-closet-outfit-options="dresses"></div></section>'
        '</div>'
        '</fieldset>'
        '<p class="try-on-selection-hint">Para probar la selección, elige '
        'una prenda o combina exactamente una prenda superior y una inferior.</p>'
        '<div class="saved-outfit-fields">'
        '<label class="saved-outfit-name-field" for="vton-closet-outfit-occasion">'
        'Ocasión'
        '<select id="vton-closet-outfit-occasion" name="occasion" '
        'data-vton-closet-outfit-occasion>'
        '<option value="general">Uso general</option>'
        '<option value="trabajo">Trabajo</option>'
        '<option value="evento">Eventos</option>'
        '<option value="casual">Salida casual</option>'
        '</select></label>'
        '<label class="saved-outfit-name-field" for="vton-closet-outfit-weather">'
        'Clima'
        '<select id="vton-closet-outfit-weather" name="weather" '
        'data-vton-closet-outfit-weather>'
        '<option value="general">Todos los climas</option>'
        '<option value="frio">Días fríos</option>'
        '<option value="templado">Clima templado</option>'
        '<option value="calido">Clima cálido</option>'
        '</select></label>'
        '<label class="saved-outfit-name-field" for="vton-closet-outfit-folder">'
        'Carpeta'
        '<select id="vton-closet-outfit-folder" name="folder" '
        'data-vton-closet-outfit-folder><option value="">Sin carpeta</option>'
        '</select></label>'
        '</div>'
        '<p class="try-on-cart-choice-status" data-vton-closet-outfit-status '
        'role="status" aria-live="polite"></p>'
        '<footer class="try-on-cart-choice-footer saved-outfit-form-actions">'
        '<button class="matices-button" type="button" '
        'data-vton-closet-outfit-cancel>Cancelar</button>'
        '<button class="matices-button" type="button" '
        'data-vton-closet-outfit-try-on disabled>Probar selección</button>'
        '<button class="matices-button matices-button-primary" type="submit" '
        'data-vton-closet-outfit-save disabled>Guardar conjunto</button>'
        '</footer></form></dialog>'
        '</section>'
        + saved_outfit_dialogs
        + '</section>'
    )


def _catalog_budget_outfit_card(
    upper_product: ProductoVestua,
    lower_product: ProductoVestua,
    total_price: int,
    index: int,
) -> str:
    pieces = []
    for label, product in (
        ("Superior", upper_product),
        ("Inferior", lower_product),
    ):
        store = CATALOG_STORES_BY_URL.get(product.url, "Vestua")
        image_url = CATALOG_IMAGES_BY_URL.get(product.url, "")
        pieces.append(
            '<article class="catalog-budget-piece">'
            f'<a href="{escape(product.url, quote=True)}" target="_blank" '
            'rel="noopener noreferrer">'
            f'<img src="{escape(image_url, quote=True)}" '
            f'alt="Imagen de {escape(product.titulo, quote=True)}" loading="lazy" '
            'referrerpolicy="no-referrer"></a>'
            f'<span>{label} · {escape(store)} · {escape(product.marca)}</span>'
            f'<h4>{escape(product.titulo)}</h4>'
            f'<strong>{_format_price(product.precio_clp)}</strong>'
            f'<a class="catalog-budget-piece-link" '
            f'href="{escape(product.url, quote=True)}" target="_blank" '
            f'rel="noopener noreferrer">Ver en {escape(store)}</a>'
            '</article>'
        )
    return (
        f'<article class="catalog-budget-outfit" data-catalog-budget-outfit '
        f'data-catalog-budget-total="{total_price}">'
        f'<h3>Conjunto {index + 1}</h3>'
        f'<div class="catalog-budget-pieces">{"".join(pieces)}</div>'
        '<p class="catalog-budget-total"><span>Total de prendas</span>'
        f'<strong>{_format_price(total_price)}</strong></p>'
        '</article>'
    )


def _catalog_budget_outfit_page(
    upper_products: Tuple[ProductoVestua, ...],
    lower_products: Tuple[ProductoVestua, ...],
    budget: int,
    sort_option: str,
    requested_page: int,
) -> Tuple[int, int, int, Tuple[Tuple[ProductoVestua, ProductoVestua], ...]]:
    if not upper_products or not lower_products:
        return 0, 0, 0, ()

    upper_by_price = sorted(upper_products, key=lambda product: product.precio_clp)
    lower_by_price = sorted(lower_products, key=lambda product: product.precio_clp)
    lower_prices = [product.precio_clp for product in lower_by_price]
    total = sum(
        bisect_right(lower_prices, budget - product.precio_clp)
        for product in upper_by_price
    )
    if not total:
        return 0, 0, 0, ()
    page_count = (total + CATALOG_PAGE_SIZE - 1) // CATALOG_PAGE_SIZE
    page = min(requested_page, max(0, page_count - 1))
    offset = page * CATALOG_PAGE_SIZE
    page_end = offset + CATALOG_PAGE_SIZE

    heap = []
    descending = sort_option == "price-desc"
    if descending:
        for upper_index, upper_product in enumerate(upper_by_price):
            lower_index = bisect_right(
                lower_prices,
                budget - upper_product.precio_clp,
            ) - 1
            if lower_index >= 0:
                total_price = (
                    upper_product.precio_clp + lower_prices[lower_index]
                )
                heappush(heap, (-total_price, upper_index, lower_index))
    else:
        for upper_index, upper_product in enumerate(upper_by_price):
            total_price = upper_product.precio_clp + lower_prices[0]
            if total_price > budget:
                break
            heappush(heap, (total_price, upper_index, 0))

    pairs = []
    result_index = 0
    while heap and result_index < page_end:
        _, upper_index, lower_index = heappop(heap)
        if result_index >= offset:
            pairs.append((
                upper_by_price[upper_index],
                lower_by_price[lower_index],
            ))
        result_index += 1

        next_lower_index = lower_index - 1 if descending else lower_index + 1
        if 0 <= next_lower_index < len(lower_by_price):
            upper_product = upper_by_price[upper_index]
            next_total = (
                upper_product.precio_clp + lower_prices[next_lower_index]
            )
            if next_total <= budget:
                heappush(
                    heap,
                    (
                        -next_total if descending else next_total,
                        upper_index,
                        next_lower_index,
                    ),
                )
    return total, page, page_count, tuple(pairs)


def _catalog_page_data(
    query: Dict[str, str],
    perfil: Optional[PerfilMedidas] = None,
    preferencia: Optional[str] = None,
) -> Dict[str, object]:
    perfil = perfil or PerfilMedidas.desde_formulario(
        {
            "bust": query.get("bust"),
            "waist": query.get("waist"),
            "hip": query.get("hip"),
        }
    )
    preferencia = preferencia or query.get("preference", "regular")
    recommendations = _catalog_recommendations(perfil, preferencia)
    types = CATALOG_TYPES
    sizes = CATALOG_SIZES
    brands = CATALOG_BRANDS
    normalized_search = _normalize_search_text(query.get("search", ""))
    selected_type = query.get("type", "")
    if selected_type not in types:
        selected_type = ""
    selected_size = query.get("size", "")
    selected_store = query.get("store", "")
    if selected_store not in CATALOG_STORES:
        selected_store = ""
    selected_brand = query.get("brand", "")
    budget_format = query.get("budget_format", "individual")
    if budget_format not in {"individual", "outfits"}:
        budget_format = "individual"
    try:
        raw_budget = query.get("budget", "").strip()
        parsed_budget = int(raw_budget) if raw_budget else None
        budget = (
            parsed_budget
            if parsed_budget is not None and 0 <= parsed_budget <= 1_000_000_000
            else None
        )
    except ValueError:
        budget = None
    try:
        min_price = max(0, int(query["min_price"])) if query.get("min_price") else None
    except ValueError:
        min_price = None
    try:
        max_price = max(0, int(query["max_price"])) if query.get("max_price") else None
    except ValueError:
        max_price = None
    filtered = []
    for index, (product, reference, reference_label, result) in enumerate(
        recommendations
    ):
        searchable = CATALOG_SEARCH_TEXT_BY_URL[product.url]
        if selected_store and CATALOG_STORES_BY_URL.get(product.url, "Vestua") != selected_store:
            continue
        if selected_type and not _catalog_search_matches(
            searchable, _normalize_search_text(selected_type)
        ):
            continue
        if selected_size and selected_size != (product.talla or "No indicada"):
            continue
        if selected_brand and selected_brand != (product.marca or "No indicada"):
            continue
        if min_price is not None and (
            product.precio_clp is None or product.precio_clp < min_price
        ):
            continue
        if max_price is not None and (
            product.precio_clp is None or product.precio_clp > max_price
        ):
            continue
        if budget_format == "individual" and budget is not None and (
            product.precio_clp is None or product.precio_clp > budget
        ):
            continue
        if normalized_search and not _catalog_search_matches(
            searchable, normalized_search
        ):
            continue
        filtered.append((index, product, reference, reference_label, result))

    sort_option = query.get("sort", "fit-asc")
    if sort_option not in {value for value, _ in CATALOG_SORT_OPTIONS}:
        sort_option = "fit-asc"
    sort_by_price = sort_option.startswith("price")
    direction = -1 if sort_option.endswith("desc") else 1

    def sort_key(item):
        index, product, _, _, result = item
        value = (
            product.precio_clp
            if sort_by_price
            else result.puntuacion if result is not None else None
        )
        missing = value is None or (sort_by_price and value <= 0)
        return (
            missing,
            (value or 0) * direction,
            index,
        )

    if sort_option != "fit-asc":
        filtered.sort(key=sort_key)
    try:
        requested_page = max(0, int(query.get("page", "0")))
    except ValueError:
        requested_page = 0
    if budget_format == "outfits":
        if budget is None:
            total, page, page_count, pairs = 0, 0, 0, ()
            start = 0
            result_text = (
                "Ingresa un presupuesto para ver conjuntos de prendas "
                "superiores e inferiores."
            )
        else:
            filtered_products = tuple(item[1] for item in filtered)
            upper_products = tuple(
                product
                for product in filtered_products
                if _virtual_try_on_category(product) == "upper_body"
                and _normalize_search_text(product.tipo_prenda)
                not in BUDGET_OUTFIT_EXCLUDED_UPPER_TYPES
                and product.precio_clp is not None
            )
            lower_products = tuple(
                product
                for product in filtered_products
                if _virtual_try_on_category(product) == "lower_body"
                and product.precio_clp is not None
            )
            total, page, page_count, pairs = _catalog_budget_outfit_page(
                upper_products,
                lower_products,
                budget,
                sort_option,
                requested_page,
            )
            start = page * CATALOG_PAGE_SIZE
            cards = "".join(
                _catalog_budget_outfit_card(
                    upper_product,
                    lower_product,
                    upper_product.precio_clp + lower_product.precio_clp,
                    start + index,
                )
                for index, (upper_product, lower_product) in enumerate(pairs)
            )
            result_text = (
                f"Mostrando {start + 1}–"
                f"{min(start + CATALOG_PAGE_SIZE, total)} de {total} conjuntos "
                f"hasta {_format_price(budget)}"
                if total
                else (
                    "No se encontraron conjuntos de una prenda superior y "
                    "una inferior dentro de tu presupuesto y filtros."
                )
            )
        if budget is None:
            cards = ""
        item_unit = "sets"
    else:
        total = len(filtered)
        page_count = (total + CATALOG_PAGE_SIZE - 1) // CATALOG_PAGE_SIZE
        page = min(requested_page, max(0, page_count - 1))
        start = page * CATALOG_PAGE_SIZE
        visible = filtered[start : start + CATALOG_PAGE_SIZE]
        cards = "".join(
            _catalog_product_card(
                product,
                reference,
                result,
                reference_label,
                index,
                preferencia,
                perfil,
            )
            for index, product, reference, reference_label, result in visible
        )
        result_text = (
            f"Mostrando {start + 1}–{min(start + CATALOG_PAGE_SIZE, total)} de "
            f"{total} prendas"
            if total
            else f"No se encontraron prendas entre {len(CATALOG_PRODUCTS)} fichas"
        )
        item_unit = "products"
    return {
        "cards": cards,
        "types": types,
        "sizes": sizes,
        "stores": CATALOG_STORES,
        "brands": brands,
        "total": total,
        "item_unit": item_unit,
        "page": page,
        "pages": page_count,
        "result_text": result_text,
        "page_text": f"Página {page + 1} de {page_count}" if page_count else "Sin páginas",
    }


def _virtual_try_on_products(
    search: str,
    product_urls: Tuple[str, ...] = (),
) -> Dict[str, object]:
    normalized_search = _normalize_search_text(search.strip())
    requested_urls = set(product_urls)
    products = []
    for product in CATALOG_PRODUCTS:
        if requested_urls and product.url not in requested_urls:
            continue
        if (
            normalized_search
            and normalized_search not in CATALOG_SEARCH_TEXT_BY_URL[product.url]
        ):
            continue
        image_url = CATALOG_IMAGES_BY_URL.get(product.url, "")
        products.append(
            {
                "product_url": product.url,
                "title": product.titulo,
                "brand": product.marca,
                "store": CATALOG_STORES_BY_URL.get(product.url, "Vestua"),
                "size": product.talla or "No indicada",
                "image_url": image_url,
                "price_clp": product.precio_clp,
                "category": _virtual_try_on_category(product),
            }
        )
        if not requested_urls and len(products) == 24:
            break
    return {"products": products}


def _supabase_user_for_token(access_token: str) -> object:
    request = Request(
        f"{SUPABASE_URL}/auth/v1/user",
        headers={
            "apikey": SUPABASE_PUBLISHABLE_KEY,
            "Authorization": f"Bearer {access_token}",
        },
    )
    with urlopen(request) as response:
        return json.loads(response.read(65536).decode("utf-8"))


def _private_image_path_belongs_to_user(path: str, user_id: str) -> bool:
    parts = path.split("/")
    if len(parts) not in {2, 3} or parts[0] != user_id:
        return False
    if any(not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", part) for part in parts):
        return False
    if any(part in {".", ".."} for part in parts):
        return False
    if len(parts) == 2:
        return parts[1] in {"remembered-photo", "avatar"}
    return parts[1] in {"calce-photos", "saved-garments"}


def _canonicalize_private_image(image_bytes: bytes) -> bytes:
    try:
        import pillow_avif
    except ModuleNotFoundError as error:
        raise RuntimeError("Falta instalar pillow-avif-plugin.") from error

    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP", "GIF", "AVIF"}:
                raise ValueError("El archivo no tiene un formato de imagen permitido.")
            if source.width * source.height > MAX_PRIVATE_IMAGE_PIXELS:
                raise ValueError("La imagen supera el límite de resolución permitido.")
            source.verify()
        with Image.open(io.BytesIO(image_bytes)) as source:
            source.seek(0)
            image = ImageOps.exif_transpose(source)
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            else:
                image = image.convert("RGB")
            image.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            for quality in (85, 75, 65):
                output = io.BytesIO()
                image.save(output, format="JPEG", quality=quality, optimize=True)
                normalized = output.getvalue()
                if len(normalized) <= MAX_PRIVATE_IMAGE_BYTES:
                    return normalized
    except ValueError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
    ) as error:
        raise ValueError("El archivo no es una imagen compatible o está dañado.") from error
    raise ValueError("La imagen supera el límite de 10 MB después de procesarla.")


def _scan_private_image_with_clamav(image_bytes: bytes) -> None:
    if not CLAMAV_HOST:
        if CLAMAV_REQUIRED:
            raise RuntimeError("El análisis antivirus está requerido, pero no configurado.")
        return

    with socket.create_connection((CLAMAV_HOST, CLAMAV_PORT)) as connection:
        connection.sendall(b"zINSTREAM\0")
        for offset in range(0, len(image_bytes), 64 * 1024):
            chunk = image_bytes[offset:offset + 64 * 1024]
            connection.sendall(struct.pack("!I", len(chunk)) + chunk)
        connection.sendall(b"\0\0\0\0")
        response = bytearray()
        while b"\0" not in response:
            chunk = connection.recv(4096)
            if not chunk:
                break
            response.extend(chunk)
    result = bytes(response).split(b"\0", 1)[0].decode("utf-8", errors="replace")
    if result.endswith(": OK"):
        return
    if result.endswith(" FOUND"):
        raise ValueError("El antivirus rechazó la imagen.")
    raise RuntimeError("El servicio antivirus no pudo analizar la imagen.")


def _download_catalog_image(image_url: str) -> bytes:
    parsed_url = urlparse(image_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        raise ValueError("La imagen del catálogo no tiene una URL segura.")
    request = Request(image_url, headers={"User-Agent": "CalceMatices/1.0"})
    with urlopen(request) as response:
        image = response.read(MAX_CATALOG_IMAGE_BYTES + 1)
    if len(image) > MAX_CATALOG_IMAGE_BYTES:
        raise ValueError("La imagen del catálogo supera el límite permitido.")
    if not image:
        raise ValueError("No se pudo descargar la imagen del catálogo.")
    return image


def _prepare_rapidapi_image(image_bytes: bytes, label: str) -> bytes:
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            if max(source.size) > 4096:
                raise ValueError(
                    f"{label} no puede superar 4096 píxeles por lado."
                )
            image = ImageOps.exif_transpose(source)
            if min(image.size) < 150:
                raise ValueError(
                    f"{label} debe medir al menos 150 × 150 píxeles."
                )
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            else:
                image = image.convert("RGB")
            image.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            for quality in (85, 75, 65):
                output = io.BytesIO()
                image.save(
                    output,
                    format="JPEG",
                    quality=quality,
                    optimize=True,
                )
                prepared_image = output.getvalue()
                if len(prepared_image) <= MAX_RAPIDAPI_IMAGE_BYTES:
                    return prepared_image
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError(f"{label} no es una imagen compatible.") from error
    raise ValueError(f"{label} supera el límite de 5 MB.")


def _upper_body_reference_image(person_image: bytes) -> bytes:
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(person_image)) as source:
        image = ImageOps.exif_transpose(source)
        width, height = image.size
        crop = image.crop(
            (
                round(width * 0.15),
                round(height * 0.18),
                round(width * 0.85),
                round(height * 0.66),
            )
        ).convert("RGB")
        if min(crop.size) < 150:
            scale = max(150 / crop.width, 150 / crop.height)
            crop = crop.resize(
                (
                    round(crop.width * scale),
                    round(crop.height * scale),
                ),
                Image.Resampling.LANCZOS,
            )
        output = io.BytesIO()
        crop.save(output, format="JPEG", quality=85, optimize=True)
    return _prepare_rapidapi_image(
        output.getvalue(),
        "La referencia superior recortada",
    )


def _read_rapidapi_json(response) -> Dict[str, object]:
    response_body = response.read(MAX_RAPIDAPI_RESPONSE_BYTES + 1)
    if len(response_body) > MAX_RAPIDAPI_RESPONSE_BYTES:
        raise ValueError("RapidAPI devolvió una respuesta demasiado grande.")
    try:
        result = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("RapidAPI devolvió una respuesta inválida.") from error
    if not isinstance(result, dict):
        raise ValueError("RapidAPI devolvió una respuesta inválida.")
    error_code = result.get("error_code")
    if error_code not in (0, "0"):
        error_message = result.get("error_msg")
        detail = (
            error_message.strip()[:200]
            if isinstance(error_message, str) and error_message.strip()
            else f"código {error_code}"
        )
        raise ValueError(f"RapidAPI no pudo procesar la tarea ({detail}).")
    return result


def _rapidapi_http_error_detail(error: HTTPError) -> str:
    try:
        body = error.read(4096).decode("utf-8", errors="replace").strip()
    except OSError:
        return ""
    if not body:
        return ""
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return body[:240]
    if isinstance(payload, dict):
        for key in ("message", "error", "detail", "error_msg", "description"):
            detail = payload.get(key)
            if isinstance(detail, str) and detail.strip():
                return detail.strip()[:240]
    return body[:240]


def _describe_try_on_provider_error(error: Exception) -> str:
    if isinstance(error, HTTPError):
        detail = _rapidapi_http_error_detail(error)
        return (
            f"HTTP {error.code}: {detail}"
            if detail
            else f"HTTP {error.code}"
        )
    if isinstance(error, ValueError):
        return str(error)[:200]
    return type(error).__name__


def _rapidapi_task_result_for(
    task_id: str,
    host: str,
    api_key: str,
    endpoint: str,
    provider_name: str,
) -> str:
    poll_count = 0
    request_url = (
        f"{endpoint}?"
        f"{urlencode({'task_id': task_id})}"
    )
    while True:
        request = Request(
            request_url,
            headers={
                "x-rapidapi-key": api_key,
                "x-rapidapi-host": host,
                "Accept": "application/json",
            },
        )
        with urlopen(request) as response:
            result = _read_rapidapi_json(response)
        task_status = result.get("task_status")
        if task_status == 2:
            output = result.get("output")
            image_url = (
                output.get("image_url")
                if isinstance(output, dict)
                else None
            )
            parsed_url = (
                urlparse(image_url)
                if isinstance(image_url, str)
                else None
            )
            if (
                not parsed_url
                or parsed_url.scheme != "https"
                or not parsed_url.netloc
            ):
                raise ValueError(
                    f"{provider_name} no devolvió una URL de imagen válida."
                )
            return image_url
        if task_status not in (0, 1):
            raise ValueError(
                f"{provider_name} devolvió un estado de tarea inesperado."
            )
        poll_interval = (
            RAPIDAPI_EARLY_POLL_INTERVALS_SECONDS[poll_count]
            if poll_count < len(RAPIDAPI_EARLY_POLL_INTERVALS_SECONDS)
            else RAPIDAPI_POLL_INTERVAL_SECONDS
        )
        time.sleep(poll_interval)
        poll_count += 1


def _rapidapi_task_result(task_id: str) -> str:
    return _rapidapi_task_result_for(
        task_id,
        RAPIDAPI_HOST,
        RAPIDAPI_KEY,
        RAPIDAPI_TASK_RESULT_ENDPOINT,
        "Try on Clothes Pro",
    )


def _prepare_rapidapi_garment_files(
    person_image: bytes,
    products: Tuple[ProductoVestua, ...],
) -> Dict[str, Tuple[str, bytes, str]]:
    categories = {
        _virtual_try_on_category(product): product
        for product in products
    }
    if len(products) == 2 and set(categories) != {"upper_body", "lower_body"}:
        raise ValueError("Combina una prenda superior con una inferior.")
    if len(products) == 1 and not set(categories).issubset(
        {"upper_body", "lower_body", "dresses"}
    ):
        raise ValueError("El Probador solo admite prendas superiores, inferiores o vestidos.")
    if len(products) not in (1, 2):
        raise ValueError("Selecciona una prenda superior y una inferior como máximo.")

    def prepare_selected_garment(product: ProductoVestua, label: str) -> bytes:
        product_image_url = CATALOG_IMAGES_BY_URL.get(product.url)
        if not product_image_url:
            raise ValueError(f"{label} no tiene una imagen disponible.")
        return _prepare_rapidapi_image(
            _download_catalog_image(product_image_url),
            label,
        )

    files: Dict[str, Tuple[str, bytes, str]] = {}
    top_product = categories.get("upper_body") or categories.get("dresses")
    bottom_product = categories.get("lower_body")
    if bottom_product and not top_product:
        top_garment = _upper_body_reference_image(person_image)
        files["top_garment"] = ("top-garment.jpg", top_garment, "image/jpeg")

    garment_jobs = []
    if top_product:
        garment_jobs.append(
            ("top_garment", "top-garment.jpg", top_product, "La prenda superior")
        )
    if bottom_product:
        garment_jobs.append(
            (
                "bottom_garment",
                "bottom-garment.jpg",
                bottom_product,
                "La prenda inferior",
            )
        )
    if len(garment_jobs) == 2:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(prepare_selected_garment, job[2], job[3])
                for job in garment_jobs
            ]
            for job, future in zip(garment_jobs, futures):
                files[job[0]] = (job[1], future.result(), "image/jpeg")
    else:
        for field, filename, product, label in garment_jobs:
            files[field] = (
                filename,
                prepare_selected_garment(product, label),
                "image/jpeg",
            )
    return files


def _rapidapi_try_on_with_garments(
    person_image: bytes,
    garment_files: Dict[str, Tuple[str, bytes, str]],
) -> Dict[str, str]:
    files = {
        "person_image": ("person.jpg", person_image, "image/jpeg"),
        **garment_files,
    }
    body, boundary = _multipart_form(
        {"task_type": "async", "resolution": "1024"},
        files,
    )
    request = Request(
        RAPIDAPI_ENDPOINT,
        data=body,
        headers={
            "x-rapidapi-key": RAPIDAPI_KEY,
            "x-rapidapi-host": RAPIDAPI_HOST,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urlopen(request) as response:
        result = _read_rapidapi_json(response)
    task_id = result.get("task_id")
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("RapidAPI no devolvió un identificador de tarea.")
    return {"result_image_url": _rapidapi_task_result(task_id)}


def _rapidapi_try_on(
    person_image: bytes,
    products: Tuple[ProductoVestua, ...],
) -> Dict[str, str]:
    return _rapidapi_try_on_with_garments(
        person_image,
        _prepare_rapidapi_garment_files(person_image, products),
    )


def _multipart_form(
    fields: Dict[str, str],
    files: Dict[str, Tuple[str, bytes, str]],
) -> Tuple[bytes, str]:
    boundary = f"----CalceMatices{uuid.uuid4().hex}"
    parts = []
    for name, value in fields.items():
        parts.extend(
            (
                f"--{boundary}\r\n".encode("ascii"),
                (
                    f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                ).encode("ascii"),
                value.encode("utf-8"),
                b"\r\n",
            )
        )
    for name, (filename, content, content_type) in files.items():
        parts.extend(
            (
                f"--{boundary}\r\n".encode("ascii"),
                (
                    f'Content-Disposition: form-data; name="{name}"; '
                    f'filename="{filename}"\r\n'
                ).encode("ascii"),
                f"Content-Type: {content_type}\r\n\r\n".encode("ascii"),
                content,
                b"\r\n",
            )
        )
    parts.append(f"--{boundary}--\r\n".encode("ascii"))
    return b"".join(parts), boundary


def _image_mime_type(image: bytes) -> Optional[str]:
    if image.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image.startswith(b"RIFF") and image[8:12] == b"WEBP":
        return "image/webp"
    return None


def _datatobiz_result_source(value: object) -> Optional[Tuple[str, str]]:
    if isinstance(value, dict):
        for key in ("result_image_url", "image_url", "imageUrl", "output_url", "url"):
            image_url = value.get(key)
            if isinstance(image_url, str):
                parsed_url = urlparse(image_url)
                if parsed_url.scheme == "https" and parsed_url.netloc:
                    return "result_image_url", image_url
        for key in (
            "result_image",
            "image_base64",
            "image",
            "output",
            "result",
            "data",
        ):
            source = _datatobiz_result_source(value.get(key))
            if source:
                return source
    elif isinstance(value, str):
        if value.startswith("data:image/"):
            mime_type, separator, encoded_image = value.partition(";base64,")
            if separator and mime_type in {
                "data:image/jpeg",
                "data:image/png",
                "data:image/webp",
            }:
                try:
                    image = base64.b64decode(encoded_image, validate=True)
                except (binascii.Error, ValueError):
                    return None
                detected_mime_type = _image_mime_type(image)
                if detected_mime_type == mime_type[5:]:
                    return "result_image_data_url", value
        parsed_url = urlparse(value)
        if parsed_url.scheme == "https" and parsed_url.netloc:
            return "result_image_url", value
        try:
            image = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError):
            return None
        mime_type = _image_mime_type(image)
        if mime_type:
            image_data_url = (
                f"data:{mime_type};base64,"
                f"{base64.b64encode(image).decode('ascii')}"
            )
            return "result_image_data_url", image_data_url
    return None


def _datatobiz_response_source(response) -> Tuple[str, str]:
    response_body = response.read(MAX_DATATOBIZ_RESPONSE_BYTES + 1)
    if len(response_body) > MAX_DATATOBIZ_RESPONSE_BYTES:
        raise ValueError("DataToBiz devolvió una respuesta demasiado grande.")
    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
    mime_type = _image_mime_type(response_body)
    if mime_type and (
        content_type == mime_type
        or content_type == "application/octet-stream"
    ):
        return (
            "result_image_data_url",
            f"data:{mime_type};base64,"
            f"{base64.b64encode(response_body).decode('ascii')}",
        )
    if content_type.startswith("image/"):
        raise ValueError("DataToBiz devolvió un formato de imagen no compatible.")
    try:
        payload = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = response_body.decode("utf-8", errors="replace").strip()
    image_source = _datatobiz_result_source(payload)
    if image_source:
        return image_source
    raise ValueError("DataToBiz no devolvió una imagen en un formato reconocido.")


def _datatobiz_try_on(
    person_image: bytes,
    product: ProductoVestua,
) -> Dict[str, str]:
    product_image_url = CATALOG_IMAGES_BY_URL.get(product.url)
    if not product_image_url:
        raise ValueError("La prenda superior no tiene una imagen disponible.")
    return _datatobiz_try_on_with_images(
        person_image,
        _download_catalog_image(product_image_url),
    )


def _datatobiz_try_on_with_images(
    person_image: bytes,
    garment_image: bytes,
) -> Dict[str, str]:
    person_image = _prepare_rapidapi_image(person_image, "La foto personal")
    garment_image = _prepare_rapidapi_image(garment_image, "La prenda superior")
    body, boundary = _multipart_form(
        {},
        {
            "personImage": ("person.jpg", person_image, "image/jpeg"),
            "clothImage": ("cloth.jpg", garment_image, "image/jpeg"),
        },
    )
    request = Request(
        DATATOBIZ_RAPIDAPI_ENDPOINT,
        data=body,
        headers={
            "x-rapidapi-key": DATATOBIZ_RAPIDAPI_KEY,
            "x-rapidapi-host": DATATOBIZ_RAPIDAPI_HOST,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json, image/*",
        },
        method="POST",
    )
    with urlopen(request) as response:
        source_key, image_source = _datatobiz_response_source(response)
    return {source_key: image_source}


def _try_on_diffusion_response_source(response) -> Tuple[str, str]:
    response_body = response.read(MAX_DATATOBIZ_RESPONSE_BYTES + 1)
    if len(response_body) > MAX_DATATOBIZ_RESPONSE_BYTES:
        raise ValueError("Try-On Diffusion devolvió una respuesta demasiado grande.")
    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
    mime_type = _image_mime_type(response_body)
    if mime_type and (
        content_type == mime_type
        or content_type == "application/octet-stream"
    ):
        return (
            "result_image_data_url",
            f"data:{mime_type};base64,"
            f"{base64.b64encode(response_body).decode('ascii')}",
        )
    if content_type.startswith("image/"):
        raise ValueError("Try-On Diffusion devolvió una imagen no compatible.")
    try:
        payload = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = response_body.decode("utf-8", errors="replace").strip()
    image_source = _datatobiz_result_source(payload)
    if image_source:
        return image_source
    raise ValueError("Try-On Diffusion no devolvió una imagen reconocible.")


def _try_on_diffusion(
    person_image: bytes,
    product: ProductoVestua,
) -> Dict[str, str]:
    product_image_url = CATALOG_IMAGES_BY_URL.get(product.url)
    if not product_image_url:
        raise ValueError("La prenda seleccionada no tiene una imagen disponible.")
    return _try_on_diffusion_with_images(
        person_image,
        _download_catalog_image(product_image_url),
    )


def _try_on_diffusion_with_images(
    person_image: bytes,
    garment_image: bytes,
) -> Dict[str, str]:
    person_image = _prepare_rapidapi_image(person_image, "La foto personal")
    garment_image = _prepare_rapidapi_image(garment_image, "La prenda seleccionada")
    body, boundary = _multipart_form(
        {},
        {
            "avatar_image": ("avatar.jpg", person_image, "image/jpeg"),
            "clothing_image": ("clothing.jpg", garment_image, "image/jpeg"),
        },
    )
    request = Request(
        DIFFUSION_RAPIDAPI_ENDPOINT,
        data=body,
        headers={
            "x-rapidapi-key": RAPIDAPI_DIFFUSION_KEY,
            "x-rapidapi-host": DIFFUSION_RAPIDAPI_HOST,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json, image/*",
        },
        method="POST",
    )
    with urlopen(request) as response:
        source_key, image_source = _try_on_diffusion_response_source(response)
    return {source_key: image_source}


def _try_on_vton4(
    person_image: bytes,
    product: ProductoVestua,
) -> Dict[str, str]:
    product_image_url = CATALOG_IMAGES_BY_URL.get(product.url)
    if not product_image_url:
        raise ValueError("La prenda seleccionada no tiene una imagen disponible.")
    return _try_on_vton4_with_images(
        person_image,
        _download_catalog_image(product_image_url),
    )


def _try_on_vton4_with_images(
    person_image: bytes,
    garment_image: bytes,
) -> Dict[str, str]:
    person_image = _prepare_rapidapi_image(person_image, "La foto personal")
    garment_image = _prepare_rapidapi_image(garment_image, "La prenda seleccionada")
    body, boundary = _multipart_form(
        {},
        {
            "personImage": ("person.jpg", person_image, "image/jpeg"),
            "clothImage": ("cloth.jpg", garment_image, "image/jpeg"),
        },
    )
    request = Request(
        VTON4_RAPIDAPI_ENDPOINT,
        data=body,
        headers={
            "x-rapidapi-key": RAPIDAPI_VTON4_KEY,
            "x-rapidapi-host": VTON4_RAPIDAPI_HOST,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json, image/*",
        },
        method="POST",
    )
    with urlopen(request) as response:
        source_key, image_source = _try_on_diffusion_response_source(response)
    return {source_key: image_source}


def _try_on_clothing_api(
    person_image: bytes,
    product: ProductoVestua,
) -> Dict[str, str]:
    product_image_url = CATALOG_IMAGES_BY_URL.get(product.url)
    if not product_image_url:
        raise ValueError("La prenda seleccionada no tiene una imagen disponible.")
    category = _virtual_try_on_category(product)
    return _try_on_clothing_api_with_images(
        person_image,
        _download_catalog_image(product_image_url),
        category,
    )


def _try_on_clothing_api_with_images(
    person_image: bytes,
    garment_image: bytes,
    category: str,
) -> Dict[str, str]:
    garment_type = {
        "upper_body": "upper",
        "lower_body": "lower",
        "dresses": "full",
    }.get(category)
    if not garment_type:
        raise ValueError("La categoría de prenda no es compatible con Clothing Try-On API.")
    person_image = _prepare_rapidapi_image(person_image, "La foto personal")
    garment_image = _prepare_rapidapi_image(garment_image, "La prenda seleccionada")
    body, boundary = _multipart_form(
        {"garment_type": garment_type},
        {
            "person_image": ("person.jpg", person_image, "image/jpeg"),
            "garment_image": ("garment.jpg", garment_image, "image/jpeg"),
        },
    )
    request = Request(
        CLOTHING_TRYON_RAPIDAPI_ENDPOINT,
        data=body,
        headers={
            "x-rapidapi-key": RAPIDAPI_CLOTHING_TRYON_KEY,
            "x-rapidapi-host": CLOTHING_TRYON_RAPIDAPI_HOST,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "image/jpeg, image/png",
        },
        method="POST",
    )
    with urlopen(request) as response:
        response_body = response.read(MAX_DATATOBIZ_RESPONSE_BYTES + 1)
        if len(response_body) > MAX_DATATOBIZ_RESPONSE_BYTES:
            raise ValueError("Clothing Try-On API devolvió una imagen demasiado grande.")
        mime_type = _image_mime_type(response_body)
        if mime_type not in ("image/jpeg", "image/png"):
            raise ValueError("Clothing Try-On API no devolvió una imagen JPEG o PNG válida.")
        return {
            "result_image_data_url": (
                f"data:{mime_type};base64,"
                f"{base64.b64encode(response_body).decode('ascii')}"
            )
        }


def _try_on_clothes_refiner(
    person_image: bytes,
    coarse_image_url: str,
    products: Tuple[ProductoVestua, ...],
    gender: str,
) -> Dict[str, str]:
    return _try_on_clothes_refiner_with_garments(
        person_image,
        coarse_image_url,
        gender,
        _prepare_rapidapi_garment_files(person_image, products),
    )


def _try_on_clothes_refiner_with_garments(
    person_image: bytes,
    coarse_image_url: str,
    gender: str,
    garment_files: Dict[str, Tuple[str, bytes, str]],
) -> Dict[str, str]:
    coarse_image = _prepare_rapidapi_image(
        _download_catalog_image(coarse_image_url),
        "El resultado preliminar",
    )
    files = {
        "coarse_image": ("coarse.jpg", coarse_image, "image/jpeg"),
        "person_image": ("person.jpg", person_image, "image/jpeg"),
        **garment_files,
    }
    body, boundary = _multipart_form(
        {"task_type": "async", "gender": gender},
        files,
    )
    request = Request(
        REFINER_RAPIDAPI_ENDPOINT,
        data=body,
        headers={
            "x-rapidapi-key": RAPIDAPI_REFINER_KEY,
            "x-rapidapi-host": REFINER_RAPIDAPI_HOST,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urlopen(request) as response:
        result = _read_rapidapi_json(response)
    task_id = result.get("task_id")
    if not isinstance(task_id, str) or not task_id:
        raise ValueError(
            "Try on Clothes Refiner no devolvió un identificador de tarea."
        )
    result_image_url = _rapidapi_task_result_for(
        task_id,
        REFINER_RAPIDAPI_HOST,
        RAPIDAPI_REFINER_KEY,
        REFINER_RAPIDAPI_TASK_RESULT_ENDPOINT,
        "Try on Clothes Refiner",
    )
    return {"result_image_url": result_image_url}


def _supports_datatobiz_fallback(
    products: Tuple[ProductoVestua, ...],
) -> bool:
    return (
        len(products) == 1
        and _virtual_try_on_category(products[0]) == "upper_body"
    )


def _datatobiz_try_on_with_fallback(
    person_image: bytes,
    product: ProductoVestua,
) -> Dict[str, str]:
    try:
        return _datatobiz_try_on(person_image, product)
    except (HTTPError, URLError, TimeoutError, OSError, IncompleteRead) as primary_error:
        if isinstance(primary_error, HTTPError) and primary_error.code < 500:
            raise
        if not RAPIDAPI_KEY:
            raise
        try:
            result = _rapidapi_try_on(person_image, (product,))
        except (
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            IncompleteRead,
            ValueError,
        ) as fallback_error:
            raise TryOnProvidersError(
                primary_error,
                fallback_error,
                primary_name="DataToBiz",
                fallback_name="Try on Clothes Pro",
            ) from fallback_error
        result["detail"] = "Resultado Probador (respaldo Try on Clothes Pro)"
        return result


def _available_automatic_try_on_providers(
    products: Tuple[ProductoVestua, ...],
) -> Tuple[str, ...]:
    providers = []
    if RAPIDAPI_KEY:
        providers.append("rapidapi")
    if DATATOBIZ_RAPIDAPI_KEY and _supports_datatobiz_fallback(products):
        providers.append("datatobiz")
    if len(products) == 1 and RAPIDAPI_DIFFUSION_KEY:
        providers.append("diffusion")
    if RAPIDAPI_KEY and RAPIDAPI_REFINER_KEY:
        providers.append("refiner")
    if len(products) == 1 and RAPIDAPI_VTON4_KEY:
        providers.append("vton4")
    if len(products) == 1 and RAPIDAPI_CLOTHING_TRYON_KEY:
        providers.append("clothing_tryon")
    return tuple(providers)


def _try_on_with_fallback(
    person_image: bytes,
    products: Tuple[ProductoVestua, ...],
    gender: str = "woman",
) -> Dict[str, str]:
    provider_names = {
        "rapidapi": "Try on Clothes Pro",
        "datatobiz": "DataToBiz",
        "diffusion": "Try-On Diffusion",
        "refiner": "Try on Clothes Refiner",
        "vton4": "Virtual Try On 4",
        "clothing_tryon": "Clothing Try-On API",
    }
    failures = []
    for provider in _available_automatic_try_on_providers(products):
        try:
            if provider == "rapidapi":
                result = _rapidapi_try_on(person_image, products)
            elif provider == "datatobiz":
                result = _datatobiz_try_on(person_image, products[0])
            elif provider == "diffusion":
                result = _try_on_diffusion(person_image, products[0])
            elif provider == "refiner":
                garment_files = _prepare_rapidapi_garment_files(
                    person_image,
                    products,
                )
                coarse_result = _rapidapi_try_on_with_garments(
                    person_image,
                    garment_files,
                )
                coarse_image_url = coarse_result.get("result_image_url")
                if not coarse_image_url:
                    raise ValueError(
                        "Try on Clothes Pro no devolvió la imagen preliminar "
                        "requerida por Refiner."
                    )
                result = _try_on_clothes_refiner_with_garments(
                    person_image,
                    coarse_image_url,
                    gender,
                    garment_files,
                )
            elif provider == "vton4":
                result = _try_on_vton4(person_image, products[0])
            else:
                result = _try_on_clothing_api(person_image, products[0])
        except (
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            IncompleteRead,
            ValueError,
        ) as error:
            failures.append((provider_names[provider], error))
            continue

        provider_name = provider_names[provider]
        if provider == "datatobiz":
            result["detail"] = "Resultado Probador (respaldo DataToBiz)"
        else:
            fallback_label = "respaldo " if failures else ""
            result["detail"] = f"Resultado Probador ({fallback_label}{provider_name})"
        return result

    if failures:
        raise TryOnAutomaticProvidersError(tuple(failures)) from failures[-1][1]
    raise ValueError(
        "No hay proveedores disponibles y compatibles con esta selección. "
        "Configura una API compatible en el servidor."
    )


def _available_custom_garment_providers(category: str) -> Tuple[str, ...]:
    providers = []
    if RAPIDAPI_KEY:
        providers.append("rapidapi")
    if DATATOBIZ_RAPIDAPI_KEY and category == "upper_body":
        providers.append("datatobiz")
    if RAPIDAPI_DIFFUSION_KEY:
        providers.append("diffusion")
    if RAPIDAPI_KEY and RAPIDAPI_REFINER_KEY:
        providers.append("refiner")
    if RAPIDAPI_VTON4_KEY:
        providers.append("vton4")
    if RAPIDAPI_CLOTHING_TRYON_KEY:
        providers.append("clothing_tryon")
    return tuple(providers)


def _custom_garment_files(
    person_image: bytes,
    garment_image: bytes,
    category: str,
) -> Dict[str, Tuple[str, bytes, str]]:
    files = {}
    if category in {"upper_body", "dresses"}:
        files["top_garment"] = (
            "my-top-garment.jpg",
            garment_image,
            "image/jpeg",
        )
    else:
        files["top_garment"] = (
            "top-reference.jpg",
            _upper_body_reference_image(person_image),
            "image/jpeg",
        )
        files["bottom_garment"] = (
            "my-bottom-garment.jpg",
            garment_image,
            "image/jpeg",
        )
    return files


def _custom_garment_pair_files(
    garments: Dict[str, bytes],
) -> Dict[str, Tuple[str, bytes, str]]:
    return {
        "top_garment": (
            "my-top-garment.jpg",
            garments["upper_body"],
            "image/jpeg",
        ),
        "bottom_garment": (
            "my-bottom-garment.jpg",
            garments["lower_body"],
            "image/jpeg",
        ),
    }


def _custom_garment_pair_try_on_with_provider(
    person_image: bytes,
    garments: Dict[str, bytes],
    provider: str,
    gender: str,
) -> Dict[str, str]:
    garment_files = _custom_garment_pair_files(garments)
    if provider == "rapidapi":
        return _rapidapi_try_on_with_garments(person_image, garment_files)
    if provider == "refiner":
        coarse_result = _rapidapi_try_on_with_garments(
            person_image,
            garment_files,
        )
        coarse_image_url = coarse_result.get("result_image_url")
        if not coarse_image_url:
            raise ValueError(
                "Try on Clothes Pro no devolvió la imagen preliminar requerida por Refiner."
            )
        return _try_on_clothes_refiner_with_garments(
            person_image,
            coarse_image_url,
            gender,
            garment_files,
        )
    raise ValueError(
        "Para combinar una prenda superior y una inferior, selecciona "
        "Automático, Try on Clothes Pro o Clothes Refiner."
    )


def _custom_garment_pair_try_on_automatically(
    person_image: bytes,
    garments: Dict[str, bytes],
    gender: str,
) -> Dict[str, str]:
    providers = []
    if RAPIDAPI_KEY:
        providers.append("rapidapi")
    if RAPIDAPI_KEY and RAPIDAPI_REFINER_KEY:
        providers.append("refiner")

    provider_names = {
        "rapidapi": "Try on Clothes Pro",
        "refiner": "Try on Clothes Refiner",
    }
    failures = []
    for provider in providers:
        try:
            result = _custom_garment_pair_try_on_with_provider(
                person_image,
                garments,
                provider,
                gender,
            )
        except (
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            IncompleteRead,
            ValueError,
        ) as error:
            failures.append((provider_names[provider], error))
            continue
        fallback_label = "respaldo " if failures else ""
        result["detail"] = (
            f"Resultado Probador ({fallback_label}{provider_names[provider]})"
        )
        return result

    if failures:
        raise TryOnAutomaticProvidersError(tuple(failures)) from failures[-1][1]
    raise ValueError(
        "No hay proveedores configurados para combinar dos prendas. "
        "Configura Try on Clothes Pro en el servidor."
    )


def _custom_garment_try_on_with_provider(
    person_image: bytes,
    garment_image: bytes,
    category: str,
    provider: str,
    gender: str,
) -> Dict[str, str]:
    if provider == "rapidapi":
        return _rapidapi_try_on_with_garments(
            person_image,
            _custom_garment_files(person_image, garment_image, category),
        )
    if provider == "datatobiz":
        if category != "upper_body":
            raise ValueError("DataToBiz solo admite una prenda superior individual.")
        try:
            return _datatobiz_try_on_with_images(person_image, garment_image)
        except (HTTPError, URLError, TimeoutError, OSError, IncompleteRead) as primary_error:
            if isinstance(primary_error, HTTPError) and primary_error.code < 500:
                raise
            if not RAPIDAPI_KEY:
                raise
            try:
                result = _rapidapi_try_on_with_garments(
                    person_image,
                    _custom_garment_files(person_image, garment_image, category),
                )
            except (
                HTTPError,
                URLError,
                TimeoutError,
                OSError,
                IncompleteRead,
                ValueError,
            ) as fallback_error:
                raise TryOnProvidersError(
                    primary_error,
                    fallback_error,
                    primary_name="DataToBiz",
                    fallback_name="Try on Clothes Pro",
                ) from fallback_error
            result["detail"] = "Resultado Probador (respaldo Try on Clothes Pro)"
            return result
    if provider == "diffusion":
        return _try_on_diffusion_with_images(person_image, garment_image)
    if provider == "refiner":
        garment_files = _custom_garment_files(
            person_image,
            garment_image,
            category,
        )
        coarse_result = _rapidapi_try_on_with_garments(
            person_image,
            garment_files,
        )
        coarse_image_url = coarse_result.get("result_image_url")
        if not coarse_image_url:
            raise ValueError(
                "Try on Clothes Pro no devolvió la imagen preliminar requerida por Refiner."
            )
        return _try_on_clothes_refiner_with_garments(
            person_image,
            coarse_image_url,
            gender,
            garment_files,
        )
    if provider == "vton4":
        return _try_on_vton4_with_images(person_image, garment_image)
    if provider == "clothing_tryon":
        return _try_on_clothing_api_with_images(
            person_image,
            garment_image,
            category,
        )
    raise ValueError("Selecciona un proveedor de prueba válido.")


def _custom_garment_try_on_automatically(
    person_image: bytes,
    garment_image: bytes,
    category: str,
    gender: str,
) -> Dict[str, str]:
    provider_names = {
        "rapidapi": "Try on Clothes Pro",
        "datatobiz": "DataToBiz",
        "diffusion": "Try-On Diffusion",
        "refiner": "Try on Clothes Refiner",
        "vton4": "Virtual Try On 4",
        "clothing_tryon": "Clothing Try-On API",
    }
    failures = []
    for provider in _available_custom_garment_providers(category):
        try:
            result = _custom_garment_try_on_with_provider(
                person_image,
                garment_image,
                category,
                provider,
                gender,
            )
        except TryOnProvidersError as error:
            failures.extend(
                (
                    (error.primary_name, error.primary_error),
                    (error.fallback_name, error.fallback_error),
                )
            )
            continue
        except (
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            IncompleteRead,
            ValueError,
        ) as error:
            failures.append((provider_names[provider], error))
            continue
        return result
    raise TryOnAutomaticProvidersError(tuple(failures))


@lru_cache(maxsize=8)
def _catalog_recommendations(
    perfil: PerfilMedidas,
    preferencia: str,
) -> Tuple[
    Tuple[ProductoVestua, Optional[Prenda], str, Optional[ResultadoCalce]], ...
]:
    return tuple(sorted(
        (
            (
                product,
                reference,
                reference_label,
                _calculate_fit(reference, perfil, preferencia)
                if reference is not None
                else None,
            )
            for product in CATALOG_PRODUCTS
            for reference, reference_label in (_reference_for_listing(product),)
        ),
        key=lambda item: (
            item[3].puntuacion if item[3] is not None else float("inf"),
            item[0].id,
        ),
    ))


def _size_ranges() -> str:
    ranges = "".join(
        (
            '<span data-standard-size '
            f'data-size-label="{escape(talla.etiqueta, quote=True)}" '
            f'data-size-eu="{escape(talla.europea or "", quote=True)}" '
            f'data-size-us="{escape(talla.estadounidense or "", quote=True)}" '
            f'data-size-bust-min="{talla.limites("busto")[0]}" '
            f'data-size-bust-max="{talla.limites("busto")[1]}" '
            f'data-size-waist-min="{talla.limites("cintura")[0]}" '
            f'data-size-waist-max="{talla.limites("cintura")[1]}" '
            f'data-size-hip-min="{talla.limites("cadera")[0]}" '
            f'data-size-hip-max="{talla.limites("cadera")[1]}"></span>'
        )
        for talla in STANDARD_SIZES
    )
    return f'<div data-standard-size-ranges hidden>{ranges}</div>'


def _format_measure(value: Optional[float]) -> str:
    return "Ingresa medida" if value is None else f"{value:.1f} cm"


def _format_difference(value: Optional[float]) -> str:
    if value is None:
        return "—"
    return f"{'+' if value > 0 else ''}{value:.1f} cm"


def _render_measure(measure) -> str:
    return f"""<div class="measure-card">
      <strong>{escape(measure.nombre)}</strong>
      <div class="metric"><span>Prenda</span><b>{_format_measure(measure.prenda)}</b></div>
      <div class="metric"><span>Tu cuerpo</span><b>{_format_measure(measure.cuerpo)}</b></div>
      <div class="metric"><span>Holgura</span><b>{_format_difference(measure.holgura)}</b></div>
    </div>"""


def _fit_explanation(
    resultado: ResultadoCalce,
    preferencia: str,
    elasticidad: float,
    tolerancia: float,
) -> str:
    minimum, maximum, _ = {
        "adjusted": (0, 4, 2),
        "regular": (2, 8, 5),
        "loose": (6, 14, 10),
    }.get(preferencia, (2, 8, 5))
    if elasticidad >= 8:
        minimum = max(minimum, -1)

    entered = tuple(measure for measure in resultado.medidas if measure.cuerpo is not None)
    missing = tuple(
        measure.nombre.lower()
        for measure in resultado.medidas
        if measure.cuerpo is None
    )
    if not entered:
        return "Ingresa tus medidas para comparar tu cuerpo con las medidas de esta prenda."
    if missing:
        comparison = "; ".join(
            f"{measure.nombre.lower()}: holgura {_format_difference(measure.holgura)}"
            for measure in entered
        )
        return (
            f"Revisión parcial: faltan tus medidas de {', '.join(missing)}. "
            f"Con lo ingresado, {comparison}. Completa las medidas para una comparación más completa."
        )

    status = resultado.diagnostico.etiqueta
    comparison = "; ".join(
        f"{measure.nombre.lower()}: prenda {_format_measure(measure.prenda)}, "
        f"tu cuerpo {_format_measure(measure.cuerpo)}, "
        f"holgura {_format_difference(measure.holgura)}"
        for measure in entered
    )
    if status == "Podría quedarte bien":
        reason = (
            f"Las holguras están dentro del rango orientativo de "
            f"{minimum:g} a {maximum:g} cm para el calce que elegiste."
        )
    elif status == "Podría quedar estrecha":
        affected = tuple(
            measure
            for measure in entered
            if measure.holgura < minimum - tolerancia
        )
        details = " y ".join(
            f"{measure.nombre.lower()} ({_format_difference(measure.holgura)})"
            for measure in affected
        )
        reason = (
            f"Podría quedar estrecha: las holguras de {details or 'una o más medidas'} "
            f"quedan por debajo del mínimo orientativo de {minimum:g} cm, "
            "incluso considerando la tolerancia de corte."
        )
    elif status == "Podría quedar holgada":
        affected = tuple(
            measure
            for measure in entered
            if measure.holgura > maximum + tolerancia
        )
        details = " y ".join(
            f"{measure.nombre.lower()} ({_format_difference(measure.holgura)})"
            for measure in affected
        )
        reason = (
            f"Podría quedar holgada: las holguras de {details or 'una o más medidas'} "
            f"superan el máximo orientativo de {maximum:g} cm, "
            "incluso considerando la tolerancia de corte."
        )
    elif status == "Ajuste al límite":
        affected = " y ".join(
            f"{measure.nombre.lower()} ({_format_difference(measure.holgura)})"
            for measure in entered
            if measure.holgura < minimum
        )
        reason = (
            f"Las holguras de {affected or 'una o más medidas'} están cerca del mínimo de {minimum:g} cm; "
            "el resultado puede variar dentro de la tolerancia de corte."
        )
    elif status == "Holgura al límite":
        affected = " y ".join(
            f"{measure.nombre.lower()} ({_format_difference(measure.holgura)})"
            for measure in entered
            if measure.holgura > maximum
        )
        reason = (
            f"Las holguras de {affected or 'una o más medidas'} están cerca del máximo de {maximum:g} cm; "
            "el resultado puede variar dentro de la tolerancia de corte."
        )
    else:
        reason = "La clasificación es orientativa; revisa los valores comparados."
    return f"{reason} Comparación: {comparison}. No garantiza el calce real."


def _render_product(
    prenda,
    resultado: ResultadoCalce,
    indice: int,
    preferencia: str,
) -> str:
    es_primera = indice == 0
    badge = resultado.diagnostico.etiqueta
    measures = "".join(_render_measure(measure) for measure in resultado.medidas)
    image = VESTUA_IMAGES.get(prenda.marca, {}).get(prenda.categoria, {})
    image_url = image.get("image_url", "")
    image_product_url = image.get("product_url", prenda.fuente)
    image_title = image.get("product_title", f"{prenda.categoria} {prenda.marca}")
    product_size = image.get("product_size", "")
    image_markup = (
        f'<a class="product-image-link" href="{escape(image_product_url, quote=True)}" '
        f'target="_blank" rel="noopener noreferrer" '
        f'aria-label="Ver referencia de {escape(prenda.marca, quote=True)} '
        f'{escape(prenda.categoria, quote=True)} en Vestua">'
        f'<img class="product-image" src="{escape(image_url, quote=True)}" '
        f'alt="Imagen referencial de {escape(image_title, quote=True)} en Vestua" '
        'loading="lazy" referrerpolicy="no-referrer">'
        '<span class="image-source">Imagen referencial · Vestua</span></a>'
        if image_url
        else '<div class="product-image-placeholder" aria-label="Imagen no disponible">'
        f'Referencia {escape(prenda.categoria)} · {escape(prenda.marca)} no disponible en Vestua</div>'
    )
    product_visual = (
        f'<div class="product-visual">{image_markup}'
        f'<span class="vestua-size">Talla Vestua: '
        f'<strong>{escape(product_size) if product_size else "No disponible"}</strong>'
        "</span></div>"
    )
    mold_origin = BRAND_MOLD_ORIGINS.get(prenda.marca)
    mold_origin_markup = (
        f'<div class="product-mold-origin">Molde {escape(mold_origin)}</div>'
        if mold_origin
        else ""
    )
    hidden = "" if es_primera else " hidden"
    return f"""<article class="product-card carousel-card" data-carousel-card
      aria-hidden="{'false' if es_primera else 'true'}"{hidden}>
      <div class="product-top">
        {product_visual}
        <div class="product-summary">
          <div class="product-brand">{escape(prenda.marca)} · {escape(prenda.linea)}</div>
          {mold_origin_markup}
          <div class="product-name">{escape(image_title)}</div>
          <div class="product-meta">{escape(prenda.categoria)} · Fit {escape(prenda.calce)} · {escape(prenda.tela)}<br>
            Elasticidad {prenda.elasticidad:g}% · Holgura diseño {prenda.holgura_diseno:g} cm · Origen {escape(prenda.origen)}</div>
        </div>
        <span class="recommend-badge verdict {escape(resultado.diagnostico.clase_css)}" hidden>{escape(badge)}</span>
      </div>
      <div class="fit-detail">
        <div class="fit-heading">
          <strong class="verdict {escape(resultado.diagnostico.clase_css)}">{escape(resultado.diagnostico.etiqueta)}</strong>
          <span>Referencia de medidas, no una talla</span>
        </div>
        <details class="fit-explanation">
          <summary>Ver por qué y comparar medidas</summary>
          <div class="explanation-content">
            <p>{escape(_fit_explanation(resultado, preferencia, prenda.elasticidad, prenda.tolerancia))}</p>
            <div class="measure-grid">{measures}</div>
            <div class="fit-foot">Tolerancia de la referencia: <b>±{prenda.tolerancia:g} cm</b></div>
            <p class="image-disclaimer">La ficha enlazada es una publicación de Vestua de la misma marca y categoría, no necesariamente la misma prenda de la matriz. La app compara cintura y cadera usando medidas de referencia; Vestua no publica medidas físicas específicas de esta ficha.</p>
          </div>
        </details>
      </div>
    </article>"""


def _render_store_recommendation(
    product: ProductoVestua,
    reference,
    result: ResultadoCalce,
    reference_label: str,
    index: int,
    preference: str,
    profile: PerfilMedidas,
) -> str:
    store = CATALOG_STORES_BY_URL.get(product.url, "Vestua")
    image_url = CATALOG_IMAGES_BY_URL.get(product.url, "")
    hidden = " hidden" if index else ""
    measures = "".join(_render_measure(measure) for measure in result.medidas)
    image = (
        f'<a class="product-image-link" href="{escape(product.url, quote=True)}" '
        f'target="_blank" rel="noopener noreferrer">'
        f'<img class="product-image" src="{escape(image_url, quote=True)}" '
        f'alt="Imagen de {escape(product.titulo, quote=True)} en {escape(store, quote=True)}" '
        'loading="lazy" referrerpolicy="no-referrer">'
        f'<span class="image-source">Ver prenda · {escape(store)}</span></a>'
        if image_url
        else '<div class="product-image-placeholder">Imagen no disponible</div>'
    )
    fit_description = _fit_explanation(
        result,
        preference,
        getattr(reference, "elasticidad", 0),
        getattr(reference, "tolerancia", 0),
    )
    return f"""<article class="product-card carousel-card store-recommendation-card"
      data-carousel-card aria-hidden="{'true' if index else 'false'}"{hidden}>
      <div class="product-top">
        <div class="product-visual">{image}
          <span class="vestua-size">Talla publicada: <strong>{escape(product.talla or "No indicada")}</strong></span>
        </div>
        <div class="product-summary">
          <div class="product-brand">{escape(store)} · {escape(product.marca or store)}</div>
          <div class="product-name">{escape(product.titulo)}</div>
          <div class="product-meta">{escape(product.tipo_prenda)} · {_format_price(product.precio_clp)}<br>
            Referencia estimada: {escape(reference_label)}</div>
          <a class="catalog-buy-link" href="{escape(product.url, quote=True)}"
            target="_blank" rel="noopener noreferrer">Ver prenda en {escape(store)}</a>
        </div>
        <span class="recommend-badge verdict {escape(result.diagnostico.clase_css)}" hidden>
          {escape(result.diagnostico.etiqueta)}</span>
      </div>
      <div class="fit-detail">
        <div class="fit-heading">
          <strong class="verdict {escape(result.diagnostico.clase_css)}">
            {escape(result.diagnostico.etiqueta)}</strong>
          <span>Estimación con medidas de referencia</span>
        </div>
        <details class="fit-explanation">
          <summary>Ver medidas comparadas</summary>
          <div class="explanation-content">
            <p>{escape(fit_description)}</p>
            <div class="measure-grid">{measures}</div>
            <p class="image-disclaimer">La tienda no publica medidas físicas específicas de esta prenda. La talla corresponde a la ficha enlazada; confirma la guía de tallas antes de comprar.</p>
          </div>
        </details>
      </div>
    </article>"""


def _store_listing_recommendations(
    profile: PerfilMedidas,
    preference: str,
    categories_allowed: Optional[Tuple[str, ...]] = None,
) -> str:
    if not any(value is not None for value in profile.como_diccionario().values()):
        return ""
    compatible = {
        "Podría quedarte bien",
        "Ajuste al límite",
        "Holgura al límite",
    }
    recommendations = []
    for product in CATALOG_PRODUCTS:
        if product.url not in WOMENSWEAR_STORES_BY_URL:
            continue
        if (
            categories_allowed is not None
            and product.categoria_referencia not in categories_allowed
        ):
            continue
        reference, reference_label = _reference_for_listing(product)
        if reference is None:
            continue
        if categories_allowed is not None and reference.categoria not in categories_allowed:
            continue
        result = _calculate_fit(reference, profile, preference)
        if (
            isfinite(result.puntuacion)
            and result.diagnostico.etiqueta in compatible
        ):
            recommendations.append(
                (product, reference, result, reference_label)
            )
    recommendations.sort(key=lambda item: (item[2].puntuacion, item[0].id))
    store_favorites = []
    for store in ("Paris", "Tricot"):
        favorite = next(
            (item for item in recommendations
             if WOMENSWEAR_STORES_BY_URL.get(item[0].url) == store),
            None,
        )
        if favorite:
            store_favorites.append(favorite)
    selected_ids = {item[0].id for item in store_favorites}
    recommendations = store_favorites + [
        item for item in recommendations if item[0].id not in selected_ids
    ][: 9 - len(store_favorites)]
    recommendations.sort(key=lambda item: (item[2].puntuacion, item[0].id))
    if not recommendations:
        return ""

    slides = "".join(
        _render_store_recommendation(
            product,
            reference,
            result,
            reference_label,
            index,
            preference,
            profile,
        )
        for index, (product, reference, result, reference_label)
        in enumerate(recommendations)
    )
    controls = (
        '<div class="carousel-controls" data-carousel-controls>'
        '<button class="carousel-arrow" type="button" data-previous '
        'aria-label="Ver prenda de tienda anterior" disabled>←</button>'
        '<span class="carousel-position" data-carousel-position '
        'aria-live="polite">Recomendado · 1 de '
        f'{len(recommendations)}</span>'
        '<button class="carousel-arrow" type="button" data-next '
        'aria-label="Ver siguiente prenda de tienda"'
        f'{" disabled" if len(recommendations) == 1 else ""}>→</button>'
        "</div>"
    )
    return (
        '<section class="alternative-recommendations store-listing-recommendations" '
        'id="store-listing-recommendations" aria-labelledby="store-listing-title">'
        '<div class="alternative-heading">'
        '<h2 id="store-listing-title">Prendas de tiendas que podrían quedarte bien</h2>'
        '<p class="sub">Productos disponibles en las tiendas del catálogo, '
        "ordenados por coincidencia con tus medidas. Las medidas de la prenda "
        "son referencias de calce, no datos publicados en la ficha.</p>"
        "</div>"
        '<div class="recommendation-carousel" data-carousel data-store-listing-carousel>'
        f'<div class="carousel-slides">{slides}</div>{controls}</div></section>'
    )


def _alternative_recommendations(
    perfil: PerfilMedidas,
    preferencia: str,
    productos_mostrados: tuple,
    categorias_permitidas: Optional[Tuple[str, ...]] = None,
) -> str:
    if not any(value is not None for value in perfil.como_diccionario().values()):
        return ""

    diagnosticos_compatibles = {
        "Podría quedarte bien",
        "Ajuste al límite",
        "Holgura al límite",
    }
    recomendaciones = sorted(
        (
            (prenda, CALCULATOR.calcular(prenda, perfil, preferencia))
            for prenda in CATALOG.prendas
            if prenda not in productos_mostrados
            and (
                categorias_permitidas is None
                or prenda.categoria in categorias_permitidas
            )
        ),
        key=lambda item: item[1].puntuacion,
    )
    recomendaciones = tuple(
        (prenda, resultado)
        for prenda, resultado in recomendaciones
        if resultado.diagnostico.etiqueta in diagnosticos_compatibles
    )
    if not recomendaciones:
        return ""

    slides = "".join(
        _render_product(prenda, resultado, indice, preferencia)
        for indice, (prenda, resultado) in enumerate(recomendaciones)
    )
    controls = (
        '<div class="carousel-controls" data-carousel-controls>'
        '<button class="carousel-arrow" type="button" data-previous '
        'aria-label="Ver opción compatible anterior" disabled>←</button>'
        '<span class="carousel-position" data-carousel-position '
        'aria-live="polite">Recomendado · 1 de '
        f'{len(recomendaciones)}</span>'
        '<button class="carousel-arrow" type="button" data-next '
        'aria-label="Ver opción compatible siguiente"'
        f'{" disabled" if len(recomendaciones) == 1 else ""}>→</button>'
        "</div>"
    )
    return (
        '<section class="alternative-recommendations" '
        'id="alternative-recommendations" aria-labelledby="alternative-title">'
        '<div class="alternative-heading">'
        '<h2 id="alternative-title">Otras opciones que podrían quedarte bien</h2>'
        '<p class="sub">Prendas con calce compatible o cercano, ordenadas por '
        "coincidencia. Se omiten las referencias del carrusel principal.</p>"
        "</div>"
        '<div class="recommendation-carousel" data-carousel data-alternative-carousel>'
        '<div class="carousel-tabs">'
        '<button class="carousel-tab active" type="button" data-recommended '
        'aria-pressed="true">★ Recomendado</button>'
        '<span class="carousel-hint">Usa las flechas para ver otras opciones</span>'
        "</div>"
        f'<div class="carousel-slides">{slides}</div>{controls}</div></section>'
    )


def _outfit_recommendations(
    profile: PerfilMedidas,
    preference: str,
    limit: int = 3,
    show_outfit_labels: bool = True,
    show_fit_details: bool = False,
) -> str:
    ranked = {}
    for product, reference, _, result in _catalog_recommendations(
        profile, preference
    ):
        if reference is None or result is None:
            continue
        # Se ordenan por mejor calce, sin descartar el resto: las 3 propuestas
        # deben seguir disponibles y mostrar su diagnóstico con transparencia.
        product_type = _normalize_search_text(product.tipo_prenda)
        if product_type in VTON_UPPER_BODY_TYPES:
            ranked.setdefault("upper", []).append((
                product,
                result,
                _product_color_family(product.titulo),
            ))
        elif product_type in VTON_LOWER_BODY_TYPES:
            ranked.setdefault("lower", []).append((
                product,
                result,
                _product_color_family(product.titulo),
            ))
    for products in ranked.values():
        products.sort(key=lambda item: (
            not isfinite(item[1].puntuacion),
            item[1].puntuacion if isfinite(item[1].puntuacion) else 0,
            item[0].precio_clp is None,
            item[0].precio_clp or 0,
            item[0].id,
        ))

    upper_products = tuple(
        item for item in ranked.get("upper", ())
        if _normalize_search_text(item[0].tipo_prenda) not in {"enterito", "vestido", "buzo"}
    )[:100]
    lower_products = ranked.get("lower", ())[:100]
    pair_candidates = []
    for upper in upper_products:
        for lower in lower_products:
            upper_color, lower_color = upper[2], lower[2]
            if upper_color and lower_color:
                harmonious = (upper_color == lower_color or "neutro" in
                              (upper_color, lower_color) or "oscuro" in
                              (upper_color, lower_color) or "claro" in
                              (upper_color, lower_color))
                color_penalty = 0 if harmonious else 0.5
                color_note = ("Tonos combinables: " if harmonious else "Contraste de color: ") + f"{upper_color} + {lower_color}"
            else:
                color_penalty = 0.2
                color_note = ""
            pair_candidates.append((
                upper[1].puntuacion + lower[1].puntuacion + color_penalty,
                upper, lower, color_note,
            ))
    pair_candidates.sort(key=lambda item: (item[0], item[1][0].id, item[2][0].id))

    outfits = []
    used_products = set()

    def render_outfit_product(
        product: ProductoVestua, result: ResultadoCalce, index: int
    ) -> str:
        reference, reference_label = _reference_for_listing(product)
        return _catalog_product_card(
            product,
            reference,
            result,
            reference_label or "",
            index,
            preference,
            profile,
            show_fit_summary=show_fit_details,
        )

    for _, upper, lower, color_note in pair_candidates:
        product_ids = {upper[0].id, lower[0].id}
        if product_ids & used_products:
            continue
        used_products.update(product_ids)
        title = f"{upper[0].tipo_prenda} + {lower[0].tipo_prenda}"
        pieces = "".join(
            render_outfit_product(product, result, len(outfits) * 2 + index)
            for index, (product, result, _) in enumerate((upper, lower))
        )
        outfit_labels = (
            f'<h3>{escape(title)}</h3>'
            + (f'<p class="cart-outfit-color">{escape(color_note)}</p>' if color_note else "")
            if show_outfit_labels else ""
        )
        outfits.append(
            f'<article class="storefront-outfit" aria-label="Conjunto: {escape(title, quote=True)}">'
            f'{outfit_labels}'
            f'<div class="storefront-outfit-pieces">{pieces}</div></article>'
        )
        if len(outfits) == limit:
            break
    return "".join(outfits)


def _storefront_content(
    profile: Optional[PerfilMedidas] = None, preference: str = "regular"
) -> str:
    profile = profile or PerfilMedidas()
    def image_url(product: ProductoVestua) -> str:
        return STOREFRONT_IMAGE_OVERRIDES.get(
            product.url, CATALOG_IMAGES_BY_URL[product.url]
        )

    def image_alt(product: ProductoVestua) -> str:
        if product.url in STOREFRONT_IMAGE_OVERRIDES:
            return f"Imagen referencial de vestido blanco para {product.titulo}."
        return product.titulo

    def image_note(product: ProductoVestua) -> str:
        if product.url in STOREFRONT_IMAGE_OVERRIDES:
            return '<span class="image-source">Imagen referencial · vestido blanco</span>'
        return ""

    category_specs = (
        ("Blusas", "Blusa"),
        ("Jeans", "Jeans"),
        ("Vestidos", "Vestido"),
        ("Chaquetas", "Chaqueta"),
    )
    featured_types = ("Blazer", "Pantalón", "Vestido", "Blusa")
    storefront_types = {
        product_type for _, product_type in category_specs
    } | set(featured_types)
    products_by_type = {}
    for product in CATALOG_PRODUCTS:
        if product.tipo_prenda in storefront_types:
            products_by_type.setdefault(product.tipo_prenda, product)

    categories = "".join(
        f"""<a class="storefront-category" href="/?{urlencode({
            "view": "catalog", "type": product_type
        })}" aria-label="Explorar {escape(label, quote=True)}">
          <img src="{escape(image_url(product), quote=True)}"
            alt="" loading="lazy" referrerpolicy="no-referrer">
          <span class="storefront-category-copy">
            <span class="eyebrow">Descubre</span><strong>{escape(label)}</strong>
            <span>Ver prendas <span aria-hidden="true">→</span></span>
          </span>
        </a>"""
        for label, product_type in category_specs
        if (product := products_by_type.get(product_type)) is not None
    )
    featured = "".join(
        f"""<article class="storefront-product">
          <a class="storefront-product-image" href="{escape(product.url, quote=True)}"
            target="_blank" rel="noopener noreferrer">
            <img src="{escape(image_url(product), quote=True)}"
              alt="{escape(image_alt(product), quote=True)}" loading="lazy"
              referrerpolicy="no-referrer">
            {image_note(product)}
          </a>
          <div class="storefront-product-info">
            <span>{escape(CATALOG_STORES_BY_URL.get(product.url, "Vestua"))}
              · {escape(product.marca or "Marca no indicada")}</span>
            <a href="{escape(product.url, quote=True)}" target="_blank"
              rel="noopener noreferrer">{escape(product.titulo)}</a>
            <strong>{_format_price(product.precio_clp)}</strong>
          </div>
        </article>"""
        for product_type in featured_types
        if (product := products_by_type.get(product_type)) is not None
    )
    outfit_recommendations = _outfit_recommendations(profile, preference)
    hero_product = products_by_type.get("Vestido")
    hero_image = (
        f"""<div class="storefront-hero-visual">
          <img src="{escape(image_url(hero_product), quote=True)}"
            alt="" fetchpriority="high" referrerpolicy="no-referrer">
        </div>"""
        if hero_product
        else ""
    )
    promises = (
        ("Explora distintas tiendas", "Descubre prendas de Vestua, Paris y Tricot."),
        ("Encuentra tu estilo", "Navega por categorías y encuentra nuevas opciones."),
        ("Orientación de calce", "Compara referencias con tus medidas y preferencias."),
        ("Compra en origen", "Confirma disponibilidad directamente en la tienda."),
        ("Elige con confianza", "Usa la información como guía; tú decides qué te gusta."),
    )
    promise_items = "".join(
        f'<li><strong>{escape(title)}</strong><span>{escape(description)}</span></li>'
        for title, description in promises
    )
    return f"""<div class="storefront-page">
      <section class="storefront-hero" aria-labelledby="storefront-title">
        <div class="storefront-hero-copy">
          <span class="eyebrow">Calce · estilo personal</span>
          <h1 id="storefront-title">Tu estilo, tu calce, tu manera de elegir.</h1>
          <p>Explora prendas, descubre nuevos favoritos y encuentra referencias que te ayuden a elegir con más confianza.</p>
        </div>
        <div class="storefront-hero-actions">
          <a class="matices-button matices-button-primary" href="/?view=catalog">Explorar prendas</a>
        </div>
        {hero_image}
      </section>
      <section class="storefront-how-to" aria-labelledby="storefront-how-to-title">
        <h2 id="storefront-how-to-title">¿Qué es “Tu Calce” y cómo se usa?</h2>
        <p class="storefront-how-to-intro">
          Tu Calce es una guía personal: usa una foto para orientar tu paleta de color
          y tus medidas corporales para estimar tallas y cómo podrían quedarte las prendas.
          Sus recomendaciones son referenciales.
        </p>
        <ol class="storefront-how-to-steps">
          <li><span class="storefront-how-to-number" aria-hidden="true">01</span>
            <div><h3>Abre Tu Calce</h3>
              <p>Entra desde el menú principal e inicia sesión si te lo solicita.</p></div>
          </li>
          <li><span class="storefront-how-to-number" aria-hidden="true">02</span>
            <div><h3>Sube o toma una foto</h3>
              <p>Elige una imagen con buena luz para recibir una orientación de color.</p></div>
          </li>
          <li><span class="storefront-how-to-number" aria-hidden="true">03</span>
            <div><h3>Registra tus medidas</h3>
              <p>Anota tus medidas en centímetros; cintura y cadera ayudan a estimar el calce.</p></div>
          </li>
          <li><span class="storefront-how-to-number" aria-hidden="true">04</span>
            <div><h3>Revisa tu resumen</h3>
              <p>Consulta tu paleta sugerida y las tallas estimadas según las medidas ingresadas.</p></div>
          </li>
          <li><span class="storefront-how-to-number" aria-hidden="true">05</span>
            <div><h3>Explora y prueba</h3>
              <p>Compara prendas en el Catálogo y selecciona las que quieras probar.</p></div>
          </li>
        </ol>
        <div class="storefront-how-to-action">
          <a class="matices-button matices-button-primary" href="/?view=home">Tu Calce</a>
        </div>
      </section>
      <section class="storefront-promise" aria-labelledby="storefront-promise-title">
        <h2 id="storefront-promise-title">Una experiencia para elegir a tu manera</h2>
        <ul>{promise_items}</ul>
      </section>
      <section class="storefront-section" aria-labelledby="storefront-categories-title">
        <div class="storefront-section-heading">
          <div><span class="eyebrow">Explora por estilo</span>
            <h2 id="storefront-categories-title">Encuentra tu próxima prenda</h2></div>
          <a href="/?view=catalog">Ver todo el catálogo <span aria-hidden="true">→</span></a>
        </div>
        <div class="storefront-categories">{categories}</div>
      </section>
      <section class="storefront-section" aria-labelledby="storefront-featured-title">
        <div class="storefront-section-heading">
          <div><span class="eyebrow">Selección Calce</span>
            <h2 id="storefront-featured-title">Productos destacados</h2></div>
          <a href="/?view=catalog">Descubrir más <span aria-hidden="true">→</span></a>
        </div>
        <div class="storefront-products">{featured}</div>
      </section>
      <section class="storefront-section storefront-outfit-section"
        aria-labelledby="storefront-outfits-title">
        <div class="storefront-section-heading">
          <div><span class="eyebrow">Ideas para combinar</span>
            <h2 id="storefront-outfits-title">Recomendaciones de conjuntos</h2></div>
          <a href="/?view=catalog">Explorar catálogo <span aria-hidden="true">→</span></a>
        </div>
        <p class="storefront-outfit-note">
          Combinaciones orientativas creadas con prendas disponibles en el catálogo.
          Se basan en el tipo de prenda, no en colores o estilos; revisa las fotos,
          el precio y la disponibilidad en cada tienda.
        </p>
        <div class="storefront-outfits">{outfit_recommendations}</div>
      </section>
      <section class="storefront-story" aria-labelledby="storefront-story-title">
        <img src="/assets/calce-isotipo.png" alt="" loading="lazy">
        <div><span class="eyebrow">Nuestra forma de verlo</span>
          <h2 id="storefront-story-title">La moda empieza por sentirte bien con lo que eliges.</h2>
          <p>Reunimos inspiración, prendas y orientación de calce en un solo lugar. Compara opciones con tus medidas y preferencias para tomar decisiones más informadas. Las recomendaciones son referenciales y no reemplazan las medidas verificadas de cada producto.</p>
          <a class="storefront-story-link" href="/?view=home">Conoce tu calce <span aria-hidden="true">→</span></a>
        </div>
      </section>
    </div>"""


def _fit_information_content() -> str:
    preference_labels = {
        "adjusted": "Ajustado",
        "regular": "Regular",
        "loose": "Holgado",
    }
    preference_rows = "".join(
        f"<tr><th scope=\"row\">{preference_labels[key]}</th>"
        f"<td>{minimum:g} a {maximum:g} cm</td><td>{target:g} cm</td></tr>"
        for key, (minimum, maximum, target) in PREFERENCIAS_CALCE.items()
    )
    size_rows = "".join(
        f"<tr><th scope=\"row\">{escape(talla.etiqueta)}</th>"
        f"<td>{escape(talla.europea or '—')}</td>"
        f"<td>{escape(talla.estadounidense or '—')}</td>"
        f"<td>{escape(talla.busto)}</td>"
        f"<td>{escape(talla.cintura)}</td>"
        f"<td>{escape(talla.cadera)}</td></tr>"
        for talla in STANDARD_SIZES
    )
    variables = "".join(
        f"""<article class="variable">
          <div class="variable-top"><strong>{escape(name)}</strong>
            <span class="impact {escape(impact.lower().replace(' ', '-'))}">{escape(impact)}</span></div>
          <span class="variable-category">{escape(category)}</span>
          <p>{escape(description)}</p>
        </article>"""
        for category, name, description, impact in sorted(
            VARIABLES,
            key=lambda variable: IMPACT_PRIORITY.get(
                variable[3], len(IMPACT_PRIORITY)
            ),
        )
    )
    return f"""<div class="fit-info-page">
      <div class="fit-info-hero">
        <span class="eyebrow">Calce · metodología</span>
        <h1 class="page-title" id="fit-info-title">Cómo comparamos las prendas</h1>
        <p>Conoce las medidas, rangos y criterios que usa Calce para ordenar las referencias. El resultado orienta tu elección y no garantiza el calce real.</p>
      </div>
      <section class="fit-info-overview" aria-label="Resumen del cálculo">
        <article><span>01</span><h2>Cintura y cadera</h2>
          <p>Son las medidas corporales que se comparan para calcular el ajuste. El busto se considera al estimar tallas.</p></article>
        <article><span>02</span><h2>Holgura</h2>
          <p>Se calcula restando la medida corporal a la medida de la prenda. Un valor positivo indica espacio; uno negativo, que la prenda mide menos.</p></article>
        <article><span>03</span><h2>Menor puntaje</h2>
          <p>Entre referencias comparables, un puntaje menor aparece primero. Con medidas incompletas, el diagnóstico es parcial.</p></article>
      </section>
      <section class="fit-info-panel" aria-labelledby="standard-size-table-title">
        <h2 id="standard-size-table-title">Tabla estándar de tallas</h2>
        <p>Rangos orientativos en centímetros. Las equivalencias pueden variar entre marcas.</p>
        <p class="fit-info-table-hint">Desliza la tabla horizontalmente para ver todas las medidas.</p>
        <div class="table-scroll" role="region" tabindex="0"
          aria-label="Tabla de tallas; desplaza horizontalmente para ver todas las columnas">
          <table class="fit-info-table standard-size-table">
          <thead><tr><th scope="col">Talla alfa</th><th scope="col">Talla EU</th>
            <th scope="col">Talla EE.UU.</th><th scope="col">Busto / pecho (cm)</th>
            <th scope="col">Cintura (cm)</th><th scope="col">Cadera (cm)</th></tr></thead>
          <tbody>{size_rows}</tbody>
        </table></div>
      </section>
      <section class="fit-info-panel">
        <h2>Rangos orientativos de holgura</h2>
        <div class="table-scroll"><table class="fit-info-table">
          <thead><tr><th>Preferencia</th><th>Rango esperado</th><th>Objetivo</th></tr></thead>
          <tbody>{preference_rows}</tbody>
        </table></div>
      </section>
      <section class="fit-info-panel">
        <h2>Qué forma el puntaje</h2>
        <p class="fit-info-formula">Puntaje = 2 × desviación media + 0,2 × distancia media al objetivo</p>
        <ul><li>La desviación mide los centímetros fuera del rango elegido; dentro del rango vale 0.</li>
          <li>La distancia al objetivo es la diferencia absoluta entre holgura y objetivo.</li>
          <li>Desde 8% de elasticidad, el mínimo de holgura efectivo no puede ser inferior a −1 cm.</li>
          <li>La tolerancia propia de cada referencia afecta el diagnóstico, no el puntaje.</li></ul>
        <h2>Cómo interpretar el diagnóstico</h2>
        <p>“Podría quedarte bien” indica que las medidas están dentro del rango. Los estados de límite consideran la tolerancia de la referencia; si falta cintura o cadera, la revisión será parcial.</p>
      </section>
      <section class="fit-info-panel fit-info-recommendation-factors"
        aria-labelledby="recommendation-factors-title">
        <h2 id="recommendation-factors-title">Detrás de cada recomendación</h2>
        <div class="variable-grid">{variables}</div>
      </section>
    </div>"""


def renderizar_pagina(query: Dict[str, str]) -> str:
    marca = query.get("brand", "Zara")
    categoria = query.get("category", "")
    grupo_categoria = query.get("category_group", "")
    wizard_step = query.get("wizard_step", "1")
    if wizard_step not in {"1", "2", "3"}:
        wizard_step = "1"
    if categoria not in CATALOG.categorias():
        categoria = ""
    if grupo_categoria not in CATEGORY_GROUPS:
        grupo_categoria = ""
    preferencia = query.get("preference", "regular")
    perfil = PerfilMedidas.desde_formulario(
        {
            "bust": query.get("bust"),
            "waist": query.get("waist"),
            "hip": query.get("hip"),
        }
    )
    requested_view = query.get("view")
    active_view = (
        requested_view
        if requested_view in {
            "storefront", "home", "catalog", "cart", "checkout", "account", "try-on",
            "profile", "info", "favorites"
        }
        else "home" if "wizard_step" in query else "storefront"
    )
    categorias_permitidas = (
        CATALOG.categorias()
        if not grupo_categoria and not categoria
        else CATEGORY_GROUPS.get(
            grupo_categoria,
            (categoria,) if categoria else CATALOG.categorias(),
        )
    )
    prendas = tuple(
        prenda
        for prenda in CATALOG.filtrar(
            marca=marca if marca in CATALOG.marcas() else ""
        )
        if categorias_permitidas is None or prenda.categoria in categorias_permitidas
    )
    hay_filtro = (
        ("brand" in query and marca in CATALOG.marcas())
        or (
            "category" in query
            and categoria in CATALOG.categorias())
        or ("category_group" in query and grupo_categoria in CATEGORY_GROUPS)
    )
    hay_medida = any(
        valor is not None for valor in perfil.como_diccionario().values()
    )
    puede_recomendar = hay_medida or hay_filtro
    recomendaciones = sorted(
        (
            (prenda, CALCULATOR.calcular(prenda, perfil, preferencia))
            for prenda in prendas
        ),
        key=lambda elemento: elemento[1].puntuacion,
    )
    catalog_query = {"view": "catalog", "preference": preferencia}
    for measurement in ("bust", "waist", "hip"):
        if query.get(measurement):
            catalog_query[measurement] = query[measurement]
    catalog_url = f"/?{urlencode(catalog_query)}"
    storefront_tab_query = dict(query)
    storefront_tab_query["view"] = "storefront"
    storefront_tab_url = "/?" + urlencode(storefront_tab_query)
    home_tab_query = dict(query)
    home_tab_query["view"] = "home"
    for measurement in ("bust", "waist", "hip", "wizard_step"):
        home_tab_query.pop(measurement, None)
    home_tab_url = "/?" + urlencode(home_tab_query)
    catalog_tab_query = dict(query)
    catalog_tab_query["view"] = "catalog"
    catalog_tab_query.setdefault("preference", preferencia)
    catalog_tab_url = f"/?{urlencode(catalog_tab_query)}"
    try_on_tab_query = dict(query)
    try_on_tab_query["view"] = "try-on"
    try_on_tab_url = f"/?{urlencode(try_on_tab_query)}"
    info_tab_query = dict(query)
    info_tab_query["view"] = "info"
    info_tab_url = "/?" + urlencode(info_tab_query)
    cart_tab_query = dict(query)
    cart_tab_query["view"] = "cart"
    cart_tab_url = "/?" + urlencode(cart_tab_query)
    favorites_tab_query = dict(query)
    favorites_tab_query["view"] = "favorites"
    favorites_tab_url = "/?" + urlencode(favorites_tab_query)
    hide_android_app_download = (
        query.get("source") == "android-app" or not ANDROID_APK_PATH.is_file()
    )
    returnable_views = {
        "storefront", "home", "catalog", "cart", "checkout", "try-on",
        "profile", "info", "favorites",
    }
    return_view = (
        query.get("return_view", "storefront")
        if active_view == "account"
        else active_view
    )
    if return_view not in returnable_views:
        return_view = "storefront"
    requested_return_to = query.get("return_to", "")
    parsed_return_to = urlparse(requested_return_to)
    parsed_return_view = parse_qs(parsed_return_to.query).get("view", [""])[0]
    if (
        requested_return_to
        and not parsed_return_to.scheme
        and not parsed_return_to.netloc
        and parsed_return_to.path in {"", "/"}
        and parsed_return_view in returnable_views
    ):
        return_to = requested_return_to
        return_view = parsed_return_view
    else:
        return_query = {"view": return_view}
        return_query.update(
            (key, value)
            for key, value in query.items()
            if key not in {
                "view", "auth_mode", "return_view", "return_to", "wizard_step"
            }
        )
        return_to = f"/?{urlencode(return_query)}"
    auth_base_query = {
        "view": "account",
        "wizard_step": "2",
        "return_view": return_view,
        "return_to": return_to,
    }
    auth_base_query["auth_mode"] = "sign-in"
    sign_in_url = f"/?{urlencode(auth_base_query)}"
    auth_base_query["auth_mode"] = "sign-up"
    sign_up_url = f"/?{urlencode(auth_base_query)}"
    garment_catalog = _garment_catalog(
        perfil, preferencia, visible=True, query=query
    )
    personal_recommendations = _personal_recommendations(
        perfil,
        preferencia,
        catalog_url,
    )
    alternative_recommendations = _alternative_recommendations(
        perfil,
        preferencia,
        prendas,
        CATEGORY_GROUPS.get(grupo_categoria),
    )
    store_recommendations = _store_listing_recommendations(
        perfil,
        preferencia,
        CATEGORY_GROUPS.get(grupo_categoria)
        or ((categoria,) if categoria else None),
    )
    storefront_content = _storefront_content(perfil, preferencia)
    cart_recommendations = _outfit_recommendations(
        perfil,
        preferencia,
        limit=12,
        show_outfit_labels=False,
        show_fit_details=True,
    )
    virtual_try_on_panel = _virtual_try_on_panel()
    fit_information_content = _fit_information_content()
    results_heading = (
        '<div class="results-head">'
        '<div><h2>Tus mejores opciones</h2>'
        '<p class="sub">Holgura positiva = la prenda mide más que tu cuerpo.</p></div>'
        f'<span class="count">{len(prendas)} '
        f'{"referencia" if len(prendas) == 1 else "referencias"}</span>'
        '</div>'
        if hay_filtro
        else ""
    )
    if not puede_recomendar:
        results_panel_content = ""
    elif recomendaciones:
        slides = "".join(
            _render_product(prenda, resultado, indice, preferencia)
            for indice, (prenda, resultado) in enumerate(recomendaciones)
        )
        controls = (
            '<div class="carousel-controls" data-carousel-controls>'
            '<button class="carousel-arrow" type="button" data-previous '
            'aria-label="Ver recomendación anterior" disabled>←</button>'
            '<span class="carousel-position" data-carousel-position '
            'aria-live="polite">Recomendado · 1 de '
            f'{len(recomendaciones)}</span>'
            '<button class="carousel-arrow" type="button" data-next '
            'aria-label="Ver recomendación siguiente"'
            f'{" disabled" if len(recomendaciones) == 1 else ""}>→</button>'
            "</div>"
        )
        html_resultados = (
            '<div class="recommendation-carousel" data-carousel>'
            '<div class="carousel-tabs">'
            '<button class="carousel-tab active" type="button" data-recommended '
            'aria-pressed="true">★ Recomendado</button>'
            '<span class="carousel-hint">Usa las flechas para ver otras opciones</span>'
            "</div>"
            f'<div class="carousel-slides">{slides}</div>{controls}</div>'
        )
        results_panel_content = (
            '<div class="results-content" aria-live="polite">'
            f"{personal_recommendations}{results_heading}{html_resultados}</div>"
        )
    else:
        html_resultados = (
            '<div class="empty">No encontramos referencias con esos filtros. '
            "Prueba con otra marca o tipo de prenda.</div>"
        )
        results_panel_content = (
            '<div class="results-content" aria-live="polite">'
            f"{personal_recommendations}{results_heading}{html_resultados}</div>"
        )
    template = (WEB_DIRECTORY / "index.html").read_text(encoding="utf-8")
    return template.format(
        supabase_url=escape(SUPABASE_URL, quote=True),
        supabase_publishable_key=escape(SUPABASE_PUBLISHABLE_KEY, quote=True),
        supabase_captcha_site_key=escape(SUPABASE_CAPTCHA_SITE_KEY, quote=True),
        measurement_fields=_measurement_fields(
            {} if active_view == "home" else query
        ),
        wizard_step=wizard_step,
        results_panel_content=results_panel_content,
        alternative_recommendations=alternative_recommendations,
        store_recommendations=store_recommendations,
        garment_catalog=garment_catalog,
        storefront_content=storefront_content,
        cart_recommendations=cart_recommendations,
        fit_information_content=fit_information_content,
        size_ranges=_size_ranges(),
        virtual_try_on_panel=virtual_try_on_panel,
        storefront_url=escape(storefront_tab_url, quote=True),
        home_tab_url=escape(home_tab_url, quote=True),
        catalog_tab_url=escape(catalog_tab_url, quote=True),
        cart_tab_url=escape(cart_tab_url, quote=True),
        favorites_tab_url=escape(favorites_tab_url, quote=True),
        try_on_tab_url=escape(try_on_tab_url, quote=True),
        info_tab_url=escape(info_tab_url, quote=True),
        sign_in_url=escape(sign_in_url, quote=True),
        sign_up_url=escape(sign_up_url, quote=True),
        storefront_link_current=(
            ' aria-current="page"' if active_view == "storefront" else ""
        ),
        home_link_current=' aria-current="page"' if active_view == "home" else "",
        catalog_link_current=' aria-current="page"' if active_view == "catalog" else "",
        try_on_link_current=' aria-current="page"' if active_view == "try-on" else "",
        info_link_current=' aria-current="page"' if active_view == "info" else "",
        profile_link_current=(
            ' aria-current="page"' if active_view == "profile" else ""
        ),
        cart_link_current=' aria-current="page"' if active_view == "cart" else "",
        favorites_link_current=(
            'aria-current="page"' if active_view == "favorites" else ""
        ),
        sign_in_link_current=(
            ' aria-current="page"'
            if active_view == "account" and query.get("auth_mode") != "sign-up"
            else ""
        ),
        sign_up_link_current=(
            ' aria-current="page"'
            if active_view == "account" and query.get("auth_mode") == "sign-up"
            else ""
        ),
        nav_account_links_hidden=(
            ' hidden' if active_view == "account" else ""
        ),
        home_panel_hidden=(
            ' hidden' if active_view != "account" else ""
        ),
        home_panel_class=(
            "is-account-view" if active_view == "account" else ""
        ),
        account_view_class=(
            " is-account-view" if active_view == "account" else ""
        ),
        wizard_form_hidden=' hidden' if active_view == "account" else "",
        account_panel_hidden=' hidden' if active_view != "account" else "",
        storefront_panel_hidden=(
            ' hidden' if active_view != "storefront" else ""
        ),
        info_panel_hidden=' hidden' if active_view != "info" else "",
        catalog_panel_hidden=' hidden' if active_view != "catalog" else "",
        try_on_panel_hidden=' hidden',
        profile_panel_hidden=' hidden',
        cart_panel_hidden=' hidden' if active_view != "cart" else "",
        checkout_panel_hidden=' hidden' if active_view != "checkout" else "",
        favorites_panel_hidden=(
            ' hidden' if active_view != "favorites" else ""
        ),
        android_app_download_hidden=(
            'hidden' if hide_android_app_download else ""
        ),
    )


class MedidasRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/healthz":
            self._send_content("ok", "text/plain; charset=utf-8")
            return
        if parsed.path == "/api/vton-products":
            query = parse_qs(parsed.query, keep_blank_values=True)
            self._send_json(
                _virtual_try_on_products(
                    query.get("search", [""])[-1],
                    tuple(query.get("product_url", [])[:24]),
                )
            )
            return
        if parsed.path == "/api/catalog":
            query = {
                key: values[-1]
                for key, values in parse_qs(
                    parsed.query, keep_blank_values=True
                ).items()
            }
            data = _catalog_page_data(query)
            self._send_content(
                json.dumps(data, ensure_ascii=False),
                "application/json; charset=utf-8",
            )
            return
        if parsed.path == "/":
            query = {
                key: values[-1]
                for key, values in parse_qs(
                    parsed.query, keep_blank_values=True
                ).items()
            }
            self._send_content(renderizar_pagina(query), "text/html; charset=utf-8")
            return
        if parsed.path == "/styles.css":
            self._send_static_file(
                WEB_DIRECTORY / "styles.css",
                "text/css; charset=utf-8",
                cache_control="public, max-age=31536000, immutable",
            )
            return
        if parsed.path == "/app.js":
            self._send_static_file(
                WEB_DIRECTORY / "app.js",
                "text/javascript; charset=utf-8",
                cache_control="public, max-age=31536000, immutable",
            )
            return
        if parsed.path == "/connectivity.js":
            self._send_static_file(
                WEB_DIRECTORY / "connectivity.js",
                "text/javascript; charset=utf-8",
                cache_control="public, max-age=31536000, immutable",
            )
            return
        if parsed.path == "/manifest.webmanifest":
            self._send_static_file(
                WEB_DIRECTORY / "manifest.webmanifest",
                "application/manifest+json; charset=utf-8",
                cache_control="no-cache",
            )
            return
        if parsed.path == "/sw.js":
            self._send_static_file(
                WEB_DIRECTORY / "sw.js",
                "text/javascript; charset=utf-8",
                cache_control="no-cache",
            )
            return
        if parsed.path == "/offline.html":
            self._send_static_file(
                WEB_DIRECTORY / "offline.html",
                "text/html; charset=utf-8",
                cache_control="no-cache",
            )
            return
        if parsed.path == "/.well-known/assetlinks.json":
            self._send_static_file(
                ASSET_LINKS_PATH,
                "application/json; charset=utf-8",
                cache_control="public, max-age=300",
            )
            return
        if parsed.path == "/downloads/CalceWardrobe.apk":
            self._send_static_file(
                ANDROID_APK_PATH,
                "application/vnd.android.package-archive",
                cache_control="no-cache",
            )
            return
        if parsed.path.startswith("/assets/"):
            asset = (WEB_DIRECTORY / parsed.path.lstrip("/")).resolve()
            if WEB_DIRECTORY.resolve() not in asset.parents:
                self.send_error(404, "Recurso no encontrado")
                return
            content_type = guess_type(str(asset))[0] or "application/octet-stream"
            self._send_static_file(asset, content_type)
            return
        self.send_error(404, "Página no encontrada")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/private-image":
            self._post_private_image()
            return
        if path != "/api/try-on":
            self.send_error(404, "Página no encontrada")
            return
        self._post_virtual_try_on()

    def _post_private_image(self) -> None:
        authorization = self.headers.get("Authorization", "")
        scheme, separator, access_token = authorization.partition(" ")
        if (
            scheme.casefold() != "bearer"
            or not separator
            or not access_token
            or len(access_token) > 8192
        ):
            self._send_json({"error": "Inicia sesión para guardar la imagen."}, 401)
            return
        if not SUPABASE_URL or not SUPABASE_PUBLISHABLE_KEY:
            self._send_json(
                {"error": "La verificación de sesión no está configurada."},
                503,
            )
            return
        try:
            user = _supabase_user_for_token(access_token)
        except HTTPError as error:
            status = 401 if error.code in {401, 403} else 502
            message = (
                "Tu sesión de Supabase no es válida."
                if status == 401
                else "No se pudo verificar la sesión de Supabase."
            )
            self._send_json({"error": message}, status)
            return
        except (
            URLError,
            TimeoutError,
            OSError,
            IncompleteRead,
            UnicodeDecodeError,
            json.JSONDecodeError,
        ):
            self._send_json(
                {"error": "No se pudo verificar la sesión de Supabase."},
                502,
            )
            return
        user_id = user.get("id") if isinstance(user, dict) else None
        if not isinstance(user_id, str) or not user_id:
            self._send_json({"error": "La sesión no contiene una cuenta válida."}, 401)
            return

        if not SUPABASE_SERVICE_ROLE_KEY:
            self._send_json(
                {"error": "El almacenamiento privado no está configurado en el servidor."},
                503,
            )
            return
        path = self.headers.get("X-Storage-Path", "")
        if (
            len(path) > 400
            or not _private_image_path_belongs_to_user(path, user_id)
        ):
            self._send_json({"error": "La ruta de la imagen no es válida."}, 403)
            return
        upsert_value = self.headers.get("X-Storage-Upsert", "false").lower()
        if upsert_value not in {"true", "false"}:
            self._send_json({"error": "La opción de reemplazo no es válida."}, 400)
            return
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json({"error": "El tamaño de la imagen no es válido."}, 400)
            return
        if content_length <= 0:
            self._send_json({"error": "Selecciona una imagen."}, 400)
            return
        if content_length > MAX_PRIVATE_IMAGE_BYTES:
            self._send_json({"error": "La imagen supera el límite de 10 MB."}, 413)
            return
        image_bytes = self.rfile.read(content_length)
        if len(image_bytes) != content_length:
            self._send_json({"error": "La imagen llegó incompleta."}, 400)
            return
        try:
            _scan_private_image_with_clamav(image_bytes)
            normalized_image = _canonicalize_private_image(image_bytes)
        except ValueError as error:
            self._send_json({"error": str(error)}, 422)
            return
        except (OSError, RuntimeError, TimeoutError) as error:
            self.log_error("Private image inspection unavailable: %s", type(error).__name__)
            self._send_json(
                {"error": "No se pudo completar la revisión de seguridad de la imagen."},
                503,
            )
            return

        object_url = (
            f"{SUPABASE_URL}/storage/v1/object/"
            f"{quote(PRIVATE_IMAGE_BUCKET, safe='')}/{quote(path, safe='/')}"
        )
        storage_headers = {
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": "image/jpeg",
            "Cache-Control": "3600",
            "x-upsert": upsert_value,
        }
        if not SUPABASE_SERVICE_ROLE_KEY.startswith("sb_secret_"):
            storage_headers["Authorization"] = (
                f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"
            )
        request = Request(
            object_url,
            data=normalized_image,
            headers=storage_headers,
            method="POST",
        )
        try:
            with urlopen(request):
                pass
        except HTTPError as error:
            self.log_error("Private image storage rejected upload: HTTP %s", error.code)
            self._send_json(
                {"error": "Supabase no pudo guardar la imagen privada."},
                502,
            )
            return
        except (URLError, TimeoutError, OSError) as error:
            self.log_error("Private image storage unavailable: %s", type(error).__name__)
            self._send_json(
                {"error": "No se pudo guardar la imagen en Supabase Storage."},
                502,
            )
            return
        self._send_json({"path": path, "content_type": "image/jpeg"})

    def _post_virtual_try_on(self) -> None:
        authorization = self.headers.get("Authorization", "")
        scheme, separator, access_token = authorization.partition(" ")
        if (
            scheme.casefold() != "bearer"
            or not separator
            or not access_token
            or len(access_token) > 8192
        ):
            self._send_json(
                {"error": "Inicia sesión para usar el Probador."}, 401
            )
            return
        if not SUPABASE_URL or not SUPABASE_PUBLISHABLE_KEY:
            self._send_json(
                {"error": "La verificación de sesión no está configurada."},
                503,
            )
            return
        try:
            user = _supabase_user_for_token(access_token)
        except HTTPError as error:
            status = 401 if error.code in {401, 403} else 502
            message = (
                "Tu sesión de Supabase no es válida."
                if status == 401
                else "No se pudo verificar la sesión de Supabase."
            )
            self._send_json({"error": message}, status)
            return
        except (
            URLError,
            TimeoutError,
            OSError,
            IncompleteRead,
            UnicodeDecodeError,
            json.JSONDecodeError,
        ) as error:
            self.log_error(
                "Supabase session verification failed (%s)",
                type(error).__name__,
            )
            self._send_json(
                {"error": "No se pudo verificar la sesión de Supabase."}, 502
            )
            return
        if not isinstance(user, dict) or not isinstance(user.get("id"), str):
            self._send_json(
                {"error": "Tu sesión de Supabase no es válida."}, 401
            )
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(
                {"error": "La solicitud no tiene un tamaño válido."}, 400
            )
            return
        if content_length <= 0:
            self._send_json({"error": "La solicitud está vacía."}, 400)
            return
        if content_length > MAX_VTON_REQUEST_BYTES:
            self._send_json(
                {"error": "La solicitud supera el límite permitido."}, 413
            )
            return

        try:
            payload = json.loads(
                self.rfile.read(content_length).decode("utf-8")
            )
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(
                {"error": "El cuerpo de la solicitud no es JSON válido."}, 400
            )
            return
        if not isinstance(payload, dict):
            self._send_json(
                {"error": "La solicitud no tiene el formato esperado."}, 400
            )
            return
        if "garments" in payload:
            self._post_custom_garment_pair_try_on(payload)
            return
        if "garment_image_base64" in payload:
            self._post_custom_garment_try_on(payload)
            return

        provider = payload.get("provider", "automatic")
        if provider not in (
            "automatic",
            "rapidapi",
            "datatobiz",
            "diffusion",
            "refiner",
            "vton4",
            "clothing_tryon",
        ):
            self._send_json(
                {"error": "Selecciona un proveedor de prueba válido."}, 400
            )
            return
        gender = payload.get("gender", "woman")
        if provider == "refiner" and gender not in ("woman", "man"):
            self._send_json(
                {"error": "Selecciona un género válido para Clothes Refiner."},
                400,
            )
            return
        person_image_base64 = payload.get("person_image_base64")
        product_urls = payload.get("product_urls")
        if product_urls is None:
            legacy_product_url = payload.get("product_url")
            product_urls = (
                [legacy_product_url]
                if isinstance(legacy_product_url, str)
                else None
            )
        if (
            not isinstance(person_image_base64, str)
            or not isinstance(product_urls, list)
            or not 1 <= len(product_urls) <= 2
            or any(not isinstance(product_url, str) for product_url in product_urls)
            or len(set(product_urls)) != len(product_urls)
        ):
            self._send_json(
                {"error": "Se requieren la foto y una o dos prendas distintas."},
                400,
            )
            return
        try:
            person_image = base64.b64decode(
                person_image_base64, validate=True
            )
        except (binascii.Error, ValueError):
            self._send_json(
                {"error": "La foto seleccionada no contiene Base64 válido."}, 400
            )
            return
        if not person_image:
            self._send_json(
                {"error": "Selecciona una foto."}, 400
            )
            return
        if len(person_image) > MAX_VTON_IMAGE_BYTES:
            self._send_json(
                {"error": "La foto supera el límite de 5 MB."}, 413
            )
            return
        try:
            person_image = _prepare_rapidapi_image(
                person_image,
                "La foto seleccionada",
            )
        except ValueError as error:
            self._send_json({"error": str(error)}, 400)
            return

        products = []
        for product_url in product_urls:
            product = CATALOG_PRODUCTS_BY_URL.get(product_url)
            if product is None:
                self._send_json(
                    {"error": "Una prenda seleccionada no está en el catálogo."},
                    404,
                )
                return
            products.append(product)
        selected_products = tuple(products)
        categories = tuple(
            _virtual_try_on_category(product)
            for product in selected_products
        )
        supported_single_categories = {"upper_body", "lower_body", "dresses"}
        if (
            len(selected_products) == 1
            and categories[0] not in supported_single_categories
        ):
            self._send_json(
                {"error": "El Probador solo admite prendas superiores, inferiores o vestidos."},
                400,
            )
            return
        if len(selected_products) == 2 and set(categories) != {
            "upper_body",
            "lower_body",
        }:
            self._send_json(
                {"error": "Para combinar prendas, selecciona una superior y una inferior."},
                400,
            )
            return
        if provider == "datatobiz" and not _supports_datatobiz_fallback(
            selected_products
        ):
            self._send_json(
                {"error": "DataToBiz solo admite una prenda superior individual."},
                400,
            )
            return
        if provider == "rapidapi" and not RAPIDAPI_KEY:
            self._send_json(
                {"error": "Configura RAPIDAPI_KEY para usar Try on Clothes Pro."},
                503,
            )
            return
        if provider == "datatobiz" and not DATATOBIZ_RAPIDAPI_KEY:
            self._send_json(
                {
                    "error": (
                        "Configura DATATOBIZ_RAPIDAPI_KEY para usar "
                        "DataToBiz de forma independiente."
                    )
                },
                503,
            )
            return
        if provider == "diffusion" and len(selected_products) != 1:
            self._send_json(
                {"error": "Try-On Diffusion admite una sola prenda por solicitud."},
                400,
            )
            return
        if provider == "vton4" and len(selected_products) != 1:
            self._send_json(
                {"error": "Virtual Try On 4 admite una sola prenda por solicitud."},
                400,
            )
            return
        if provider == "clothing_tryon" and len(selected_products) != 1:
            self._send_json(
                {"error": "Clothing Try-On API admite una sola prenda por solicitud."},
                400,
            )
            return
        if provider == "clothing_tryon" and not RAPIDAPI_CLOTHING_TRYON_KEY:
            self._send_json(
                {"error": "Configura RAPIDAPI_CLOTHING_TRYON_KEY o RAPIDAPI_KEY para Clothing Try-On API."},
                503,
            )
            return
        if provider == "vton4" and not RAPIDAPI_VTON4_KEY:
            self._send_json(
                {"error": "Configura RAPIDAPI_VTON4_KEY o RAPIDAPI_KEY para Virtual Try On 4."},
                503,
            )
            return
        if provider == "diffusion" and not RAPIDAPI_DIFFUSION_KEY:
            self._send_json(
                {"error": "Configura una clave RapidAPI para Try-On Diffusion."},
                503,
            )
            return
        if provider == "refiner" and (
            not RAPIDAPI_KEY or not RAPIDAPI_REFINER_KEY
        ):
            self._send_json(
                {
                    "error": (
                        "Try on Clothes Refiner requiere RAPIDAPI_KEY para "
                        "generar la imagen preliminar y RAPIDAPI_REFINER_KEY "
                        "para refinarla."
                    )
                },
                503,
            )
            return
        automatic_providers = _available_automatic_try_on_providers(
            selected_products
        )
        if provider == "automatic" and not automatic_providers:
            message = (
                "No hay proveedores configurados que sean compatibles con "
                "esta selección."
            )
            if (
                DATATOBIZ_RAPIDAPI_KEY
                and not _supports_datatobiz_fallback(selected_products)
            ):
                message += (
                    " DataToBiz solo admite una prenda superior individual."
                )
            message += (
                " Configura las claves de API de los proveedores compatibles "
                "en el servidor."
            )
            self._send_json({"error": message}, 503)
            return

        if provider == "automatic":
            fallback_limit = (
                " Automático intenta en orden los proveedores configurados "
                "y compatibles."
            )
            if (
                DATATOBIZ_RAPIDAPI_KEY
                and not _supports_datatobiz_fallback(selected_products)
            ):
                fallback_limit += (
                    " DataToBiz solo admite una prenda superior individual; "
                    "no admite prendas inferiores, vestidos ni combinaciones."
                )
        elif provider == "rapidapi":
            fallback_limit = (
                " Modo directo seleccionado; no se intenta DataToBiz."
            )
        elif provider == "diffusion":
            fallback_limit = (
                " Modo directo seleccionado; no se intenta otra API."
            )
        elif provider == "vton4":
            fallback_limit = (
                " Modo directo seleccionado; no se intenta otra API."
            )
        elif provider == "clothing_tryon":
            fallback_limit = (
                " Modo directo seleccionado; no se intenta otra API."
            )
        elif provider == "refiner":
            fallback_limit = (
                " Refiner usa Try on Clothes Pro para generar la imagen "
                "preliminar antes de refinarla."
            )
        else:
            fallback_limit = ""
        try:
            if provider == "datatobiz":
                result = _datatobiz_try_on_with_fallback(
                    person_image,
                    selected_products[0],
                )
                result.setdefault("detail", "Resultado Probador (DataToBiz)")
            elif provider == "rapidapi":
                result = _rapidapi_try_on(person_image, selected_products)
                result["detail"] = "Resultado Probador (Try on Clothes Pro)"
            elif provider == "diffusion":
                result = _try_on_diffusion(person_image, selected_products[0])
                result["detail"] = "Resultado Probador (Try-On Diffusion)"
            elif provider == "vton4":
                result = _try_on_vton4(person_image, selected_products[0])
                result["detail"] = "Resultado Probador (Virtual Try On 4)"
            elif provider == "clothing_tryon":
                result = _try_on_clothing_api(person_image, selected_products[0])
                result["detail"] = "Resultado Probador (Clothing Try-On API)"
            elif provider == "refiner":
                garment_files = _prepare_rapidapi_garment_files(
                    person_image,
                    selected_products,
                )
                coarse_result = _rapidapi_try_on_with_garments(
                    person_image,
                    garment_files,
                )
                coarse_image_url = coarse_result.get("result_image_url")
                if not coarse_image_url:
                    raise ValueError(
                        "Try on Clothes Pro no devolvió la imagen preliminar "
                        "requerida por Refiner."
                    )
                result = _try_on_clothes_refiner_with_garments(
                    person_image,
                    coarse_image_url,
                    gender,
                    garment_files,
                )
                result["detail"] = "Resultado Probador (Try on Clothes Refiner)"
            else:
                result = _try_on_with_fallback(
                    person_image,
                    selected_products,
                    gender,
                )
        except TryOnProvidersError as error:
            self._send_json(
                {
                    "error": (
                        "Fallaron ambos proveedores de probador. "
                        f"{error.primary_name}: "
                        f"{_describe_try_on_provider_error(error.primary_error)}. "
                        f"{error.fallback_name}: "
                        f"{_describe_try_on_provider_error(error.fallback_error)}."
                    )
                },
                502,
            )
            return
        except TryOnAutomaticProvidersError as error:
            if (
                len(error.failures) == 1
                and isinstance(error.failures[0][1], HTTPError)
                and error.failures[0][1].code == 429
            ):
                provider_name, provider_error = error.failures[0]
                message = (
                    f"{provider_name} rechazó temporalmente la solicitud "
                    "(HTTP 429). Puede ser un límite por minuto/segundo o "
                    "del proveedor, aunque la cuota mensual no esté agotada."
                )
                detail = _rapidapi_http_error_detail(provider_error)
                if detail:
                    message += f" Detalle: {detail}"
                retry_after = (
                    provider_error.headers.get("Retry-After")
                    if provider_error.headers
                    else None
                )
                if retry_after:
                    message += f" Reintenta después de: {retry_after}."
                if (
                    DATATOBIZ_RAPIDAPI_KEY
                    and not _supports_datatobiz_fallback(selected_products)
                ):
                    message += (
                        " DataToBiz solo admite una prenda superior individual; "
                        "no admite prendas inferiores, vestidos ni combinaciones."
                    )
                self._send_json({"error": message}, 429)
                return
            failures = "; ".join(
                f"{provider_name}: {_describe_try_on_provider_error(provider_error)}"
                for provider_name, provider_error in error.failures
            )
            self._send_json(
                {
                    "error": (
                        "Fallaron todos los proveedores compatibles del modo "
                        f"Automático. {failures}"
                    )
                },
                502,
            )
            return
        except HTTPError as error:
            if error.code == 429:
                provider_name = (
                    {
                        "datatobiz": "DataToBiz",
                        "diffusion": "Try-On Diffusion",
                        "refiner": "Try on Clothes Refiner",
                        "vton4": "Virtual Try On 4",
                        "clothing_tryon": "Clothing Try-On API",
                    }.get(provider, "Try on Clothes Pro")
                )
                message = (
                    f"{provider_name} rechazó temporalmente la solicitud "
                    "(HTTP 429). "
                    "Puede ser un límite por minuto/segundo o del proveedor, "
                    "aunque la cuota mensual no esté agotada."
                )
                message += fallback_limit
                detail = _rapidapi_http_error_detail(error)
                if detail:
                    message += f" Detalle: {detail}"
                retry_after = (
                    error.headers.get("Retry-After")
                    if error.headers
                    else None
                )
                if retry_after:
                    message += f" Reintenta después de: {retry_after}."
                self._send_json(
                    {"error": message},
                    429,
                )
                return
            provider_name = (
                {
                    "datatobiz": "DataToBiz",
                    "diffusion": "Try-On Diffusion",
                    "refiner": "Try on Clothes Refiner",
                    "vton4": "Virtual Try On 4",
                    "clothing_tryon": "Clothing Try-On API",
                }.get(provider, "Try on Clothes Pro")
            )
            detail = _rapidapi_http_error_detail(error)
            self._send_json(
                {
                    "error": (
                        f"{provider_name} rechazó la solicitud "
                        f"(HTTP {error.code})."
                        f"{f' Detalle: {detail}' if detail else ''}"
                        f"{fallback_limit}"
                    )
                },
                502,
            )
            return
        except (URLError, TimeoutError, OSError, IncompleteRead) as error:
            self.log_error(
                "RapidAPI try-on request failed (%s)",
                type(error).__name__,
            )
            provider_name = (
                {
                    "datatobiz": "DataToBiz",
                    "diffusion": "Try-On Diffusion",
                    "refiner": "Try on Clothes Refiner",
                    "vton4": "Virtual Try On 4",
                    "clothing_tryon": "Clothing Try-On API",
                }.get(provider, "Try on Clothes Pro")
            )
            self._send_json(
                {
                    "error": (
                        "No se pudo descargar las imágenes o completar la "
                        f"solicitud con {provider_name}.{fallback_limit}"
                    )
                },
                502,
            )
            return
        except ValueError as error:
            self._send_json(
                {"error": f"{error}{fallback_limit}"},
                502,
            )
            return
        self._send_json(
            {
                "status": "success",
                "detail": "Resultado Probador",
                **result,
            }
        )

    def _post_custom_garment_pair_try_on(
        self,
        payload: Dict[str, object],
    ) -> None:
        person_image_base64 = payload.get("person_image_base64")
        selected_garments = payload.get("garments")
        provider = payload.get("provider", "automatic")
        gender = payload.get("gender", "woman")
        if (
            not isinstance(person_image_base64, str)
            or not isinstance(selected_garments, list)
            or len(selected_garments) != 2
            or any(not isinstance(garment, dict) for garment in selected_garments)
        ):
            self._send_json(
                {
                    "error": (
                        "Se requieren una foto personal y una prenda superior "
                        "junto con una inferior."
                    )
                },
                400,
            )
            return
        garments_by_category = {}
        for garment in selected_garments:
            category = garment.get("category")
            image_base64 = garment.get("image_base64")
            if (
                not isinstance(category, str)
                or category not in {"upper_body", "lower_body"}
                or not isinstance(image_base64, str)
                or category in garments_by_category
            ):
                self._send_json(
                    {
                        "error": (
                            "Selecciona exactamente una prenda superior "
                            "y una inferior."
                        )
                    },
                    400,
                )
                return
            garments_by_category[category] = image_base64
        if set(garments_by_category) != {"upper_body", "lower_body"}:
            self._send_json(
                {
                    "error": (
                        "Selecciona exactamente una prenda superior "
                        "y una inferior."
                    )
                },
                400,
            )
            return
        if provider not in ("automatic", "rapidapi", "refiner"):
            self._send_json(
                {
                    "error": (
                        "Para combinar una prenda superior y una inferior, "
                        "selecciona Automático, Try on Clothes Pro o Clothes Refiner."
                    )
                },
                400,
            )
            return
        if provider == "refiner" and gender not in ("woman", "man"):
            self._send_json(
                {"error": "Selecciona un género válido para Clothes Refiner."},
                400,
            )
            return
        missing_key_errors = {
            "automatic": (
                not RAPIDAPI_KEY,
                (
                    "No hay proveedores configurados para combinar dos prendas. "
                    "Configura Try on Clothes Pro en el servidor."
                ),
            ),
            "rapidapi": (
                not RAPIDAPI_KEY,
                "Configura RAPIDAPI_KEY para usar Try on Clothes Pro.",
            ),
            "refiner": (
                not RAPIDAPI_KEY or not RAPIDAPI_REFINER_KEY,
                (
                    "Try on Clothes Refiner requiere RAPIDAPI_KEY "
                    "y RAPIDAPI_REFINER_KEY."
                ),
            ),
        }
        missing_key, missing_key_message = missing_key_errors[provider]
        if missing_key:
            self._send_json({"error": missing_key_message}, 503)
            return

        try:
            person_image = base64.b64decode(person_image_base64, validate=True)
            garment_images = {
                category: base64.b64decode(image_base64, validate=True)
                for category, image_base64 in garments_by_category.items()
            }
        except (binascii.Error, ValueError):
            self._send_json(
                {"error": "Una de las fotos seleccionadas no contiene Base64 válido."},
                400,
            )
            return
        if not person_image or any(not image for image in garment_images.values()):
            self._send_json({"error": "Selecciona las tres fotos."}, 400)
            return
        if len(person_image) > MAX_VTON_IMAGE_BYTES:
            self._send_json(
                {"error": "La foto personal supera el límite de 5 MB."},
                413,
            )
            return
        if any(len(image) > MAX_VTON_IMAGE_BYTES for image in garment_images.values()):
            self._send_json(
                {"error": "La foto de una prenda supera el límite de 5 MB."},
                413,
            )
            return
        try:
            person_image = _prepare_rapidapi_image(
                person_image,
                "La foto personal",
            )
            garment_images = {
                category: _prepare_rapidapi_image(image, f"La prenda {category}")
                for category, image in garment_images.items()
            }
            if provider == "automatic":
                result = _custom_garment_pair_try_on_automatically(
                    person_image,
                    garment_images,
                    gender,
                )
            else:
                result = _custom_garment_pair_try_on_with_provider(
                    person_image,
                    garment_images,
                    provider,
                    gender,
                )
        except TryOnAutomaticProvidersError as error:
            failures = "; ".join(
                f"{provider_name}: {_describe_try_on_provider_error(provider_error)}"
                for provider_name, provider_error in error.failures
            )
            self._send_json(
                {
                    "error": (
                        "Fallaron todos los proveedores compatibles del modo "
                        f"Automático. {failures}"
                    )
                },
                502,
            )
            return
        except (
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            IncompleteRead,
            ValueError,
        ) as error:
            self.log_error(
                "Custom garment pair try-on failed (%s)",
                type(error).__name__,
            )
            self._send_json(
                {
                    "error": (
                        "No se pudo probar la combinación. "
                        f"{_describe_try_on_provider_error(error)}"
                    )
                },
                502,
            )
            return
        self._send_json(
            {
                "status": "success",
                "detail": "Resultado Probador (Mis Prendas)",
                **result,
            }
        )

    def _post_custom_garment_try_on(self, payload: Dict[str, object]) -> None:
        person_image_base64 = payload.get("person_image_base64")
        garment_image_base64 = payload.get("garment_image_base64")
        category = payload.get("garment_category")
        provider = payload.get("provider", "automatic")
        gender = payload.get("gender", "woman")
        if (
            not isinstance(person_image_base64, str)
            or not isinstance(garment_image_base64, str)
            or category not in {"upper_body", "lower_body", "dresses"}
        ):
            self._send_json(
                {"error": "Se requieren una foto personal, una prenda y su tipo."},
                400,
            )
            return
        if provider not in (
            "automatic",
            "rapidapi",
            "datatobiz",
            "diffusion",
            "refiner",
            "vton4",
            "clothing_tryon",
        ):
            self._send_json({"error": "Selecciona un proveedor de prueba válido."}, 400)
            return
        if provider == "refiner" and gender not in ("woman", "man"):
            self._send_json(
                {"error": "Selecciona un género válido para Clothes Refiner."},
                400,
            )
            return
        if provider == "datatobiz" and category != "upper_body":
            self._send_json(
                {"error": "DataToBiz solo admite una prenda superior individual."},
                400,
            )
            return
        missing_key_errors = {
            "rapidapi": (
                not RAPIDAPI_KEY,
                "Configura RAPIDAPI_KEY para usar Try on Clothes Pro.",
            ),
            "datatobiz": (
                not DATATOBIZ_RAPIDAPI_KEY,
                "Configura DATATOBIZ_RAPIDAPI_KEY para usar DataToBiz.",
            ),
            "diffusion": (
                not RAPIDAPI_DIFFUSION_KEY,
                "Configura una clave RapidAPI para Try-On Diffusion.",
            ),
            "refiner": (
                not RAPIDAPI_KEY or not RAPIDAPI_REFINER_KEY,
                "Try on Clothes Refiner requiere RAPIDAPI_KEY y RAPIDAPI_REFINER_KEY.",
            ),
            "vton4": (
                not RAPIDAPI_VTON4_KEY,
                "Configura RAPIDAPI_VTON4_KEY o RAPIDAPI_KEY para Virtual Try On 4.",
            ),
            "clothing_tryon": (
                not RAPIDAPI_CLOTHING_TRYON_KEY,
                "Configura RAPIDAPI_CLOTHING_TRYON_KEY o RAPIDAPI_KEY para Clothing Try-On API.",
            ),
        }
        missing_key, missing_key_message = missing_key_errors.get(
            provider,
            (False, ""),
        )
        if missing_key:
            self._send_json({"error": missing_key_message}, 503)
            return
        available_providers = _available_custom_garment_providers(category)
        if provider == "automatic" and not available_providers:
            self._send_json(
                {
                    "error": (
                        "No hay proveedores configurados para probar prendas propias. "
                        "Configura las claves de API de un proveedor en el servidor."
                    )
                },
                503,
            )
            return
        try:
            person_image = base64.b64decode(person_image_base64, validate=True)
            garment_image = base64.b64decode(garment_image_base64, validate=True)
        except (binascii.Error, ValueError):
            self._send_json(
                {"error": "Una de las fotos seleccionadas no contiene Base64 válido."},
                400,
            )
            return
        if not person_image or not garment_image:
            self._send_json({"error": "Selecciona ambas fotos."}, 400)
            return
        if len(person_image) > MAX_VTON_IMAGE_BYTES:
            self._send_json(
                {"error": "La foto personal supera el límite de 5 MB."},
                413,
            )
            return
        if len(garment_image) > MAX_VTON_IMAGE_BYTES:
            self._send_json(
                {"error": "La foto de la prenda supera el límite de 5 MB."},
                413,
            )
            return
        try:
            person_image = _prepare_rapidapi_image(
                person_image,
                "La foto personal",
            )
            garment_image = _prepare_rapidapi_image(
                garment_image,
                "La foto de la prenda",
            )
            if provider == "automatic":
                result = _custom_garment_try_on_automatically(
                    person_image,
                    garment_image,
                    category,
                    gender,
                )
            else:
                result = _custom_garment_try_on_with_provider(
                    person_image,
                    garment_image,
                    category,
                    provider,
                    gender,
                )
        except TryOnAutomaticProvidersError as error:
            failures = "; ".join(
                f"{provider_name}: {_describe_try_on_provider_error(provider_error)}"
                for provider_name, provider_error in error.failures
            )
            self._send_json(
                {
                    "error": (
                        "Fallaron todos los proveedores compatibles del modo "
                        f"Automático. {failures}"
                    )
                },
                502,
            )
            return
        except TryOnProvidersError as error:
            self._send_json(
                {
                    "error": (
                        "Fallaron DataToBiz y Try on Clothes Pro. "
                        f"DataToBiz: {_describe_try_on_provider_error(error.primary_error)}. "
                        "Try on Clothes Pro: "
                        f"{_describe_try_on_provider_error(error.fallback_error)}."
                    )
                },
                502,
            )
            return
        except (
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            IncompleteRead,
            ValueError,
        ) as error:
            self.log_error(
                "Custom garment try-on failed (%s)",
                type(error).__name__,
            )
            self._send_json(
                {
                    "error": (
                        "No se pudo probar la prenda. "
                        f"{_describe_try_on_provider_error(error)}"
                    )
                },
                502,
            )
            return
        result["detail"] = "Resultado Probador (Mis Prendas)"
        self._send_json(
            {
                "status": "success",
                "detail": "Resultado Probador",
                **result,
            }
        )

    def _send_static_file(
        self,
        path: Path,
        content_type: str,
        cache_control: str = "public, max-age=3600",
    ) -> None:
        static_cache_key = None
        try:
            file_info = path.stat()
            if path.suffix.lower() in {".css", ".js"}:
                static_cache_key = (
                    str(path.resolve()),
                    file_info.st_mtime_ns,
                    file_info.st_size,
                )
                content = _cached_static_asset(*static_cache_key)
            else:
                content = path.read_bytes()
        except FileNotFoundError:
            self.send_error(404, "Recurso no encontrado")
            return
        except OSError as error:
            self.send_error(500, f"No se pudo leer el recurso: {error}")
            return
        self._send_content(
            content,
            content_type,
            cache_control=cache_control,
            static_cache_key=static_cache_key,
        )

    def _send_json(self, payload: Dict[str, object], status: int = 200) -> None:
        self._send_content(
            json.dumps(payload, ensure_ascii=False),
            "application/json; charset=utf-8",
            status=status,
        )

    def _send_content(
        self,
        content,
        content_type: str,
        cache_control: Optional[str] = None,
        status: int = 200,
        static_cache_key: Optional[Tuple[str, int, int]] = None,
    ) -> None:
        if isinstance(content, str):
            content = content.encode("utf-8")
        encoding_quality = {}
        for encoding in self.headers.get("Accept-Encoding", "").split(","):
            name, *parameters = encoding.strip().lower().split(";")
            if not name:
                continue
            quality = next(
                (
                    parameter.strip()[2:]
                    for parameter in parameters
                    if parameter.strip().startswith("q=")
                ),
                "1",
            )
            try:
                encoding_quality[name] = float(quality)
            except ValueError:
                encoding_quality[name] = 0
        accepts_gzip = encoding_quality.get(
            "gzip", encoding_quality.get("*", 0)
        ) > 0
        compressed = False
        media_type = content_type.partition(";")[0].strip().lower()
        compressible = (
            media_type.startswith("text/")
            or media_type in {
                "application/javascript",
                "application/json",
                "application/xml",
            }
            or media_type.endswith(("+json", "+xml"))
        )
        if accepts_gzip and compressible and len(content) >= 1024:
            compressed_content = (
                _cached_gzip_static_asset(*static_cache_key)
                if static_cache_key
                else gzip.compress(content, compresslevel=5, mtime=0)
            )
            if len(compressed_content) < len(content):
                content = compressed_content
                compressed = True
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header(
            "Permissions-Policy",
            "camera=(self), microphone=(), geolocation=()",
        )
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' https://cdn.jsdelivr.net "
            "https://hcaptcha.com https://*.hcaptcha.com; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com "
            "https://hcaptcha.com https://*.hcaptcha.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "img-src 'self' data: blob: https:; "
            "connect-src 'self' https:; "
            "frame-src 'self' https://hcaptcha.com https://*.hcaptcha.com; "
            "media-src 'self' blob:; "
            "object-src 'none'; base-uri 'self'; "
            "form-action 'self' https:; frame-ancestors 'none'",
        )
        if IS_RENDER:
            self.send_header(
                "Strict-Transport-Security",
                "max-age=31536000",
            )
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        if compressed:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args) -> None:
        print(f"{self.address_string()} - {format % args}")


def iniciar_servidor(
    host: Optional[str] = None,
    port: Optional[int] = None,
) -> None:
    host = host or os.environ.get("HOST", "0.0.0.0" if IS_RENDER else HOST)
    port = port or int(os.environ.get("PORT", str(PORT)))
    servidor = ThreadingHTTPServer((host, port), MedidasRequestHandler)
    url = f"http://{host}:{port}/"
    print(f"Medidas está disponible en {url}")
    if not IS_RENDER:
        try:
            _abrir_navegador(url)
        except (OSError, subprocess.CalledProcessError, webbrowser.Error) as error:
            print(f"No se pudo abrir Chrome automáticamente: {error}")
            print(f"Abre esta dirección manualmente: {url}")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
    finally:
        servidor.server_close()


def _abrir_navegador(url: str) -> None:
    if sys.platform == "darwin":
        subprocess.run(
            ["open", "-a", "Google Chrome", url],
            check=True,
            capture_output=True,
            text=True,
        )
        return

    if not webbrowser.open(url):
        raise webbrowser.Error("No se encontró un navegador disponible.")


if __name__ == "__main__":
    iniciar_servidor()
