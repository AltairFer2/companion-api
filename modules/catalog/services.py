"""API pública del módulo `catalog`.

Reglas de negocio de categorías, impuestos, productos y variantes. Los demás
módulos consultan el catálogo con las funciones de este archivo.
"""

import re
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from rest_framework.exceptions import ValidationError

from common import catalogs, imports, tenancy
from common.constants import STATUS_ACTIVE
from common.errors import DomainError, NotFoundError
from common.services import BaseService
from modules.catalog.models import (
    PRODUCT_TYPE_RECIPE,
    PRODUCT_TYPE_SERVICE,
    PRODUCT_TYPE_SIMPLE,
    PRODUCT_TYPE_WITH_VARIANTS,
    Brand,
    Category,
    Product,
    ProductTax,
    Tax,
    Variant,
)
from modules.org import services as org

# --- Errores --------------------------------------------------------------------


class CategoryCycleError(DomainError):
    default_code = "categoria_en_ciclo"
    default_detail = "Una categoría no puede quedar dentro de sí misma."


class CategoryInUseError(DomainError):
    default_code = "categoria_en_uso"
    default_detail = "La categoría tiene productos o subcategorías activos. Muévelos antes."


class TaxInUseError(DomainError):
    default_code = "impuesto_en_uso"
    default_detail = "Hay productos activos con ese impuesto. Quítaselo antes de inactivarlo."


class InvalidVariantsError(DomainError):
    default_code = "variantes_invalidas"
    default_detail = "Las variantes del producto no son válidas."


class UnknownTaxError(DomainError):
    default_code = "impuesto_desconocido"
    default_detail = "Uno de los impuestos no existe o está inactivo."


# --- Categorías ------------------------------------------------------------------


class CategoryService(BaseService[Category]):
    model = Category

    def _ensure_no_cycle(self, category: Category, parent: Category | None) -> None:
        """Recorre los ancestros del nuevo padre: ninguno puede ser la categoría."""
        seen: set[uuid.UUID] = set()
        ancestor = parent
        while ancestor is not None and ancestor.id not in seen:
            if ancestor.id == category.id:
                raise CategoryCycleError()
            seen.add(ancestor.id)
            ancestor = ancestor.parent

    @transaction.atomic
    def update(
        self, instance: Category, changes: Mapping[str, Any], *, expected_version: int | None = None
    ) -> Category:
        if "parent" in changes:
            self._ensure_no_cycle(instance, changes["parent"])
        return super().update(instance, changes, expected_version=expected_version)

    @transaction.atomic
    def deactivate(self, instance: Category) -> Category:
        has_children = Category.objects.filter(parent=instance).exists()
        if has_children or Product.objects.filter(category=instance).exists():
            raise CategoryInUseError()
        return super().deactivate(instance)


# --- Impuestos -------------------------------------------------------------------


class TaxService(BaseService[Tax]):
    model = Tax

    @transaction.atomic
    def deactivate(self, instance: Tax) -> Tax:
        if ProductTax.objects.filter(tax=instance, product__status_id=STATUS_ACTIVE).exists():
            raise TaxInUseError()
        return super().deactivate(instance)


def default_tax_ids() -> list[uuid.UUID]:
    """Impuestos que recibe un producto nuevo si no se indica otra cosa."""
    return list(Tax.objects.filter(is_default=True).values_list("id", flat=True))


# --- Negocio nuevo ---------------------------------------------------------------

TAX_TYPE_VAT = 1  # cat_tipo_impuesto
DEFAULT_VAT_NAME = "IVA 16 %"
DEFAULT_VAT_RATE = Decimal("16")


