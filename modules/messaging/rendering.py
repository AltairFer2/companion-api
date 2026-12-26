"""El texto del ticket: las variables de la plantilla y lo que pone cada una."""

import re
from collections.abc import Mapping
from decimal import Decimal

from common.formatting import local_date_time, money
from modules.messaging.models import TicketTemplate
from modules.sales.services import SaleTicket, TicketLine

BUSINESS = "negocio"
BRANCH = "sucursal"
CUSTOMER = "cliente"
FOLIO = "folio"
DATE = "fecha"
ITEMS = "items"
TOTAL = "total"
VARIABLES = (BUSINESS, BRANCH, CUSTOMER, FOLIO, DATE, ITEMS, TOTAL)

# Una venta admite cientos de partidas; un mensaje así nadie lo lee.
MAX_ITEM_LINES = 40

DEFAULT_NAME = "Ticket de venta"
DEFAULT_HEADER = "*{{negocio}}*\n{{sucursal}}"
DEFAULT_BODY = (
    "Hola, {{cliente}}. Gracias por tu compra.\n\n"
    "Venta {{folio}}\nFecha: {{fecha}}\n\n{{items}}\n\n*Total: {{total}}*"
)
DEFAULT_FOOTER = "Este ticket no es un comprobante fiscal."

_PLACEHOLDER = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")


def unknown_variables(text: str) -> list[str]:
    """Las variables del texto que no existen, sin repetir."""
    found = dict.fromkeys(_PLACEHOLDER.findall(text))
    return [name for name in found if name not in VARIABLES]


def _quantity(value: Decimal) -> str:
    return f"{value.normalize():f}"


def _items(lines: tuple[TicketLine, ...]) -> str:
    shown = [
        f"{_quantity(line.quantity)} × {line.description} · {money(line.total)}"
        for line in lines[:MAX_ITEM_LINES]
    ]
    hidden = len(lines) - len(shown)
    if hidden:
        shown.append(f"… y {hidden} más")
    return "\n".join(shown)


def ticket_values(sale: SaleTicket, *, business: str, branch: str, customer: str) -> dict[str, str]:
    return {
        BUSINESS: business,
        BRANCH: branch,
        CUSTOMER: customer,
        FOLIO: sale.folio,
        DATE: local_date_time(sale.occurred_at),
        ITEMS: _items(sale.lines),
        TOTAL: money(sale.total),
    }


def render(template: TicketTemplate, values: Mapping[str, str]) -> str:
    """Encabezado, cuerpo y pie con sus valores, separados por un renglón vacío.

    Se sustituye en una sola pasada: si un nombre trae `{{total}}`, sale tal cual.
    """
    sections = (template.header, template.body, template.footer)
    text = "\n\n".join(section.strip() for section in sections if section and section.strip())
    return _PLACEHOLDER.sub(lambda match: values[match[1]], text)
