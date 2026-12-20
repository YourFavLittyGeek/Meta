"""Gated institutional API connectors (Scopus, Web of Science, Embase)."""

from meta_engine.connectors.gated.base import GatedConnector
from meta_engine.connectors.gated.embase import EmbaseConnector
from meta_engine.connectors.gated.scopus import ScopusConnector
from meta_engine.connectors.gated.wos import WoSConnector

__all__ = [
    "GatedConnector",
    "ScopusConnector",
    "WoSConnector",
    "EmbaseConnector",
]
