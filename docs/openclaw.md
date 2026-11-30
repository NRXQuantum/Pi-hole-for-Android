# OpenClaw for Android (ARM64)

[OpenClaw](https://openclaw.ai/) is an AI agent with a Gateway service and a browser Control UI.  This image runs
OpenClaw on an **ARM64 (aarch64)** Android device through Pi Deploy, alongside an existing Pi-hole container.

> **ARM64 only.**  OpenClaw requires Node 24.16+ and Node does not ship an ARMv7 build.  The image will not run on
> 32-bit ARM phones such as the Samsung SM-J200G.

## Download

```
https://github.com/NRXQuantum/Pi-hole-for-Android/releases/download/openclaw-arm64/openclaw-arm64.tgz
```

The URL is stable: image updates replace the asset under the same tag, so the APK does not need to be rebuilt.

## What is inside

- Debian 12 (bookworm) arm64 root filesystem
- Node.js 24.22.3 and OpenClaw 2026.11.11 (prebuilt npm package)
- OpenClaw Gateway and Control UI on **TCP 18789**
- Dropbear SSH, controlled by the app's SSH switch and SSH port setting
- Pi-hole, xrdp and Avahi start links are **disabled** so this container can run next to a Pi-hole container without
  conflicting on ports 53, 80 or 3389

## Install with Pi Deploy

1. Open **Pi Deploy → Properties** and create a new profile (for example `OpenClaw`).
2. Set **Source path** to the download URL above.
3. Set **Target path** to a new directory, for example `./openclaw`.  Do **not** reuse the Pi-hole target path.
4. Set **Disk size** to at least `4096` MB.  The image needs about 2 GB unpacked plus room for OpenClaw state.
5. If the Pi-hole container already uses SSH port 2225, set this profile's **SSH port** to another port such as `2226`.
6. Deploy, then tap **START**.

The first start generates a random Gateway token.  It is stored at:

```
/home/android/.openclaw/gateway-token.txt
```

## Open the dashboard

On the same network, open:

```
http://<android-device-ip>:18789/
```

Paste the token from `gateway-token.txt` into the Gateway secret field.  The token can be read over SSH:

```bash
ssh -p 2226 android@<android-device-ip>
cat ~/.openclaw/gateway-token.txt
```

The Control UI is served by the Gateway itself; no separate web server is needed.

## Configure a model

The Gateway and dashboard start without an AI provider, but chat needs a model.  Either:

- open **Settings → Models** in the Control UI and add a provider/API key, or
- run `openclaw onboard` over SSH and follow the prompts.

Configuration lives in `/home/android/.openclaw/openclaw.json`.  OpenClaw watches the file and applies safe changes
without a restart.

## Run alongside Pi-hole

The OpenClaw container and the Pi-hole container are independent Pi Deploy profiles:

| Profile | Target path | Main port | SSH port |
| --- | --- | --- | --- |
| Raspbian / Pi-hole | `./raspbian` | 53, 80, 3389 | 2225 |
| OpenClaw | `./openclaw` | 18789 | 2226 |

Because Pi-hole, xrdp and Avahi are not started in the OpenClaw image, only the Gateway port is new.  Keep the SSH
ports different if both profiles enable SSH.

## Updating

Re-deploy the same profile with the same source URL after a new image is published.  Back up
`/home/android/.openclaw` first if you have conversations or configuration you want to keep.  The image can also be
updated from inside the container with `openclaw update`.

## Service control

```bash
/etc/init.d/openclaw status
/etc/init.d/openclaw restart
tail -f ~/.openclaw/gateway.log
```

The service starts automatically at the profile's init level (2–5) and stops with the container.
