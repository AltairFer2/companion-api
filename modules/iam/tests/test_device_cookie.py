"""El navegador como dispositivo enrolado.

La credencial del dispositivo tampoco se le entrega al código de la página:
queda en una cookie por negocio, y con ella la sesión se liga sola al
dispositivo cada vez que se abre, se renueva o cambia de negocio.
"""

import uuid
from http.cookies import Morsel
from typing import Any

import pytest
from rest_framework.response import Response

from common import testing
from common.testing import COOKIE_SESSION_HEADERS, Actor

pytestmark = pytest.mark.django_db

REFRESH_COOKIE = "companion_refresh"
FOREIGN_HEADERS = {"X-Session-Transport": "cookie", "Origin": "https://sitio-ajeno.example"}
UNIT_PIECE = 1


def _device_cookie(tenant_id: uuid.UUID) -> str:
    return f"companion_device_{tenant_id}"


def _sign_in(browser: Actor, **headers: str) -> Response:
    """Abre la sesión de la persona en su navegador, que conserva sus cookies."""
    browser.client.credentials()
    body = {"id_token": testing.firebase_token(browser.email)}
    response = browser.post("/auth/exchange/", body, **headers)
    assert response.status_code == 200, response.data
    browser.use(response.data)
    return response


def _browser(email: str) -> Actor:
    browser = Actor(email=email, summary={}, access_token="", refresh_token="")
    _sign_in(browser, **COOKIE_SESSION_HEADERS)
    return browser


def _enroll(actor: Actor, series: str = "W", **headers: str) -> Response:
    body = {
        "name": f"Mostrador {series}",
        "branch_id": str(actor.branch_id),
        "platform": "web",
        "series": series,
    }
    return actor.post("/devices/", body, **headers)


def _sell(seller: Actor) -> Response:
    """Intenta una venta de mostrador de diez pesos en efectivo."""
    product = seller.post(
        "/products/",
        {
            "name": f"Cuaderno {uuid.uuid4().hex[:8]}",
            "unit_id": UNIT_PIECE,
            "tax_ids": [],
            "variants": [{"sku": uuid.uuid4().hex[:8], "price": "10.00", "cost": "5"}],
        },
    )
    assert product.status_code == 201, product.data
    methods = seller.get("/payment-methods/").data["results"]
    cash = next(method["id"] for method in methods if method["name"] == "Efectivo")
    return seller.post(
        "/sales/",
        {
            "lines": [{"variant_id": product.data["variants"][0]["id"], "quantity": "1"}],
            "payments": [{"payment_method": cash, "amount": "10.00"}],
        },
    )


def _assert_sells_as(seller: Actor, device_id: str) -> None:
    assert seller.summary["device"]["id"] == device_id
    sale = _sell(seller)
    assert sale.status_code == 201, sale.data
    assert sale.data["device_id"] == device_id


def _assert_cannot_sell(seller: Actor) -> None:
    assert seller.summary["device"] is None
    sale = _sell(seller)
    assert sale.status_code == 422
    assert sale.data["code"] == "dispositivo_requerido"


@pytest.fixture
def browser(owner: Actor) -> Actor:
    """El propietario en un navegador, con la sesión por cookie y sin dispositivo."""
    return _browser(owner.email)


@pytest.fixture
def enrolled(browser: Actor) -> dict[str, Any]:
    """El navegador del propietario ya enrolado: el dispositivo, sin su credencial."""
    response = _enroll(browser, **COOKIE_SESSION_HEADERS)
    assert response.status_code == 201, response.data
    return dict(response.data)


# --- Enrolar ------------------------------------------------------------------------


def test_the_browser_receives_the_device_credential_only_as_a_cookie(browser: Actor) -> None:
    response = _enroll(browser, **COOKIE_SESSION_HEADERS)

    assert response.status_code == 201, response.data
    assert response.data["credential"] == ""
    cookie: Morsel[Any] = response.cookies[_device_cookie(browser.tenant_id)]
    assert cookie.value
    assert cookie["httponly"] is True
    assert cookie["samesite"] == "Strict"
    assert cookie["path"] == "/api/v1/auth/"
    assert int(cookie["max-age"]) > 0


def test_the_device_cookie_is_secure_outside_dev(browser: Actor, settings: Any) -> None:
    settings.AUTH_COOKIES_SECURE = True

    response = _enroll(browser, **COOKIE_SESSION_HEADERS)

    assert response.cookies[_device_cookie(browser.tenant_id)]["secure"] is True
    # La de la sesión sigue la misma regla.
    assert _sign_in(browser, **COOKIE_SESSION_HEADERS).cookies[REFRESH_COOKIE]["secure"] is True


def test_another_site_cannot_enroll_the_browser(browser: Actor) -> None:
    response = _enroll(browser, **FOREIGN_HEADERS)

    assert response.status_code == 403
    assert response.data["code"] == "origen_no_permitido"
    assert _device_cookie(browser.tenant_id) not in response.cookies
    assert browser.get("/devices/").data["count"] == 0


# --- Abrir, renovar y cambiar de negocio --------------------------------------------


def test_signing_in_attaches_the_session_to_the_enrolled_browser(
    browser: Actor, enrolled: dict[str, Any]
) -> None:
    name = _device_cookie(browser.tenant_id)
    credential = browser.client.cookies[name].value

    response = _sign_in(browser, **COOKIE_SESSION_HEADERS)

    _assert_sells_as(browser, enrolled["id"])
    # Se vuelve a poner con su plazo entero: el navegador la conserva mientras se use.
    assert response.cookies[name].value == credential
    assert int(response.cookies[name]["max-age"]) > 0


