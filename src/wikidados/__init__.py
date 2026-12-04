"""Cliente e utilitários minimalistas para a API v2 da WikiDados."""

from .client import WikiDadosClient, WikiDadosError
from .config import Settings, load_settings

__all__ = ["Settings", "WikiDadosClient", "WikiDadosError", "load_settings"]
