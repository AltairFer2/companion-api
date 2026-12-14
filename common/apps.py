"""Aplicación `common`: las piezas base que reutiliza todo módulo."""

from django.apps import AppConfig


class CommonConfig(AppConfig):
    name = "common"
    verbose_name = "Piezas comunes"