def test_refreshing_attaches_the_session_that_had_no_device(
    browser: Actor, enrolled: dict[str, Any]
) -> None:
    assert browser.summary["device"] is None

    response = browser.post("/auth/refresh/", **COOKIE_SESSION_HEADERS)

    assert response.status_code == 200, response.data
    browser.use(response.data)
    _assert_sells_as(browser, enrolled["id"])
    # Ya ligada, renovar la deja en el mismo dispositivo.
    again = browser.post("/auth/refresh/", **COOKIE_SESSION_HEADERS)
    assert again.data["summary"]["device"]["id"] == enrolled["id"]


def test_switching_business_attaches_the_device_of_each_business(
    browser: Actor, enrolled: dict[str, Any]
) -> None:
    first_business = browser.tenant_id
    registration = {"name": "Segunda Tienda", "business_type_id": testing.BUSINESS_TYPE_STATIONERY}

    opened = browser.post("/auth/switch/", {"business": registration}, **COOKIE_SESSION_HEADERS)
    assert opened.status_code == 200, opened.data
    browser.use(opened.data)
    # El dispositivo del primer negocio no pasa al segundo.
    _assert_cannot_sell(browser)
    second_business = browser.tenant_id
    second = _enroll(browser, "S", **COOKIE_SESSION_HEADERS)
    assert second.status_code == 201, second.data

    back = browser.post(
        "/auth/switch/", {"tenant_id": str(first_business)}, **COOKIE_SESSION_HEADERS
    )
    browser.use(back.data)
    _assert_sells_as(browser, enrolled["id"])

    forth = browser.post(
        "/auth/switch/", {"tenant_id": str(second_business)}, **COOKIE_SESSION_HEADERS
    )
    browser.use(forth.data)
    _assert_sells_as(browser, second.data["id"])


def test_closing_the_session_keeps_the_browser_enrolled(
    browser: Actor, enrolled: dict[str, Any]
) -> None:
    name = _device_cookie(browser.tenant_id)

    response = browser.post("/auth/logout/", **COOKIE_SESSION_HEADERS)

    assert response.status_code == 204
    assert response.cookies[REFRESH_COOKIE].value == ""
    assert name not in response.cookies
    assert browser.client.cookies[name].value
    _sign_in(browser, **COOKIE_SESSION_HEADERS)
    _assert_sells_as(browser, enrolled["id"])


# --- Cuándo no cuenta ---------------------------------------------------------------


def test_the_device_cookie_is_ignored_without_the_header(
    browser: Actor, enrolled: dict[str, Any]
) -> None:
    response = _sign_in(browser)

    assert response.data["refresh_token"]
    _assert_cannot_sell(browser)


def test_the_device_cookie_is_ignored_from_another_site(
    browser: Actor, enrolled: dict[str, Any]
) -> None:
    browser.client.credentials()
    body = {"id_token": testing.firebase_token(browser.email)}

    response = browser.post("/auth/exchange/", body, **FOREIGN_HEADERS)

    assert response.status_code == 403
    assert response.data["code"] == "origen_no_permitido"


def test_a_revoked_device_does_not_block_signing_in(
    owner: Actor, browser: Actor, enrolled: dict[str, Any]
) -> None:
    assert owner.delete(f"/devices/{enrolled['id']}/").status_code == 204

    _sign_in(browser, **COOKIE_SESSION_HEADERS)

    _assert_cannot_sell(browser)
    # La cookie se conserva: si el dispositivo se reactiva, vuelve a servir.
    assert browser.client.cookies[_device_cookie(browser.tenant_id)].value
    assert owner.post(f"/devices/{enrolled['id']}/reactivate/").status_code == 200
    _sign_in(browser, **COOKIE_SESSION_HEADERS)
    _assert_sells_as(browser, enrolled["id"])


def test_the_device_of_another_business_is_never_attached(
    browser: Actor, enrolled: dict[str, Any], other_owner: Actor
) -> None:
    credential = browser.client.cookies[_device_cookie(browser.tenant_id)].value
    intruder = Actor(email=other_owner.email, summary={}, access_token="", refresh_token="")
    # Ni presentándola como si fuera de su propio negocio.
    intruder.client.cookies[_device_cookie(other_owner.tenant_id)] = credential
    intruder.client.cookies[_device_cookie(browser.tenant_id)] = credential

    _sign_in(intruder, **COOKIE_SESSION_HEADERS)

    assert intruder.tenant_id == other_owner.tenant_id
    _assert_cannot_sell(intruder)


def test_a_cookie_that_is_not_a_credential_does_not_block_signing_in(browser: Actor) -> None:
    browser.client.cookies[_device_cookie(browser.tenant_id)] = "no-es-una-credencial"

    _sign_in(browser, **COOKIE_SESSION_HEADERS)

    _assert_cannot_sell(browser)


# --- Android: la credencial viaja en el cuerpo ---------------------------------------


def test_without_the_header_the_credential_travels_in_the_body(owner: Actor) -> None:
    response = _enroll(owner, "A")

    assert response.status_code == 201, response.data
    credential = response.data["credential"]
    assert credential
    assert _device_cookie(owner.tenant_id) not in response.cookies
    device = {"device_id": response.data["id"], "device_credential": credential}
    signed_in = testing.login(owner.email, **device)
    _assert_sells_as(signed_in, response.data["id"])
    attached = owner.post("/auth/device/", device)
    assert attached.data["summary"]["device"]["id"] == response.data["id"]
    # Una credencial que no es la suya sigue impidiendo la entrada.
    wrong = testing.exchange(owner.email, **{**device, "device_credential": "otra"})
    assert wrong.status_code == 401
