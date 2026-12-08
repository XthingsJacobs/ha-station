"""Remote access management via FRP."""

import asyncio
import json
import os
from ipaddress import ip_network
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN, LOGGER
from .ha_xthings_station import (
    async_ensure_frpc,
    async_start_frpc,
    async_stop_frpc,
    build_frpc_toml,
    remove_frpc_config,
)
from .ha_xthings_station import XthingsCloudApiClient

FRPC_CONFIG_FILENAME = "frpc.toml"
HTTP_STORAGE_FILENAME = ".storage/http"
TRUSTED_PROXY = "127.0.0.1"
USE_X_FORWARDED_FOR = "use_x_forwarded_for"
USE_X_FRAME_OPTIONS = "use_x_frame_options"


def _get_frp_dir() -> Path:
    """Return the FRP directory inside the component."""
    return Path(__file__).parent / "frp"


def _get_frpc_config_path(hass: HomeAssistant) -> Path:
    """Return the FRP config path in the HA config directory."""
    return Path(hass.config.config_dir) / FRPC_CONFIG_FILENAME


def _get_ha_port(hass: HomeAssistant) -> int:
    """Get the configured Home Assistant HTTP port."""
    http_config = hass.data.get("http")
    if http_config and hasattr(http_config, "server_port"):
        return http_config.server_port
    return 8123


async def _async_stop_frpc(hass: HomeAssistant) -> None:
    """Stop the running FRPC process."""
    process: asyncio.subprocess.Process | None = hass.data.get(f"{DOMAIN}_frpc_process")
    await async_stop_frpc(process)
    hass.data.pop(f"{DOMAIN}_frpc_process", None)


def _atomic_write(path: Path, content: str, mode: int | None = None) -> None:
    """Write a text file atomically, preserving its permissions."""
    temporary = path.with_name(f".{path.name}.xthings-tmp")
    try:
        temporary.write_text(content, encoding="utf-8")
        if mode is not None:
            os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _ensure_yaml_http_frame_options_disabled(path: Path) -> None:
    """Allow the remote HA frontend to be embedded by the cloud portal."""
    if not path.exists():
        raise FileNotFoundError(path)

    content = path.read_text(encoding="utf-8")
    lines = content.splitlines(keepends=True)
    http_index = next(
        (index for index, line in enumerate(lines) if line.rstrip() == "http:"),
        None,
    )
    if http_index is None:
        block = (
            "\n# Required by Xthings Station remote access embedding\n"
            "http:\n"
            f"  {USE_X_FRAME_OPTIONS}: false\n"
        )
        _atomic_write(path, content.rstrip() + "\n" + block, path.stat().st_mode)
        return

    http_indent = len(lines[http_index]) - len(lines[http_index].lstrip())
    block_end = len(lines)
    for index in range(http_index + 1, len(lines)):
        stripped = lines[index].strip()
        indent = len(lines[index]) - len(lines[index].lstrip())
        if stripped and not stripped.startswith("#") and indent <= http_indent:
            block_end = index
            break

    setting_indent = http_indent + 2
    prefix = f"{' ' * setting_indent}{USE_X_FRAME_OPTIONS}:"
    for index in range(http_index + 1, block_end):
        if lines[index].lstrip().startswith(f"{USE_X_FRAME_OPTIONS}:"):
            newline = "\n" if lines[index].endswith("\n") else ""
            lines[index] = f"{prefix} false{newline}"
            _atomic_write(path, "".join(lines), path.stat().st_mode)
            return

    lines[http_index + 1 : http_index + 1] = [f"{prefix} false\n"]
    _atomic_write(path, "".join(lines), path.stat().st_mode)


def _ensure_yaml_trusted_proxy(path: Path) -> None:
    """Ensure configuration.yaml trusts the local FRP HTTP proxy."""
    if not path.exists():
        raise FileNotFoundError(path)

    content = path.read_text(encoding="utf-8")
    lines = content.splitlines(keepends=True)
    http_index = next(
        (index for index, line in enumerate(lines) if line.rstrip() == "http:"),
        None,
    )
    if http_index is None:
        block = (
            "\n# Required by Xthings Station FRP remote access\n"
            "http:\n"
            "  use_x_forwarded_for: true\n"
            "  trusted_proxies:\n"
            f"    - {TRUSTED_PROXY}\n"
        )
        _atomic_write(path, content.rstrip() + "\n" + block, path.stat().st_mode)
        return

    http_indent = len(lines[http_index]) - len(lines[http_index].lstrip())
    block_end = len(lines)
    for index in range(http_index + 1, len(lines)):
        stripped = lines[index].strip()
        indent = len(lines[index]) - len(lines[index].lstrip())
        if stripped and not stripped.startswith("#") and indent <= http_indent:
            block_end = index
            break

    trusted_index = next(
        (
            index
            for index in range(http_index + 1, block_end)
            if lines[index].strip() == "trusted_proxies:"
        ),
        None,
    )
    if trusted_index is None:
        indent = http_indent + 2
        lines[block_end:block_end] = [
            f"{' ' * indent}trusted_proxies:\n",
            f"{' ' * (indent + 2)}- {TRUSTED_PROXY}\n",
        ]
        _atomic_write(path, "".join(lines), path.stat().st_mode)
        return

    trusted_indent = len(lines[trusted_index]) - len(lines[trusted_index].lstrip())
    item_indent = trusted_indent + 2
    list_end = trusted_index + 1
    while list_end < block_end:
        stripped = lines[list_end].strip()
        if not stripped or stripped.startswith("#"):
            list_end += 1
            continue
        if stripped.startswith("-"):
            # Treat wrongly indented legacy entries as part of this list so
            # they can be normalized or removed instead of breaking YAML.
            list_end += 1
            continue
        break

    normalized: list[str] = []
    proxy_seen = False
    changed = False
    for line in lines[trusted_index + 1 : list_end]:
        stripped = line.strip()
        if stripped.startswith("-"):
            value = stripped[1:].strip()
            if value == TRUSTED_PROXY:
                if proxy_seen:
                    changed = True
                    continue
                proxy_seen = True
            newline = "\n" if line.endswith("\n") else ""
            replacement = f"{' ' * item_indent}{stripped}{newline}"
            if replacement != line:
                changed = True
            normalized.append(replacement)
        else:
            normalized.append(line)

    if not proxy_seen:
        normalized.append(f"{' ' * item_indent}- {TRUSTED_PROXY}\n")
        changed = True
    if changed:
        lines[trusted_index + 1 : list_end] = normalized
        _atomic_write(path, "".join(lines), path.stat().st_mode)


