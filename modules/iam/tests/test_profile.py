"""Perfil: lo que cada persona personaliza de su cuenta."""

import pytest
from rest_framework.test import APIClient

from common import testing
from common.constants import THEME_DARK, THEME_LIGHT
from common.permissions import ROLE_CASHIER
from common.testing import API, Actor

pytestmark = pytest.mark.django_db


def test_a_new_person_starts_with_the_dark_theme_and_no_images(owner: Actor) -> None:
    user = owner.summary["user"]

    assert user["theme_id"] == THEME_DARK
    assert user["photo_url"] is None
    assert user["cover_url"] is None
    assert user["icon"] is None
    assert owner.summary["business"]["logo_url"] is None


def test_someone_changes_their_name_theme_and_icon(owner: Actor) -> None:
    response = owner.patch(
        "/auth/me/", {"name": "Ana Torres", "theme_id": THEME_LIGHT, "icon": "rocket"}
    )

    assert response.status_code == 200, response.data
    assert response.data["user"]["name"] == "Ana Torres"
    assert response.data["user"]["theme_id"] == THEME_LIGHT
    assert response.data["user"]["icon"] == "rocket"
    # El cambio se conserva y el correo sigue leyéndose.
    again = owner.get("/auth/me/").data["user"]
    assert (again["name"], again["theme_id"], again["icon"]) == (
        "Ana Torres",
        THEME_LIGHT,
        "rocket",
    )
    assert again["email"] == owner.email


def test_changing_one_thing_leaves_the_rest(owner: Actor) -> None:
    owner.patch("/auth/me/", {"icon": "star"})

    response = owner.patch("/auth/me/", {"theme_id": THEME_LIGHT})

    assert response.data["user"]["icon"] == "star"
    assert response.data["user"]["name"] == owner.summary["user"]["name"]


def test_someone_sets_and_removes_their_photo_and_cover(owner: Actor) -> None:
    photo = testing.uploaded_image_url(owner)
    cover = testing.uploaded_image_url(owner)

    response = owner.patch("/auth/me/", {"photo_url": photo, "cover_url": cover})

    assert response.status_code == 200, response.data
    assert response.data["user"]["photo_url"] == photo
    assert response.data["user"]["cover_url"] == cover

    cleared = owner.patch("/auth/me/", {"photo_url": None})

    assert cleared.data["user"]["photo_url"] is None
    assert cleared.data["user"]["cover_url"] == cover


@pytest.mark.parametrize(
    "url",
    [
        "https://sitio-ajeno.example/rastreador.png",
        "/api/v1/media/../../etc/passwd",
        "javascript:alert(1)",
        "/api/v1/media/0190a000-0000-7000-8000-000000000001/0190a000-0000-7000-8000-000000000002.png",
    ],
)
def test_the_photo_must_be_an_image_uploaded_by_the_business(owner: Actor, url: str) -> None:
    response = owner.patch("/auth/me/", {"photo_url": url})

    assert response.status_code == 422
    assert response.data["code"] == "imagen_desconocida"
    assert owner.get("/auth/me/").data["user"]["photo_url"] is None


def test_the_image_of_another_business_is_not_accepted(owner: Actor, other_owner: Actor) -> None:
    foreign = testing.uploaded_image_url(other_owner)

    response = owner.patch("/auth/me/", {"cover_url": foreign})

    assert response.status_code == 422
    assert response.data["code"] == "imagen_desconocida"


def test_an_unknown_theme_is_rejected(owner: Actor) -> None:
    response = owner.patch("/auth/me/", {"theme_id": 99})

    assert response.status_code == 422
    assert response.data["code"] == "tema_desconocido"


@pytest.mark.parametrize(
    "body",
    [{"name": ""}, {"name": "x" * 151}, {"icon": "<script>"}, {"icon": "x" * 41}, {"theme_id": 0}],
)
def test_invalid_profile_data_is_rejected(owner: Actor, body: dict[str, object]) -> None:
    response = owner.patch("/auth/me/", body)

    assert response.status_code == 400
    assert response.data["code"] == "datos_invalidos"


def test_fields_that_are_not_part_of_the_profile_are_ignored(owner: Actor) -> None:
    response = owner.patch("/auth/me/", {"email": "otra@example.com", "is_owner": False})

    assert response.status_code == 200
    assert response.data["user"]["email"] == owner.email
    assert response.data["is_owner"] is True


def test_every_member_changes_only_their_own_profile(owner: Actor) -> None:
    cashier = testing.invite(owner, "cajera@example.com", ROLE_CASHIER)

    response = cashier.patch("/auth/me/", {"name": "Cajera Uno", "theme_id": THEME_LIGHT})

    assert response.status_code == 200, response.data
    assert response.data["user"]["name"] == "Cajera Uno"
    assert owner.get("/auth/me/").data["user"]["theme_id"] == THEME_DARK


def test_the_profile_needs_a_session() -> None:
    response = APIClient().patch(f"{API}/auth/me/", {"name": "Nadie"}, format="json")

    assert response.status_code == 401
