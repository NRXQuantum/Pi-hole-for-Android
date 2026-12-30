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
- **CasaOS v0.3.7** (Gateway v0.3.6, UserService v0.3.7, LocalStorage v0.3.7-1 and the v0.3.7 web UI), listening on
  **port 8080** (`http://<device-ip>:8080`)
- **Docker 20.10.24 / containerd 1.6.20** with compatibility fixes for older Android kernels.  Docker uses `vfs`
  storage and disables bridge networking, iptables, ip6tables, ip-forward and ip-masq; use host networking for
  containers (`docker run --network host ...`).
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
