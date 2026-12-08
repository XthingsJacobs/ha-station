"""Compatibility exports for FRPC process lifecycle helpers."""

from .ha_xthings_station.frp_process import (
    async_start_frpc,
    async_stop_frpc,
    async_verify_frpc_config,
    remove_frpc_config,
)

__all__ = [
    "async_start_frpc",
    "async_stop_frpc",
    "async_verify_frpc_config",
    "remove_frpc_config",
]