@transaction.atomic
def prepare_new_business(business_type_id: int) -> int:
    """Deja listo el catálogo de un negocio recién registrado.

    Recibe el IVA, que cada producto nuevo trae sin que nadie lo capture, y las
    categorías y marcas sugeridas de su giro, que después puede ampliar. Se
    puede repetir: no duplica lo que ya existe. Devuelve cuántas agregó.
    """
    if not Tax.all_objects.exists():
        Tax.objects.create(
            tax_type_id=TAX_TYPE_VAT,
            name=DEFAULT_VAT_NAME,
            rate=DEFAULT_VAT_RATE,
            is_default=True,
        )
    return add_suggested_categories(business_type_id) + add_suggested_brands(business_type_id)


def add_suggested_categories(business_type_id: int) -> int:
    """Agrega las categorías sugeridas del giro que el negocio aún no tiene."""
    existing = {
        name.casefold()
        for name in Category.all_objects.filter(parent=None).values_list("name", flat=True)
    }
    added = 0
    for row in catalogs.rows(catalogs.SUGGESTED_CATEGORIES):
        if row["business_type_id"] != business_type_id or row["name"].casefold() in existing:
            continue
        Category.objects.create(name=row["name"], sort_order=row["sort_order"])
        added += 1
    return added


# --- Productos y variantes --------------------------------------------------------


def _set_product_taxes(product: Product, tax_ids: Iterable[uuid.UUID]) -> None:
    """Deja al producto exactamente con esos impuestos. Quitar inactiva."""
    wanted = set(tax_ids)
    if Tax.objects.filter(pk__in=wanted).count() != len(wanted):
        raise UnknownTaxError()
    links = {link.tax_id: link for link in ProductTax.all_objects.filter(product=product)}
    for tax_id in wanted - links.keys():
        ProductTax.objects.create(product=product, tax_id=tax_id)
    for tax_id, link in links.items():
        should_be_active = tax_id in wanted
        if link.is_active != should_be_active:
            link.set_active(should_be_active)


def _validate_variants(product_type_id: int, variants: list[dict[str, Any]]) -> None:
    if not variants:
        raise InvalidVariantsError("Un producto necesita al menos una presentación con su precio.")
    if product_type_id == PRODUCT_TYPE_RECIPE and len(variants) != 1:
        raise InvalidVariantsError("Una receta solo tiene una presentación.")
    needs_names = product_type_id == PRODUCT_TYPE_WITH_VARIANTS or len(variants) > 1
    if needs_names and any(not (variant.get("name") or "").strip() for variant in variants):
        raise InvalidVariantsError(
            "Cuando hay varias presentaciones, cada una necesita su nombre, "
            "por ejemplo «Profesional» o «Francés»."
        )


# El tipo simple o con variantes se deduce de las presentaciones; el servicio y la
# receta los elige la persona.
_DERIVED_TYPES = (PRODUCT_TYPE_SIMPLE, PRODUCT_TYPE_WITH_VARIANTS)
# Tipos cuyas presentaciones no llevan nombre: tienen una sola.
_UNNAMED_TYPES = (PRODUCT_TYPE_SIMPLE, PRODUCT_TYPE_RECIPE)


def _type_for(product_type_id: int, variants: list[dict[str, Any]] | None) -> int:
    """Con una sola presentación sin nombre el producto es simple; con nombre o con
    varias, es con variantes. Así la app no tiene que preguntar el tipo."""
    if variants is None or product_type_id not in _DERIVED_TYPES:
        return product_type_id
    named = any((variant.get("name") or "").strip() for variant in variants)
    return PRODUCT_TYPE_WITH_VARIANTS if named or len(variants) > 1 else PRODUCT_TYPE_SIMPLE


AUTOMATIC_SKU = re.compile(r"^P\d{6}$")


