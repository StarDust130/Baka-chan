"""Policies shipped by the application."""

from types import MappingProxyType

from baka_chan.engine.session import CollectionPolicy
from baka_chan.policies.lap import LapPolicy

POLICIES = MappingProxyType(
    {"collection": CollectionPolicy, "aangan-lap-v1": LapPolicy}
)
