"""Sesión por cookie: lo que usa la app en el navegador.

El token de renovación viaja en una cookie que el código de la página no puede
leer, y la cookie solo cuenta cuando la petición viene de la app.
"""

from http.cookies import Morsel
from typing import Any

import pytest
from django.core.cache import cache
from rest_framework.response import Response
from rest_framework.test import APIClient

from common import testing
from common.testing import API, APP_ORIGIN, COOKIE_SESSION_HEADERS, Actor

pytestmark = pytest.mark.django_db

COOKIE = "companion_refresh"
FOREIGN_ORIGIN = "https://sitio-ajeno.example"
FOREIGN_HEADERS = {"X-Session-Transport": "cookie", "Origin": FOREIGN_ORIGIN}


def _exchange(client: APIClient, email: str, headers: dict[str, str]) -> Response:
    body = {"id_token": testing.firebase_token(email)}
    return client.post(f"{API}/auth/exchange/", body, format="json", headers=headers)


def _post(client: APIClient, path: str, headers: dict[str, str] | None = None) -> Response:
    return client.post(f"{API}{path}", {}, format="json", headers=headers or {})


def _cookie(response: Response) -> Morsel[Any]:
    return response.cookies[COOKIE]


@pytest.fixture
def browser(owner: Actor) -> APIClient:
    """Un navegador con la sesión del propietario abierta por cookie."""
    client = APIClient()
    response = _exchange(client, owner.email, COOKIE_SESSION_HEADERS)
    assert response.status_code == 200, response.data
    return client


def test_the_browser_receives_the_refresh_token_only_as_a_cookie(owner: Actor) -> None:
    response = _exchange(APIClient(), owner.email, COOKIE_SESSION_HEADERS)

    assert response.status_code == 200, response.data
    assert response.data["refresh_token"] == ""
    assert response.data["access_token"]
    cookie = _cookie(response)
    assert cookie.value
    assert cookie["httponly"] is True
    assert cookie["samesite"] == "Strict"
    assert cookie["path"] == "/api/v1/auth/"
    assert int(cookie["max-age"]) > 0


def test_the_cookie_is_secure_outside_dev(owner: Actor, settings: Any) -> None:
    settings.REFRESH_COOKIE_SECURE = True

    response = _exchange(APIClient(), owner.email, COOKIE_SESSION_HEADERS)

    assert _cookie(response)["secure"] is True


def test_without_the_header_the_token_travels_in_the_body(owner: Actor) -> None:
    response = _exchange(APIClient(), owner.email, {})

    assert response.status_code == 200
    assert response.data["refresh_token"]
    assert COOKIE not in response.cookies


def test_another_site_cannot_open_a_cookie_session(owner: Actor) -> None:
    response = _exchange(APIClient(), owner.email, FOREIGN_HEADERS)

    assert response.status_code == 403
    assert response.data["code"] == "origen_no_permitido"
    assert COOKIE not in response.cookies


def test_refresh_reads_the_cookie_and_rotates_it(browser: APIClient) -> None:
    old_token = browser.cookies[COOKIE].value

    response = _post(browser, "/auth/refresh/", COOKIE_SESSION_HEADERS)

    assert response.status_code == 200, response.data
    assert response.data["refresh_token"] == ""
    assert _cookie(response).value not in ("", old_token)
    # El token anterior ya no sirve, ni por cookie ni en el cuerpo.
    stale = APIClient()
    stale.cookies[COOKIE] = old_token
    assert _post(stale, "/auth/refresh/", COOKIE_SESSION_HEADERS).status_code == 401
    by_body = stale.post(f"{API}/auth/refresh/", {"refresh_token": old_token}, format="json")
    assert by_body.status_code == 401


def test_a_refresh_token_that_no_longer_works_removes_the_cookie() -> None:
    client = APIClient()
    client.cookies[COOKIE] = "token-que-no-existe"

    response = _post(client, "/auth/refresh/", COOKIE_SESSION_HEADERS)

    assert response.status_code == 401
    assert _cookie(response).value == ""
    assert int(_cookie(response)["max-age"]) == 0


def test_the_cookie_is_ignored_without_the_header(browser: APIClient) -> None:
    """Un formulario de otro sitio no puede enviar el encabezado, así que no renueva nada."""
    response = _post(browser, "/auth/refresh/", {"Origin": APP_ORIGIN})

    assert response.status_code == 400
    assert response.data["code"] == "datos_invalidos"


def test_the_cookie_is_ignored_from_another_site(browser: APIClient) -> None:
    response = _post(browser, "/auth/refresh/", FOREIGN_HEADERS)

    assert response.status_code == 403
    assert response.data["code"] == "origen_no_permitido"
    # La sesión sigue intacta para la app.
    assert _post(browser, "/auth/refresh/", COOKIE_SESSION_HEADERS).status_code == 200


def test_the_browser_can_close_its_session_with_only_the_cookie(browser: APIClient) -> None:
    token = browser.cookies[COOKIE].value

    response = _post(browser, "/auth/logout/", COOKIE_SESSION_HEADERS)

    assert response.status_code == 204
    assert _cookie(response).value == ""
    assert int(_cookie(response)["max-age"]) == 0
    closed = APIClient()
    closed.cookies[COOKIE] = token
    assert _post(closed, "/auth/refresh/", COOKIE_SESSION_HEADERS).status_code == 401


def test_logout_with_the_access_token_also_removes_the_cookie(owner: Actor) -> None:
    response = owner.client.post(
        f"{API}/auth/logout/", {}, format="json", headers=COOKIE_SESSION_HEADERS
    )

    assert response.status_code == 204
    assert _cookie(response).value == ""
    assert owner.get("/auth/me/").status_code == 401


def test_closing_a_session_that_does_not_exist_is_not_an_error() -> None:
    client = APIClient()
    client.cookies[COOKIE] = "token-que-no-existe"

    assert _post(client, "/auth/logout/", COOKIE_SESSION_HEADERS).status_code == 204


def test_logout_without_a_session_is_rejected() -> None:
    assert _post(APIClient(), "/auth/logout/").status_code == 401


def test_logout_from_another_site_is_rejected(browser: APIClient) -> None:
    response = _post(browser, "/auth/logout/", FOREIGN_HEADERS)

    assert response.status_code == 403
    assert _post(browser, "/auth/refresh/", COOKIE_SESSION_HEADERS).status_code == 200


# --- CORS ---------------------------------------------------------------------------


def _preflight(origin: str) -> Any:
    return APIClient().options(
        f"{API}/auth/refresh/",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-session-transport",
        },
    )


def test_the_app_is_allowed_to_send_the_cookie_and_the_header() -> None:
    response = _preflight(APP_ORIGIN)

    assert response.status_code == 204
    assert response["Access-Control-Allow-Origin"] == APP_ORIGIN
    assert response["Access-Control-Allow-Credentials"] == "true"
    assert "X-Session-Transport" in response["Access-Control-Allow-Headers"]


def test_another_site_gets_no_cors_permission() -> None:
    response = _preflight(FOREIGN_ORIGIN)

    assert "Access-Control-Allow-Origin" not in response
    assert "Access-Control-Allow-Credentials" not in response


# --- Límite de intentos ---------------------------------------------------------------


def test_the_attempt_limit_also_counts_authenticated_requests(owner: Actor, settings: Any) -> None:
    settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["auth"] = "2/min"
    cache.clear()

    statuses = [owner.get("/auth/me/").status_code for _ in range(3)]

    cache.clear()
    assert statuses == [200, 200, 429]
