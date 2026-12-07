# Tailscale on the Pi

## Desired behavior

- Install Tailscale as a native Debian package (no Docker required).
- Use the local hostname and home subnet stored in the ignored `tailscale/site.env` file.
- Advertise the home subnet so authorized tailnet clients can reach home-LAN devices.
- Offer the Pi as an optional exit node.
- Do not store Tailscale auth keys in Git. Authenticate interactively using the URL printed by `tailscale up`.

Advertising a subnet route and an exit node has a broader network effect than enabling Tailscale only on the Pi. Only authorized tailnet users/devices should be allowed to use these routes. Both the subnet route and exit node need approval in the Tailscale admin console unless the tailnet policy auto-approves them.

If the same prefix is already advertised by another router, identical routes can provide high availability. The tailnet's route-selection setting chooses the active router. Verify end-to-end access from a remote client.

## Configure local settings

If `tailscale/site.env` already exists, keep it. In a fresh checkout, copy the example and edit the ignored file with your Pi hostname and home subnet. Set `PI_SSH_TARGET` to your working SSH alias if running from the Mac.

```sh
cp tailscale/site.env.example tailscale/site.env
```

### Run from the Mac

With the Pi's host key verified and SSH login working, run this from the repository root. The remote account needs noninteractive sudo for the installer.

```sh
./scripts/deploy-tailscale.sh
```

### Run on the Pi

With the repository and local settings file on the Pi, run this in an SSH session or Raspberry Pi Connect. It can prompt for your sudo password.

```sh
./scripts/deploy-tailscale.sh --local
```

Both commands install the native Tailscale package and its dependencies, enable forwarding, and advertise the configured subnet and exit node. The installer stops if existing APT or sysctl files conflict. If it prints a sign-in URL, open it to enroll the Pi. In the Tailscale admin console, approve the subnet route and exit node if they are pending. Then follow the verification steps below.

## Manual installation on Debian 13 Trixie

These package instructions follow Tailscale's official Debian Trixie stable-track setup. Use the settings in the ignored site file when authenticating and advertising routes.

```sh
sudo install -d -m 0755 /usr/share/keyrings
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg \
  | sudo tee /usr/share/keyrings/tailscale-archive-keyring.gpg >/dev/null
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.tailscale-keyring.list \
  | sudo tee /etc/apt/sources.list.d/tailscale.list
sudo apt-get update
sudo apt-get install tailscale
```

Confirm the service is active:

```sh
systemctl is-active tailscaled
tailscale version
```

## Enable routing

Forwarding is required for both subnet-router and exit-node behavior. Install the sample sysctl config from this directory, then apply it:

```sh
sudo install -m 0644 sysctl-router.conf.example /etc/sysctl.d/99-tailscale.conf
sudo sysctl -p /etc/sysctl.d/99-tailscale.conf
```

Authenticate and advertise the configured route and exit-node capability:

Set the environment values from `tailscale/site.env` before running the command:

```sh
sudo tailscale up \
  --hostname="$TAILSCALE_HOSTNAME" \
  --advertise-routes="$TAILSCALE_ADVERTISE_ROUTES" \
  --advertise-exit-node
```

Open the authentication URL printed by the command and sign in to the intended tailnet. In the admin console, approve the subnet route and this device as an exit node. Check that the tailnet access policy permits the intended devices/users to use them.

## Verification

From the Pi:

```sh
tailscale status
tailscale ip -4
sysctl net.ipv4.ip_forward
```

From a remote Tailscale client, verify all of the following:

1. Reach the Pi by its Tailscale IP or MagicDNS name.
2. Reach a known home-LAN device through the approved subnet route.
3. Select the Pi as the client's exit node and verify public IPv4 and IPv6 internet egress works; deselect it and confirm ordinary internet access returns.

Exit-node users may need to allow local network access on their client if they need their current local LAN while routing internet traffic through the Pi.

## Performance note

The first `tailscale up` reported that UDP GRO forwarding is suboptimally configured on the Wi-Fi interface. This is a throughput optimization warning, not a connectivity failure. Tailscale's recommended `ethtool` change depends on the interface and network service and may not be supported by every Wi-Fi driver. Leave it unchanged unless performance testing shows a need; if tuning is needed, first check the driver's supported features and identify the active network manager. See [Tailscale performance best practices](https://tailscale.com/docs/reference/best-practices/performance#linux-optimizations-for-subnet-routers-and-exit-nodes).

## Disable routing

To stop advertising the subnet route and exit node while retaining Tailscale on the Pi:

```sh
sudo tailscale set --advertise-routes= --advertise-exit-node=false
```

Then remove route and exit-node approval in the admin console. If no other function needs forwarding, remove `/etc/sysctl.d/99-tailscale.conf` and run `sudo sysctl --system` to restore normal forwarding behavior.

## Migration from the old Compose file

The former Compose config advertised an incorrect subnet, used a blank auth-key setting, and offered an exit node. It has been removed from active configuration. Do not remove an existing container/state directory until the native service is verified and the existing node identity can be recovered.
