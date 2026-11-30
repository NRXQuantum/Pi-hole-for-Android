## OpenClaw for Android — ARM64 image

This release contains a standalone **ARM64** disk image for running [OpenClaw](https://openclaw.ai/) next to Pi-hole
with Pi Deploy.

### Image

- Debian 12 (bookworm) arm64 root filesystem
- Node.js 24.22.3
- OpenClaw 2026.11.11, installed from the official npm package
- OpenClaw Gateway and Control UI on TCP **18789**
- Dropbear SSH, controlled by the app's SSH switch and port
- Pi-hole, xrdp and Avahi start links disabled so the container can coexist with a Pi-hole container

### Asset

- `openclaw-arm64.tgz` — 608,419,413 bytes (580 MiB compressed, about 2 GB unpacked)

```text
93fd183ac41db7fd66257f69657e1446fc5dc095858196d31b44163bcbf7f077  openclaw-arm64.tgz
```

### Install

1. Create a new Pi Deploy profile (for example `OpenClaw`).
2. Set **Source path** to:
   `https://github.com/NRXQuantum/Pi-hole-for-Android/releases/download/openclaw-arm64/openclaw-arm64.tgz`
3. Set **Target path** to a new directory such as `./openclaw` and **Disk size** to at least 4096 MB.
4. Use a different SSH port from the Pi-hole profile (for example 2226).
5. Deploy and tap **START**.
6. Open `http://<device-ip>:18789/` and paste the token from `/home/android/.openclaw/gateway-token.txt`.

The token is generated on the first start, so it is different for every deployment.  Read it over SSH:

```bash
ssh -p 2226 android@<device-ip>
cat ~/.openclaw/gateway-token.txt
```

### Requirements

- **ARM64 device.** OpenClaw needs Node 24.16+; Node has no ARMv7 build, so 32-bit phones cannot run this image.
- At least 2 GB of RAM is recommended for the Gateway and the Node runtime.
- About 2 GB of free space for the unpacked image, plus space for OpenClaw state.

### Notes

- The Gateway starts with the container's init level through `/etc/init.d/openclaw`; logs are in
  `~/.openclaw/gateway.log`.
- A model provider/API key is configured in the Control UI or with `openclaw onboard`; the dashboard itself starts
  without one.
- This release is independent of the APK releases.  The APK remains at `v3.2.9`; the image URL above stays stable
  when the image is updated.