def _ensure_http_storage_forwarded_for_enabled(path: Path) -> None:
    """Enable forwarded-header processing in migrated HTTP storage."""
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    stable = data.setdefault("data", {}).setdefault("stable", {})
    if stable.get(USE_X_FORWARDED_FOR) is True:
        return
    stable[USE_X_FORWARDED_FOR] = True
    _atomic_write(path, json.dumps(data, indent=2) + "\n", path.stat().st_mode)


def _ensure_http_storage_frame_options_disabled(path: Path) -> None:
    """Disable HA's global frame protection in migrated HTTP storage."""
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    stable = data.setdefault("data", {}).setdefault("stable", {})
    if stable.get(USE_X_FRAME_OPTIONS) is False:
        return
    stable[USE_X_FRAME_OPTIONS] = False
    _atomic_write(path, json.dumps(data, indent=2) + "\n", path.stat().st_mode)


def _ensure_http_storage_trusted_proxy(path: Path) -> None:
    """Ensure Home Assistant's migrated HTTP storage trusts the proxy."""
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    stable = data.setdefault("data", {}).setdefault("stable", {})
    trusted = stable.setdefault("trusted_proxies", [])
    if not isinstance(trusted, list):
        raise ValueError("Home Assistant HTTP trusted_proxies is not a list")
    if TRUSTED_PROXY in trusted:
        return
    trusted.append(TRUSTED_PROXY)
    _atomic_write(path, json.dumps(data, indent=2) + "\n", path.stat().st_mode)


def _ensure_http_proxy_config(hass: HomeAssistant) -> None:
    """Ensure HTTP config trusts FRP and allows the remote portal to frame HA."""
    config_dir = Path(hass.config.config_dir)
    yaml_path = config_dir / "configuration.yaml"
    storage_path = config_dir / HTTP_STORAGE_FILENAME
    _ensure_yaml_http_frame_options_disabled(yaml_path)
    _ensure_yaml_trusted_proxy(yaml_path)
    _ensure_http_storage_forwarded_for_enabled(storage_path)
    _ensure_http_storage_frame_options_disabled(storage_path)
    _ensure_http_storage_trusted_proxy(storage_path)


def _ensure_runtime_trusted_proxy(hass: HomeAssistant) -> None:
    """Apply the proxy trust to the running HTTP server without a restart."""
    trusted_proxies = getattr(hass.http, "trusted_proxies", None)
    if trusted_proxies is None:
        raise RuntimeError("Home Assistant HTTP server has no trusted proxy list")
    proxy_network = ip_network(TRUSTED_PROXY)
    if not any(proxy == proxy_network for proxy in trusted_proxies):
        trusted_proxies.append(proxy_network)


async def async_enable_remote_access(
    hass: HomeAssistant, client: XthingsCloudApiClient, client_id: str
) -> str | None:
    """Fetch cloud FRP settings, write config, and start frpc."""
    await _async_stop_frpc(hass)
    try:
        await asyncio.to_thread(_ensure_http_proxy_config, hass)
        _ensure_runtime_trusted_proxy(hass)
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as err:
        LOGGER.error("Failed to configure Home Assistant trusted proxy: %s", err)
        return None

    frpc_path = await async_ensure_frpc(async_get_clientsession(hass), _get_frp_dir())
    if not frpc_path:
        return None

    config_path = _get_frpc_config_path(hass)
    try:
        data = await client.async_get_frp_config(client_id)
        await asyncio.to_thread(config_path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(
            config_path.write_text,
            build_frpc_toml(data, _get_ha_port(hass), client_id),
            encoding="utf-8",
        )
    except Exception as err:  # noqa: BLE001
        LOGGER.error("Failed to get or write FRP config: %s", err)
        return None

    process = await async_start_frpc(frpc_path, config_path)
    if process:
        hass.data[f"{DOMAIN}_frpc_process"] = process

    subdomain = data.get("http", {}).get("subdomain", "")
    if subdomain:
        LOGGER.info("Remote access enabled: https://%s.gw.xthings.com", subdomain)
    return subdomain


async def async_disable_remote_access(hass: HomeAssistant) -> None:
    """Stop frpc and remove its generated configuration."""
    await _async_stop_frpc(hass)
    config_path = _get_frpc_config_path(hass)
    await hass.async_add_executor_job(remove_frpc_config, config_path)
