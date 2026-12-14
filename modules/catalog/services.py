"""API pública del módulo `catalog`.

Reglas de negocio de categorías, impuestos, productos y variantes. Los demás
módulos consultan el catálogo con las funciones de este archivo.
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction

from common import catalogs
from common.constants import STATUS_ACTIVE
from common.errors import DomainError, NotFoundError
from common.services import BaseService
from modules.catalog.models import (
    PRODUCT_TYPE_WITH_VARIANTS,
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
        raise InvalidVariantsError(
            "Un producto necesita al menos una variante con su SKU y precio."
        )
    if product_type_id == PRODUCT_TYPE_WITH_VARIANTS:
        if any(not (variant.get("name") or "").strip() for variant in variants):
            raise InvalidVariantsError("Cada variante necesita un nombre, por ejemplo la talla.")
    elif len(variants) != 1:
        raise InvalidVariantsError("Solo un producto con variantes puede tener más de una.")


def _set_variants(product: Product, variants: list[dict[str, Any]]) -> None:
    """Crea las variantes nuevas, cambia las que ya existen e inactiva las que faltan."""
    _validate_variants(product.product_type_id, variants)
    existing = {variant.id: variant for variant in Variant.all_objects.filter(product=product)}
    kept: set[uuid.UUID] = set()
    for data in variants:
        fields = dict(data)
        if product.product_type_id != PRODUCT_TYPE_WITH_VARIANTS:
            fields["name"] = None
        variant_id = fields.pop("id", None)
        variant = existing.get(variant_id) if variant_id else None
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


class ProductService(BaseService[Product]):
    """Un producto se guarda completo: sus datos, sus impuestos y sus variantes."""

    model = Product

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> Product:
        fields = dict(data)
        tax_ids = fields.pop("tax_ids", None)
        variants = fields.pop("variants", [])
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
        if "image_url" in fields:
            org.ensure_image_url(fields["image_url"], current=instance.image_url)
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
    model = Variant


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
