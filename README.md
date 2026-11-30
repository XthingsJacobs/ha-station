# Xthings Station for Home Assistant

Connect Home Assistant to your Xthings account so you can use Xthings Station remote access and browser sign-in from outside your home network.

This is a community-maintained Home Assistant custom integration. It is not part of Home Assistant Core and is not supported by the Home Assistant project.

## What you get

- **Remote access through Xthings Cloud**: optionally open your Home Assistant instance through the Xthings Station secure tunnel, without configuring port forwarding on your router.
- **Xthings account sign-in**: sign in to the integration with the email address and password used for your Xthings account.
- **Browser SSO**: when remote access is enabled, Xthings Station can complete the Xthings Cloud sign-in flow and open Home Assistant as the bound Home Assistant owner.
- **Automatic connection maintenance**: the integration keeps its cloud connection running and refreshes expired session tokens when possible.

## Requirements

- A running Home Assistant installation with access to **Settings > Devices & services**.
- An active Xthings account that can sign in to Xthings Cloud.
- Internet access from the Home Assistant host while the integration is being configured and while cloud remote access is in use.

## Installation from the Home Assistant Marketplace

1. Open the Home Assistant **Marketplace**.
2. Choose **Add from link**.
3. Paste the URL of this GitHub repository:

   `https://github.com/XthingsJacobs/ha-xthings-station`

4. Select **Integration** as the repository type.
5. Install **Xthings Station**.
6. Restart Home Assistant.

You can also install the integration manually by copying the `custom_components/xthings_station` directory into the `custom_components` directory of your Home Assistant configuration.

## First-time setup

1. Open **Settings > Devices & services**.
2. Select **Add integration** and search for **Xthings Station**.
3. Enter the email address and password for your Xthings account.
4. Choose whether **Enable remote access** should be turned on.
5. Submit the form and wait for Home Assistant to finish connecting to Xthings Cloud.

Remote access is enabled by default. You can change it later from the integration's **Configure** menu. Only one Xthings Station configuration is supported in a Home Assistant instance.

## Using remote access and SSO

When remote access is enabled, the integration obtains the tunnel settings from Xthings Cloud, starts the required tunnel client, and makes Home Assistant reachable through the Xthings gateway. The public address is assigned by Xthings Cloud and is shown in the Home Assistant log when the tunnel starts.

The integration also binds the current Home Assistant instance to the owner account used during setup. If Xthings Cloud offers a Station sign-in link for this instance, completing that link can create a short-lived Home Assistant browser session and return you to the Home Assistant frontend.

When remote access is enabled, the integration ensures that Home Assistant trusts the local FRP proxy at `127.0.0.1`. It updates the `http.trusted_proxies` setting in `configuration.yaml` and, on installations that use migrated HTTP storage, the corresponding `.storage/http` entry. The running HTTP server is updated immediately; a future Home Assistant restart retains the setting. Existing settings are preserved and the operation is idempotent.

If the configuration files cannot be read or updated, remote access is not started and the integration logs the configuration error. Disable remote access from **Settings > Devices & services > Xthings Station > Configure** before removing the integration.

## Privacy and security

- Your Xthings credentials are entered through Home Assistant's configuration flow and are used to obtain cloud session tokens.
- Remote access depends on Xthings Cloud and sends the tunnel traffic through the Xthings gateway.
- The integration downloads the tunnel client for the Home Assistant host platform from the Xthings package service. Keep outbound access to that package service available when enabling remote access.
- Review the Xthings Cloud terms, network exposure, and account permissions before enabling remote access.
- Never post your Home Assistant logs, Xthings credentials, access tokens, or generated `frpc.toml` file in a public issue.

## Troubleshooting

### Login fails

Check the email address and password in the Xthings account first. If the account is disabled, not activated, or the session has expired, sign in again from the integration configuration screen.

### Remote access does not start

Confirm that the Home Assistant host has outbound internet access. Then check the Home Assistant log for errors from `custom_components.xthings_station`. If you use a custom `http:` configuration, verify that `use_x_forwarded_for: true` is set and that `127.0.0.1` is listed under `trusted_proxies`.

### You no longer want cloud access

Open the integration's **Configure** menu and turn off **Enable remote access**. Removing the integration also stops the tunnel, removes its generated configuration, unbinds the Home Assistant instance, and revokes browser sessions created through Xthings Station SSO.

## Compatibility and support

This integration uses the `xthings_station` domain and can coexist with Home Assistant's built-in `xthings_cloud` integration. It does not download a separate Python package: the required Xthings Cloud client is bundled with this repository.

For bugs or questions, open an issue in this repository and include your Home Assistant version, integration version, and relevant redacted log messages. Do not include credentials or tokens.

## License

The bundled `ha_xthings_cloud` client includes its own Apache-2.0 license notice in [`custom_components/xthings_station/licenses/ha-xthings-cloud-LICENSE`](custom_components/xthings_station/licenses/ha-xthings-cloud-LICENSE). Other project files are maintained under the terms of this repository.