def _next_sku() -> str:
    """Siguiente SKU automático del negocio: P000001, P000002...

    El candado dura lo que la transacción: dos altas simultáneas no pueden
    tomar el mismo consecutivo.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            [f"sku:{tenancy.current_tenant_id()}"],
        )
    last = (
        Variant.all_objects.filter(sku__regex=AUTOMATIC_SKU.pattern)
        .order_by("-sku")
        .values_list("sku", flat=True)
        .first()
    )
    number = int(last[1:]) + 1 if last else 1
    return f"P{number:06d}"


def _set_variants(product: Product, variants: list[dict[str, Any]]) -> None:
    """Crea las variantes nuevas, cambia las que ya existen e inactiva las que faltan."""
    _validate_variants(product.product_type_id, variants)
    existing = {variant.id: variant for variant in Variant.all_objects.filter(product=product)}
    kept: set[uuid.UUID] = set()
    for data in variants:
        fields = dict(data)
        if product.product_type_id in _UNNAMED_TYPES:
            fields["name"] = None
        variant_id = fields.pop("id", None)
        variant = existing.get(variant_id) if variant_id else None
        if not (fields.get("sku") or "").strip():
            if variant is None:
                fields["sku"] = _next_sku()
            else:
                fields.pop("sku", None)
        if variant is None:
            if variant_id is not None:
                fields["id"] = variant_id
            variant = Variant.objects.create(product=product, **fields)
        else:
            for name, value in fields.items():
                setattr(variant, name, value)
            variant.status_id = STATUS_ACTIVE
            variant.save(update_fields=[*fields, "status_id"])
        kept.add(variant.id)
    for variant_id, variant in existing.items():
        if variant_id not in kept and variant.is_active:
            variant.set_active(False)


def add_suggested_brands(business_type_id: int) -> int:
    """Agrega las marcas sugeridas del giro que el negocio aún no tiene."""
    existing = {name.casefold() for name in Brand.all_objects.values_list("name", flat=True)}
    added = 0
    for row in catalogs.rows(catalogs.SUGGESTED_BRANDS):
        if row["business_type_id"] != business_type_id or row["name"].casefold() in existing:
            continue
        Brand.objects.create(name=row["name"])
        added += 1
    return added


class BrandService(BaseService[Brand]):
    model = Brand


class ProductService(BaseService[Product]):
    """Un producto se guarda completo: sus datos, sus impuestos y sus variantes."""

    model = Product

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> Product:
        fields = dict(data)
        tax_ids = fields.pop("tax_ids", None)
        variants = fields.pop("variants", [])
        fields["product_type_id"] = _type_for(
            fields.get("product_type_id", PRODUCT_TYPE_SIMPLE), variants
        )
        # Un servicio, como una copia o un trámite, no lleva inventario.
        if fields["product_type_id"] == PRODUCT_TYPE_SERVICE:
            fields["tracks_inventory"] = False
        org.ensure_image_url(fields.get("image_url"))
        product = super().create(fields)
        _set_product_taxes(product, default_tax_ids() if tax_ids is None else tax_ids)
        _set_variants(product, variants)
        return product

    @transaction.atomic
    def update(
        self, instance: Product, changes: Mapping[str, Any], *, expected_version: int | None = None
    ) -> Product:
        fields = dict(changes)
        tax_ids = fields.pop("tax_ids", None)
        variants = fields.pop("variants", None)
        # Sin presentaciones nuevas, el tipo se deduce de las que ya tiene.
        shape = variants
        if shape is None:
            shape = list(Variant.objects.filter(product=instance).values("name"))
        product_type_id = _type_for(fields.get("product_type_id", instance.product_type_id), shape)
        if product_type_id != instance.product_type_id or "product_type_id" in fields:
            fields["product_type_id"] = product_type_id
        if product_type_id != instance.product_type_id and "tracks_inventory" not in fields:
            fields["tracks_inventory"] = product_type_id != PRODUCT_TYPE_SERVICE
        if "image_url" in fields:
            org.ensure_image_url(fields["image_url"], current=instance.image_url)
        # La versión del producto es la revisión de todo lo que guarda su formulario:
        # se compara con el producto bloqueado y sube una vez, aunque solo cambien
        # sus presentaciones.
        product = super().update(instance, fields, expected_version=expected_version)
        if tax_ids is not None:
            _set_product_taxes(product, tax_ids)
        if variants is not None:
            _set_variants(product, variants)
        elif "product_type_id" in fields:
            current = list(Variant.objects.filter(product=product).values("name"))
            _validate_variants(product.product_type_id, current)
        return product


class VariantService(BaseService[Variant]):
    """Una presentación cambiada por su cuenta también cambia la revisión de su
    producto: un formulario abierto antes ya no puede pisarla."""

    model = Variant

    @transaction.atomic
    def update(
        self, instance: Variant, changes: Mapping[str, Any], *, expected_version: int | None = None
    ) -> Variant:
        # Primero el producto y después la variante, en el mismo orden que su
        # formulario: dos guardados a la vez se esperan, sin trabarse. Si la
        # variante se rechaza, la transacción deshace también el producto.
        BaseService(Product).update(instance.product, {})
        return super().update(instance, changes, expected_version=expected_version)


# --- Consultas para otros módulos -------------------------------------------------


@dataclass(frozen=True)
class TaxRate:
    tax_id: uuid.UUID
    name: str
    rate: Decimal


@dataclass(frozen=True)
class SellableVariant:
    """Lo que necesita saber quien vende una variante: la foto de su precio."""

    variant_id: uuid.UUID
    product_id: uuid.UUID
    description: str
    sku: str
    price: Decimal
    cost: Decimal
    tracks_inventory: bool
    allows_decimals: bool
    taxes: tuple[TaxRate, ...]


def sellable_variants(variant_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, SellableVariant]:
    """Variantes activas de productos activos, con sus impuestos vigentes."""
    wanted = set(variant_ids)
    units = catalogs.by_id(catalogs.UNITS)
    variants = (
        Variant.objects.filter(pk__in=wanted, product__status_id=STATUS_ACTIVE)
        .select_related("product")
        .prefetch_related("product__tax_links__tax")
    )
    found: dict[uuid.UUID, SellableVariant] = {}
    for variant in variants:
        product = variant.product
        description = f"{product.name} {variant.name}" if variant.name else product.name
        found[variant.id] = SellableVariant(
            variant_id=variant.id,
            product_id=product.id,
            description=description,
            sku=variant.sku,
            price=variant.price,
            cost=variant.cost,
            tracks_inventory=product.tracks_inventory,
            allows_decimals=bool(units[product.unit_id]["allows_decimals"]),
            taxes=tuple(
                TaxRate(link.tax.id, link.tax.name, link.tax.rate)
                for link in product.tax_links.all()
                if link.tax.is_active
            ),
        )
    missing = wanted - found.keys()
    if missing:
        raise NotFoundError("Uno de los productos no existe o está inactivo.")
    return found


# --- Sugerencias al capturar un producto ------------------------------------------

_WITHOUT_ACCENTS = str.maketrans("áéíóúüñ", "aeiouun")
# Palabras que no dicen qué es un producto.
_FILLER_WORDS = frozenset({"con", "para", "los", "las", "del", "por", "sin"})
_MIN_WORD_LENGTH = 3


def _singular(word: str) -> str:
    """Singular aproximado en español: «lápices» → «lapiz», «colores» → «color»."""
    if len(word) > 4 and word.endswith("ces"):
        return f"{word[:-3]}z"
    if len(word) > 3 and word.endswith("es") and word[-3] in "lrndzj":
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]
    return word


def product_words(text: str) -> set[str]:
    """Palabras de un nombre, sin acentos, en minúsculas y en singular."""
    normalized = text.casefold().translate(_WITHOUT_ACCENTS)
    return {
        _singular(word)
        for word in re.findall(r"[a-z0-9]+", normalized)
        if len(word) >= _MIN_WORD_LENGTH and word not in _FILLER_WORDS
    }


def keyword_hits(words: set[str], keywords: str) -> int:
    """Cuántas palabras clave están en el nombre. Una frase «corte+vidrio» cuenta
    solo si trae todas sus palabras."""
    phrases = (product_words(token.replace("+", " ")) for token in keywords.split())
    return sum(1 for phrase in phrases if phrase and phrase <= words)


def looks_like_a_service(name: str) -> bool:
    """Si el nombre suena a servicio: «Acta de nacimiento», «CURP», «Duplicado de
    llave». Se usan las palabras de todos los giros."""
    words = product_words(name)
    return any(
        keyword_hits(words, row["service_words"]) for row in catalogs.rows(catalogs.BUSINESS_TYPES)
    )


@dataclass(frozen=True)
class ProductSuggestion:
    """Lo que se propone mientras se captura un producto. Nada se guarda solo."""

    category_id: uuid.UUID | None
    brand_id: uuid.UUID | None
    presentations: tuple[str, ...]
    is_service: bool


def _suggested_category(words: set[str], own_names: set[str]) -> dict[str, Any] | None:
    """La categoría sugerida con más palabras clave en el nombre, si el negocio la tiene."""
    best: tuple[int, dict[str, Any]] | None = None
    for row in catalogs.rows(catalogs.SUGGESTED_CATEGORIES):
        if row["name"].casefold() not in own_names:
            continue
        hits = keyword_hits(words, row["keywords"])
        if hits and (best is None or hits > best[0]):
            best = (hits, row)
    return best[1] if best else None


def suggest_for_product(name: str, category_id: uuid.UUID | None) -> ProductSuggestion:
    """Categoría, marca y presentaciones que encajan con el nombre del producto.

    Con la categoría ya elegida, solo propone sus presentaciones y la marca.
    """
    words = product_words(name)
    own = dict(Category.objects.values_list("id", "name"))
    by_name = {category_name.casefold(): pk for pk, category_name in own.items()}

    suggested_category: uuid.UUID | None = None
    reference_name = own.get(category_id) if category_id else None
    if reference_name is None and words:
        match = _suggested_category(words, set(by_name))
        if match is not None:
            reference_name = match["name"]
            suggested_category = by_name[match["name"].casefold()]
        else:
            # Una categoría propia del negocio, por las palabras de su nombre.
            suggested_category = next(
                (pk for pk, own_name in own.items() if words & product_words(own_name)), None
            )

    presentations: tuple[str, ...] = ()
    if reference_name is not None:
        reference = next(
            (
                row
                for row in catalogs.rows(catalogs.SUGGESTED_CATEGORIES)
                if row["name"].casefold() == reference_name.casefold()
            ),
            None,
        )
        if reference is not None:
            presentations = tuple(
                row["name"]
                for row in sorted(
                    catalogs.rows(catalogs.SUGGESTED_PRESENTATIONS),
                    key=lambda row: row["sort_order"],
                )
                if row["suggested_category_id"] == reference["id"]
            )

    brand = next(
        (
            pk
            for pk, brand_name in Brand.objects.values_list("id", "name")
            if (brand_words := product_words(brand_name)) and brand_words <= words
        ),
        None,
    )
    return ProductSuggestion(
        category_id=suggested_category,
        brand_id=brand,
        presentations=presentations,
        is_service=looks_like_a_service(name),
    )


# --- Importación de productos desde otro sistema -----------------------------------

KIND_PRODUCT = "producto"
KIND_SERVICE = "servicio"
# Lo que otros sistemas escriben para decir que algo es un servicio.
_SERVICE_ANSWERS = frozenset({"servicio", "service", "si", "s", "yes", "true", "1", "x"})


def _category_choices() -> list[tuple[str, str]]:
    return [
        (name, name) for name in Category.objects.order_by("name").values_list("name", flat=True)
    ]


def _brand_choices() -> list[tuple[str, str]]:
    return [(name, name) for name in Brand.objects.order_by("name").values_list("name", flat=True)]


def _kind_choices() -> list[tuple[str, str]]:
    return [(KIND_PRODUCT, "Producto"), (KIND_SERVICE, "Servicio")]


PRODUCT_IMPORT_FIELDS = (
    imports.ImportField(
        "name",
        "Nombre",
        (
            "nombre del producto",
            "producto",
            "articulo",
            "descripcion",
            "descripcion del producto",
            "name",
            "product name",
        ),
        required=True,
    ),
    imports.ImportField(
        "kind",
        "Producto o servicio",
        ("tipo", "tipo de producto", "es servicio", "clase"),
        input=imports.INPUT_CHOICE,
        choices=_kind_choices,
    ),
    imports.ImportField(
        "sku", "SKU", ("codigo", "clave", "code", "codigo interno", "clave interna", "plu")
    ),
    imports.ImportField(
        "barcode", "Código de barras", ("codigo barras", "barcode", "ean", "upc", "cod barras")
    ),
    imports.ImportField(
        "category",
        "Categoría",
        ("departamento", "depto", "grupo", "group", "category", "familia", "linea"),
        input=imports.INPUT_CHOICE,
        choices=_category_choices,
    ),
    imports.ImportField(
        "brand",
        "Marca",
        ("brand", "fabricante"),
        input=imports.INPUT_CHOICE,
        choices=_brand_choices,
    ),
    imports.ImportField(
        "cost",
        "Costo",
        (
            "precio costo",
            "precio compra",
            "precio de compra",
            "p costo",
            "cost",
            "costo unitario",
            "ultimo costo",
            "cost price",
            "precio de costo",
        ),
        input=imports.INPUT_DECIMAL,
    ),
    imports.ImportField(
        "price",
        "Precio de venta",
        (
            "precio",
            "precio venta",
            "p venta",
            "price",
            "precio publico",
            "precio 1",
            "precio1",
            "pvp",
            "precio menudeo",
        ),
        input=imports.INPUT_DECIMAL,
    ),
    # Un reporte de existencias trae el valor de venta de todas las piezas y no
    # el precio de cada una: con los dos se calcula (Total ÷ Cantidad).
    imports.ImportField(
        "quantity",
        "Cantidad",
        ("cant", "existencia", "existencias", "stock", "qty", "quantity"),
        input=imports.INPUT_DECIMAL,
        editable=False,
    ),
    imports.ImportField(
        "sales_total",
        "Total de venta (de esa cantidad)",
        ("total", "importe total", "valor de venta", "total venta"),
        input=imports.INPUT_DECIMAL,
        editable=False,
    ),
    imports.ImportField(
        "description", "Descripción", ("descripcion larga", "detalle", "notas", "description")
    ),
)


def _named[NamedT: (Category, Brand)](model: type[NamedT], label: str, name: str) -> NamedT:
    """La categoría o la marca con ese nombre; si no existe, se crea, y si estaba
    inactiva, se reactiva. Así la importación no duplica las que ya hay."""
    max_length = model._meta.get_field("name").max_length or 0
    if len(name) > max_length:
        raise ValidationError({label: f"Máximo {max_length} letras."})
    found: NamedT | None = model.all_objects.filter(name__iexact=name).order_by("pk").first()
    if found is None:
        created: NamedT = model.objects.create(name=name)
        return created
    if not found.is_active:
        found.set_active(True)
    return found


def _imported_sku(values: Mapping[str, str]) -> str | None:
    # Muchos sistemas solo tienen el código de barras: ese se vuelve el SKU.
    return values.get("sku") or values.get("barcode") or None


def find_imported_product(values: Mapping[str, str]) -> Product | None:
    """El producto que ya existe: el de ese SKU o, si no hay SKU, el del mismo nombre."""
    sku = _imported_sku(values)
    if sku:
        variant = Variant.objects.filter(sku=sku).select_related("product").first()
        return variant.product if variant is not None and variant.product.is_active else None
    name = values.get("name", "")
    product: Product | None = Product.objects.filter(name__iexact=name).order_by("pk").first()
    return product


CENTS = Decimal("0.01")


def _is_service(values: Mapping[str, str]) -> bool:
    return imports.normalize(values.get("kind", "")) in _SERVICE_ANSWERS


def prepare_imported_product(values: dict[str, str], product: Product | None) -> dict[str, str]:
    """Dice si la fila es un producto o un servicio cuando el archivo no lo dice: el
    que ya existe conserva el suyo y el nuevo se adivina por su nombre."""
    if "kind" in values:
        return values
    if product is not None:
        service = product.is_service
    else:
        service = looks_like_a_service(values.get("name", ""))
    return {**values, "kind": KIND_SERVICE if service else KIND_PRODUCT}


# Sin existencia el reporte no dice a cuánto se vende. Un servicio nunca la tiene,
# así que solo se le pide su precio.
_NO_STOCK_PRICE = {
    False: "sin existencia no se puede calcular (Total ÷ Cantidad). Escríbelo en la fila.",
    True: "es un servicio y el archivo no trae su precio. Escríbelo en la fila.",
}


def _price_from_total(values: Mapping[str, str]) -> str | None:
    """El precio de una pieza a partir del total de venta y la cantidad del reporte."""
    if "sales_total" not in values or "quantity" not in values:
        return None
    try:
        total = Decimal(imports.parse_number(values["sales_total"]))
        quantity = Decimal(imports.parse_number(values["quantity"]))
    except ArithmeticError:
        raise ValidationError({"price": "El total o la cantidad no son números."}) from None
    if quantity == 0:
        raise ValidationError({"price": _NO_STOCK_PRICE[_is_service(values)]})
    return str((total / quantity).quantize(CENTS))


def _imported_prices(values: Mapping[str, str]) -> dict[str, str]:
    prices = {key: imports.parse_number(values[key]) for key in ("price", "cost") if key in values}
    if "price" not in prices:
        derived = _price_from_total(values)
        if derived is not None:
            prices["price"] = derived
    return prices


def _imported_variants(values: Mapping[str, str], product: Product | None) -> list[dict[str, Any]]:
    """Las variantes que se envían: la nueva, o las de siempre con la que cambió."""
    prices = _imported_prices(values)
    sku = _imported_sku(values)
    if product is None:
        if "price" not in prices:
            raise ValidationError({"price": "falta. Corrígelo en la fila."})
        return [{"sku": sku, **prices}]
    current = list(
        Variant.objects.filter(product=product).values("id", "name", "sku", "price", "cost")
    )
    target = next((v for v in current if v["sku"] == sku), None) if sku else None
    if target is None and len(current) == 1:
        target = current[0]
    if target is None:
        raise ValidationError(
            {"sku": "El producto tiene varias presentaciones: indica el SKU de cada una."}
        )
    target.update(prices)
    return [
        {**variant, "price": str(variant["price"]), "cost": str(variant["cost"])}
        for variant in current
    ]


def imported_product_payload(values: Mapping[str, str], product: Product | None) -> dict[str, Any]:
    """El cuerpo que valida el serializador del producto a partir de una fila del archivo."""
    payload: dict[str, Any] = {"variants": _imported_variants(values, product)}
    if "name" in values:
        payload["name"] = values["name"]
    if "description" in values:
        payload["description"] = values["description"]
    if "category" in values:
        payload["category"] = _named(Category, "category", values["category"]).pk
    if "brand" in values:
        payload["brand"] = _named(Brand, "brand", values["brand"]).pk
    if "kind" in values:
        payload["is_service"] = _is_service(values)
    return payload


PRODUCT_IMPORTER = imports.Importer[Product](
    fields=PRODUCT_IMPORT_FIELDS,
    find_existing=find_imported_product,
    to_payload=imported_product_payload,
    prepare=prepare_imported_product,
)
