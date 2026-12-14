"""Un solo archivo de rutas: `config/urls.py`."""

from pathlib import Path

from django.conf import settings
from django.urls import get_resolver

from config.urls import VIEWSETS, router


def test_no_module_has_its_own_urls_file() -> None:
    stray = sorted(
        str(path.relative_to(settings.BASE_DIR))
        for folder in ("modules", "common")
        for path in (settings.BASE_DIR / folder).rglob("urls.py")
    )

    assert stray == [], f"Las rutas van solo en config/urls.py. Sobran: {stray}"


def test_every_listed_viewset_is_registered_once() -> None:
    prefixes = [prefix for prefix, _, _ in VIEWSETS]

    assert len(prefixes) == len(set(prefixes))
    assert [prefix for prefix, _, _ in router.registry] == prefixes


def test_every_route_lives_under_the_versioned_api() -> None:
    patterns = [str(pattern.pattern) for pattern in get_resolver().url_patterns]

    assert all(pattern.startswith("api/v1/") for pattern in patterns)


def test_routes_file_is_the_only_one_that_builds_a_router() -> None:
    offenders = [
        str(path.relative_to(settings.BASE_DIR))
        for folder in ("modules", "common")
        for path in Path(settings.BASE_DIR / folder).rglob("*.py")
        if "DefaultRouter" in path.read_text(encoding="utf-8")
        or "SimpleRouter" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_resource_viewsets_declare_their_queryset_with_all_objects() -> None:
    """El viewset genérico decide si lo inactivo se muestra; el módulo no lo filtra."""
    from django.db.models import QuerySet

    from common.viewsets import ResourceViewSet

    filtered = []
    for _, viewset, _ in VIEWSETS:
        if not issubclass(viewset, ResourceViewSet):
            continue
        queryset = viewset.queryset
        assert isinstance(queryset, QuerySet)
        own_status = f'"{queryset.model._meta.db_table}"."id_estatus_fk"'
        if own_status in str(queryset.query).partition(" WHERE ")[2]:
            filtered.append(viewset.__name__)

    assert filtered == []
