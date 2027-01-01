# CasaOS for Android (ARMv7 + ARM64)

[CasaOS](https://casaos.io/) can run on Android through Pi Deploy as a separate, standalone disk image.  It is **not**
bundled with the Pi-hole images and does **not** include Pi-hole.  Install each image separately when you need it.

## Download

Stable URLs (image updates replace the asset under the same tag, so the APK does not need to be rebuilt):

```
https://github.com/NRXQuantum/Pi-hole-for-Android/releases/download/casaos-images/casaos32.tgz
https://github.com/NRXQuantum/Pi-hole-for-Android/releases/download/casaos-images/casaos.tgz
```

- `casaos32.tgz` — ARMv7 (armhf)
- `casaos.tgz` — ARM64 (aarch64)
- `SHA256SUMS` — checksums for both assets

Both images are **fresh**: Docker data, CasaOS database/config and runtime logs are cleared, so every deployment
starts clean.

The Pi-hole images remain in their own release:
https://github.com/NRXQuantum/Pi-hole-for-Android/releases/tag/pihole-images

## What is inside

- Debian 12 (bookworm) base for ARM64; Raspbian 12 (bookworm) base for ARMv7
- **CasaOS v0.4.15** (Gateway v0.4.9-alpha4, Message Bus v0.4.4-3-alpha2, User Service v0.4.8, Local Storage v0.4.4,
  App Management v0.4.10-alpha2, CLI v0.4.4-3-alpha1, UI v0.4.25 and App Store v0.4.5), listening on
  **port 8080** (`http://<device-ip>:8080`).  The image runs CasaOS under SysV init (`/etc/init.d/casaos`) with no
  systemd dependency.  The App Store uses `https://casaos.app/store/main.zip` and rclone v1.61.1 is installed for
  cloud-storage mounts.
- **In-UI update support.** `/etc/casaos/casaos.conf` sets
  `UpdateUrl = file:///usr/local/lib/pideploy/casaos-update.sh`.  The updater installs the pinned official CasaOS
  package set, runs the upstream migrations with systemd bypassed, restores the `/usr/share/casaos/shell/update.sh`
  wrapper and restarts all services through `/etc/init.d/casaos`, so the CasaOS update button works on images
  without systemd.
- **Docker 20.10.24 / containerd 1.6.20** with compatibility fixes for older Android kernels.  Docker uses `vfs`
  storage and disables bridge networking, iptables, ip6tables, ip-forward and ip-masq because many old Android
  kernels cannot create bridges or veth pairs.
- **User-mode container networking (`slirp4netns` 1.2.0 + `casaos-netd`).**  A small boot service watches Docker and
  attaches `slirp4netns` to every running non-host container.  Containers get outbound TCP/UDP and DNS, and every
  published TCP/UDP port in `HostConfig.PortBindings` is forwarded from the phone to the container, so CasaOS App
  Store apps work without `network_mode: host` on kernels that lack bridge/veth support.  Published ports keep the
  real LAN client source address; `tap0` also receives an alias in the host LAN subnet (with the connected route
  removed) so apps with local-subnet checks, such as Pi-hole/dnsmasq `listeningMode = "LOCAL"`, accept LAN clients.
  Both ARMv7 and ARM64 images include the helper and enable it at boot with `/etc/init.d/casaos-net`.
- Dropbear SSH, xrdp and the Pi Deploy terminal service
- Bidirectional password sync support through the Pi Deploy APK
- **No Pi-hole, lighttpd, PHP, dnsmasq, unbound or Redis pre-installed**, and the first boot does not download or
  install Pi-hole.

## Install with Pi Deploy

1. Open **Pi Deploy → More Options → New Deployment**.
2. Set **Source path** to the `casaos32.tgz` URL (ARMv7) or `casaos.tgz` URL (ARM64).
3. Set **Target path** to a new directory such as `./casaos`.
4. If you also run the Pi-hole image, use a different SSH port for this profile.
5. Press **START** and open `http://<device-ip>:8080`.
