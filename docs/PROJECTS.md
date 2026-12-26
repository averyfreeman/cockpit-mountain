# Workspace project index

Cockpit Mountain keeps the original Cockpit modules independently packaged
inside one pnpm workspace. A shared lockfile and catalog reduce duplicate
dependency resolution while each module keeps its own build, tests, and distro
metadata.

Run `pnpm run list:projects` to print the current package names and paths.
`cockpit-navigator` is a static module without a Node package manifest, so pnpm
does not list it.

| Project | Workspace path | Build/check entrypoint |
| --- | --- | --- |
| Cockpit core | `cockpit/` | Autotools build: `cd cockpit && ./autogen.sh && make`; frontend static check: `pnpm --dir cockpit run lint` |
| Doas Janitor | `plugins/Cockpit-SUDO-Manager/` | `pnpm --filter cockpit-sudo-manager run build` |
| Nameserver Daemon | `plugins/Cockpit-DNS_Bind/` | `pnpm --filter cockpit-dns-bind run build` |
| Backblaze B2 Backup | `plugins/backblaze-b2/` | `pnpm --filter backblaze-b2 run build` |
| Benchmark | `plugins/cockpit-benchmark/benchmark/` | Package scripts in the module directory |
| Cloudflared | `plugins/cockpit-cloudflared/` | `pnpm --filter cloudflared run build` |
| Download Weighstation | `plugins/cockpit-download-superstation/` | `pnpm --filter cockpit-download-superstation run build` |
| File Sharing | `plugins/cockpit-file-sharing/file-sharing/` | `pnpm --filter file-sharing run build` |
| Headscale | `plugins/cockpit-headscale/` | `pnpm --filter headscale run build` |
| Machines | `plugins/cockpit-machines/` | `pnpm --filter machines run build` |
| Navigator | `plugins/cockpit-navigator/` | `make` in the module directory |
| Podman | `plugins/cockpit-podman/` | `pnpm --filter podman run build` |
| Podman Docker Compose | `plugins/cockpit-compose/` | `pnpm --filter cockpit-compose run build` |
| Sensors | `plugins/cockpit-sensors/` | `pnpm --filter sensors run build` |
| Tailscale | `plugins/cockpit-tailscale/` | `pnpm --filter tailscale run build` |
| Tailscaled | `plugins/cockpit-tailscaled/` | `pnpm --dir plugins/cockpit-tailscaled run build` |
| Tawny Port Floorboard | `plugins/cockpit-port-forward/` | `pnpm --filter cockpit-port-forward run build` |
| Manifest Destiny's Child | `plugins/manifest/` | Package scripts in the module directory |
| Rustdesk Pilot | `plugins/pilot/` | Package scripts in the module directory |
| Rusty Coathanger | `plugins/hangar/` | Package scripts in the module directory |
| Smarmy Spelunker | `plugins/explorer/` | Package scripts in the module directory |
| Systemd Cocktainer | `plugins/cockpit-nspawn/` | `pnpm --filter cockpit-nspawn run build` |
| Ubuntu Cockpit Perineum | `plugins/cockpit-package-manager/` | `pnpm --filter cockpit-package-manager run build` |
| ZZ Top | `plugins/ctop/` | `pnpm --filter ctop run build` |
| Cockpit Starter Kit example | `examples/cockpit-starter-lessons/` | `pnpm --filter starter-kit run build` |
| Houston Common vendor workspace | `vendor/houston-common/` | Built by `pnpm run build` before first-party modules |

Three projects could not be forked directly through GitHub, so they are maintained
as independent account repositories and mirrored under `plugins/` for the workspace.
Their upstream attribution remains in each module's README and package metadata:
[Backblaze B2](https://github.com/averyfreeman/backblaze-b2),
[Docker Compose](https://github.com/averyfreeman/cockpit-compose), and
[Sensors](https://github.com/averyfreeman/cockpit-sensors).
