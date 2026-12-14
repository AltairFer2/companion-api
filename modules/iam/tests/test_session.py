"""Inicio de sesión: intercambio del token de Firebase por una sesión de Mitsu."""

import pytest
from rest_framework.test import APIClient

from common import testing
from common.permissions import ROLE_ADMIN, ROLE_CASHIER, ROLE_OWNER
from common.testing import Actor

pytestmark = pytest.mark.django_db


def test_registering_creates_a_business_with_its_owner(owner: Actor) -> None:
    summary = owner.summary

    assert summary["business"]["name"] == "Papelería La Central"
    assert summary["role"]["name"] == ROLE_OWNER
    assert summary["is_owner"] is True
    assert summary["user"]["email"] == owner.email
    assert [branch["name"] for branch in summary["branches"]] == ["Matriz"]
    assert "acceso.usuario.crear" in summary["permissions"]
    assert summary["device"] is None


def test_first_login_without_a_business_asks_to_register() -> None:
    response = testing.exchange("nueva@example.com")

    assert response.status_code == 409
    assert response.data["code"] == "registro_requerido"


def test_unverified_email_is_rejected() -> None:
    response = testing.exchange("sinverificar@example.com", verified=False)

    assert response.status_code == 403
    assert response.data["code"] == "correo_no_verificado"


def test_a_token_from_another_provider_is_rejected() -> None:
    response = testing.exchange("otra@example.com", provider="password")

    assert response.status_code == 401


def test_a_garbage_token_is_rejected(api: object) -> None:
    response = APIClient().post(
        f"{testing.API}/auth/exchange/", {"id_token": "no-es-un-token"}, format="json"
    )

    assert response.status_code == 401
    assert "Traceback" not in str(response.data)


def test_logging_in_again_enters_the_same_business(owner: Actor) -> None:
    again = testing.login(owner.email)

    assert again.tenant_id == owner.tenant_id
    assert again.user_id == owner.user_id
    assert again.summary["session_id"] != owner.summary["session_id"]


def test_the_business_sent_by_the_client_is_ignored_when_it_is_not_theirs(
    owner: Actor, other_owner: Actor
) -> None:
    response = testing.exchange(owner.email, tenant_id=str(other_owner.tenant_id))

    assert response.status_code == 401


def test_someone_with_two_businesses_must_choose(owner: Actor, other_owner: Actor) -> None:
    invited = testing.invite(other_owner, owner.email, ROLE_ADMIN)
    assert invited.user_id == owner.user_id

    response = testing.exchange(owner.email)

    assert response.status_code == 409
    assert response.data["code"] == "seleccion_de_negocio_requerida"
    offered = {business["id"] for business in response.data["data"]["businesses"]}
    assert offered == {str(owner.tenant_id), str(other_owner.tenant_id)}

    chosen = testing.login(owner.email, tenant_id=str(other_owner.tenant_id))
    assert chosen.tenant_id == other_owner.tenant_id
    assert chosen.summary["role"]["name"] == ROLE_ADMIN
    assert chosen.summary["is_owner"] is False


def test_me_returns_the_current_summary(owner: Actor) -> None:
    response = owner.get("/auth/me/")

    assert response.status_code == 200
    assert response.data["user"]["id"] == str(owner.user_id)
    assert response.data["permissions"] == owner.summary["permissions"]


def test_requests_without_a_token_are_rejected(api: object) -> None:
    response = APIClient().get(f"{testing.API}/branches/")

    assert response.status_code == 401
    assert response.data["code"] == "not_authenticated"


def test_a_tampered_token_is_rejected(owner: Actor) -> None:
    owner.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner.access_token}x")

    assert owner.get("/auth/me/").status_code == 401


def test_refresh_rotates_the_refresh_token(owner: Actor) -> None:
    old_refresh = owner.refresh_token

    response = owner.post("/auth/refresh/", {"refresh_token": old_refresh})

    assert response.status_code == 200
    assert response.data["refresh_token"] != old_refresh
    assert response.data["summary"]["business"]["id"] == str(owner.tenant_id)
    # El token anterior ya no sirve.
    assert owner.post("/auth/refresh/", {"refresh_token": old_refresh}).status_code == 401


def test_logout_closes_the_session_at_once(owner: Actor) -> None:
    assert owner.post("/auth/logout/").status_code == 204

    assert owner.get("/auth/me/").status_code == 401
    assert owner.post("/auth/refresh/", {"refresh_token": owner.refresh_token}).status_code == 401


def test_revoking_a_member_takes_effect_on_their_next_request(owner: Actor) -> None:
    cashier = testing.invite(owner, "cajera@example.com", ROLE_CASHIER)
    assert cashier.get("/auth/me/").status_code == 200
    members = owner.get("/members/").data["results"]
    membership_id = next(m["id"] for m in members if m["user_id"] == str(cashier.user_id))

    assert owner.delete(f"/members/{membership_id}/").status_code == 204

    assert cashier.get("/auth/me/").status_code == 401
    assert testing.exchange(cashier.email).data["code"] == "registro_requerido"
