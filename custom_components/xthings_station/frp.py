"""Compatibility exports for the Xthings Station cloud package.

FRP downloading and configuration are implemented in ``ha_xthings_station`` so
that the cloud client can be packaged independently from Home Assistant.
"""

from .ha_xthings_station.frp import async_ensure_frpc, build_frpc_toml

__all__ = ["async_ensure_frpc", "build_frpc_toml"]
