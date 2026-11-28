"""Single import point for wire models. P2 code imports models ONLY from here.

Today: provisional models (graph._stub_models). When P1 publishes the shared
schema, only this file (plus graph/_adapter.py if fields are renamed) changes.
"""

from graph._stub_models import (
    Client, ClientSecurityPolicy, FailureDomain, Finding, Gateway, Incident, Link, Route,
    Satellite, Terminal, TimingSite, Topology,
)

SCHEMA_ID = "p2-provisional-0"
PROVISIONAL = True

__all__ = [
    "Client", "ClientSecurityPolicy", "FailureDomain", "Finding", "Gateway", "Incident", "Link",
    "Route", "Satellite", "Terminal", "TimingSite", "Topology", "SCHEMA_ID", "PROVISIONAL",
]
