# First boot and repeatable setup

Follow the [README](../README.md) to image and boot the Pi and start the desktop wizard. The OS must be 64-bit Trixie. The setup computer needs Python 3.10 or newer, OpenSSH, and a terminal. The Pi needs an Internet connection to reach APT, Tailscale and the pinned container registries. Keep a recovery path through the local console or Raspberry Pi Connect.

## Configuration file

Copy the [example](../setup.example.json) to `setup.local.json`. Use `--config setup.local.json` when previewing, installing or resuming. The config supplies choices without the initial interview. Setup still asks before applying changes, before erasing a drive and before opening optional account setup.

| Setting | Accepted values |
| --- | --- |
| `host`, `user` | Pi hostname or IP address and the regular user from Imager. Override with `--host` and `--user`. |
| `media` | Any of `movies`, `tv`, `music`, `books`. Empty skips all media apps. |
| `tailscale`, `hermes` | Independent booleans. |
| `storage` | `system` for the system disk or `usb` for a separate ext4 volume. An unmounted FAT USB partition can be converted after confirmation. |
| `access` | `lan`, `tailnet`, both, or neither. Empty keeps apps on loopback. |
| `timezone` | IANA name such as `Etc/UTC`. |
| `quality`, `fallback` | Primary resolution of 720, 1080 or 2160. Lower resolution requires approval in Hermes. Use null for no fallback. |
| `audio`, `subtitles`, `devices` | Playback preferences for Hermes. Use audio and subtitle language codes for Jellyfin, such as `eng`, or use `original` for the default audio track. Null leaves the preference unspecified. |
| `formats` | `EPUB`, `PDF`, or both. |
| `indexers` | Prowlarr definition IDs for sources you may use. Empty leaves indexers unconfigured. The wizard reports failed or unavailable entries. |
| `routes`, `exit_node` | Optional Tailscale subnet CIDRs and a boolean for exit-node advertisement. Approval happens in the Tailscale admin console. |

The wizard records its selections on the Pi. Resume with the same selections after a disconnect. It stops if it encounters an installation created before wizard support. Consult the [service runbook](../homelab/README.md) before migrating one.

Use the `status` command for service probes and `credentials` in a private terminal to retrieve generated passwords. An account provider may require browser sign-in or approval. The automation can install media independently of those accounts.
