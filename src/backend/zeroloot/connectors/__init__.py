from .base import Connector, ConnectorDegraded, ConnectorError, DiscoveredOffer
from .epic import EpicConnector
from .gog import GogConnector
from .itch import ItchConnector
from .steam import SteamConnector

__all__ = [
    "Connector",
    "ConnectorDegraded",
    "ConnectorError",
    "DiscoveredOffer",
    "all_connectors",
]


def all_connectors() -> list[Connector]:
    return [EpicConnector(), SteamConnector(), GogConnector(), ItchConnector()]
