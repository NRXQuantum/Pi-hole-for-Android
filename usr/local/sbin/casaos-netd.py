#!/usr/bin/python3
"""Networking helper for Docker containers on old Android kernels.

Older Android kernels (such as the 3.10 kernel on the Galaxy J2) do not
provide the bridge/veth network modules.  Docker is therefore started with
bridge networking and iptables disabled, and containers get an isolated
network namespace containing only loopback.  Published ports are silently
ignored and containers cannot reach the network.

This daemon watches running Docker containers, attaches slirp4netns to each
non-host container's network namespace, and forwards every published port
from HostConfig.PortBindings with slirp4netns' add_hostfwd API.  Containers
get outbound TCP/UDP connectivity while each container keeps its own network
namespace, so two containers can listen on the same internal port.
"""

import errno
import fcntl
import http.client
import json
import os
import re
import signal
import socket
import stat
import struct
import subprocess
import sys
import time

DOCKER_SOCK = "/var/run/docker.sock"
SLIRP = "/usr/bin/slirp4netns"
NSENTER = "/usr/bin/nsenter"
IP_BIN = "/bin/ip"
RUN_DIR = "/run/casaos-netd"
LOG_FILE = "/var/log/casaos-netd.log"
SLIRP_LOG = "/var/log/casaos-netd-slirp.log"
TUN_DEV = "/dev/net/tun"
GUEST_ADDR = "10.0.2.100"
GUEST_CIDR = GUEST_ADDR + "/24"
SLIRP_NET = "10.0.2.0/24"
POLL_SECONDS = 2.0
SOCKET_RE = re.compile(r"net:\[(\d+)\]")
SIOCGIFADDR = 0x8915
SIOCGIFNETMASK = 0x891B

stop_requested = False
last_docker_log = 0.0


def log(message):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message))
    except OSError:
        pass


def log_throttled(message):
    global last_docker_log
    now = time.time()
    if now - last_docker_log >= 60:
        last_docker_log = now
        log(message)


class UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout=5):
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._path)
        self.sock = sock


def docker_json(path):
    conn = UnixHTTPConnection(DOCKER_SOCK)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        body = response.read()
        if response.status != 200:
            raise RuntimeError("docker API %s returned HTTP %d: %s" %
                               (path, response.status,
                                body[:200].decode("utf-8", "replace")))
        return json.loads(body.decode("utf-8"))
    finally:
        conn.close()


def ensure_tun_device():
    try:
        os.makedirs(os.path.dirname(TUN_DEV), exist_ok=True)
        try:
            info = os.stat(TUN_DEV)
            if (stat.S_ISCHR(info.st_mode) and
                    os.major(info.st_rdev) == 10 and
                    os.minor(info.st_rdev) == 200):
                return True
            os.unlink(TUN_DEV)
        except FileNotFoundError:
            pass
        os.mknod(TUN_DEV, stat.S_IFCHR | 0o660, os.makedev(10, 200))
        return True
    except OSError as exc:
        log("cannot create %s: %s" % (TUN_DEV, exc))
        return False


def cleanup_stale():
    # Kill slirp4netns processes left behind by an earlier daemon instance.
    try:
        proc_entries = os.listdir("/proc")
    except OSError:
        proc_entries = []
    for entry in proc_entries:
        if not entry.isdigit():
            continue
        pid = int(entry)
        if pid == os.getpid():
            continue
        try:
            with open("/proc/%d/cmdline" % pid, "rb") as fh:
                cmdline = fh.read()
        except OSError:
            continue
        if b"slirp4netns" in cmdline and RUN_DIR.encode() in cmdline:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
    time.sleep(0.3)
    try:
        names = os.listdir(RUN_DIR)
    except OSError:
        names = []
    for name in names:
        if name.endswith(".sock"):
            try:
                os.unlink(os.path.join(RUN_DIR, name))
            except OSError:
                pass


def netns_id(netns_link):
    match = SOCKET_RE.search(netns_link)
    if match:
        return match.group(1)
    return re.sub(r"[^0-9]", "", netns_link) or str(int(time.time() * 1000))


def normalize_host_ip(host_ip):
    host_ip = (host_ip or "").strip()
    if host_ip in ("", "0.0.0.0", "::"):
        return "0.0.0.0"
    if host_ip in ("127.0.0.1", "::ffff:127.0.0.1"):
        return "127.0.0.1"
    if ":" in host_ip:
        # The 1.2.0 hostfwd API is IPv4 only.
        return None
    return host_ip


def clean_env():
    env = dict(os.environ)
    env.pop("LD_PRELOAD", None)
    env.pop("LD_DEBUG", None)
    return env


def _iface_request(sock, name, request):
    packed = struct.pack("256s", name.encode("utf-8")[:15])
    data = fcntl.ioctl(sock.fileno(), request, packed)
    return socket.inet_ntoa(data[20:24])


def host_lan_subnets():
    """Return (address, prefix, network) for host IPv4 LAN interfaces.

    Containers reach the LAN through slirp4netns, which preserves the real
    client source address for published ports.  Applications such as Pi-hole
    (dnsmasq local-service) only accept queries from subnets configured on
    one of their own interfaces.  Giving tap0 an address from each host LAN
    subnet makes those checks succeed without hiding the real client IP.
    """
    subnets = set()
    try:
        interfaces = socket.if_nameindex()
    except OSError:
        return []
    for _, name in interfaces:
        if name == "lo":
            continue
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            addr = _iface_request(sock, name, SIOCGIFADDR)
            mask = _iface_request(sock, name, SIOCGIFNETMASK)
        except OSError:
            continue
        finally:
            sock.close()
        mask_int = struct.unpack(">I", socket.inet_aton(mask))[0]
        addr_int = struct.unpack(">I", socket.inet_aton(addr))[0]
        prefix = bin(mask_int).count("1")
        if prefix <= 0 or prefix >= 31:
            continue
        net_int = addr_int & mask_int
        net = socket.inet_ntoa(struct.pack(">I", net_int))
        if "%s/%d" % (net, prefix) == SLIRP_NET:
            continue
        subnets.add((addr, prefix, net))
    return sorted(subnets)


def nsenter_ip_output(pid, args):
    command = [NSENTER, "-t", str(pid), "-n", IP_BIN] + args
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=4,
                                env=clean_env())
        return (result.returncode,
                result.stdout.decode("utf-8", "replace"),
                result.stderr.decode("utf-8", "replace").strip())
    except Exception as exc:
        return -1, "", str(exc)


def nsenter_ip(pid, args):
    rc, _, err = nsenter_ip_output(pid, args)
    return rc, err


def tap0_ipv4_addrs(pid):
    rc, out, _ = nsenter_ip_output(pid, ["-o", "-4", "addr", "show",
                                         "dev", "tap0"])
    if rc != 0:
        return None
    addresses = set()
    for match in re.finditer(r"\binet\s+(\d+\.\d+\.\d+\.\d+)/(\d+)", out):
        addresses.add((match.group(1), int(match.group(2))))
    return addresses


def sync_lan_aliases(record, subnets):
    pid = record.get("pid")
    if not pid:
        return
    desired = {(addr, prefix): net for addr, prefix, net in subnets}
    applied = record.setdefault("aliases", {})
    errors = record.setdefault("alias_errors", set())

    # On the first pass, also remove addresses left by a previous daemon
    # instance or by a previous host network/subnet, so a changed Wi-Fi
    # network cannot keep a stale alias on tap0.
    if not record.get("aliases_scanned"):
        existing = tap0_ipv4_addrs(pid)
        if existing is not None:
            for addr, prefix in existing:
                if "%s/%d" % (addr, prefix) == GUEST_CIDR:
                    continue
                if (addr, prefix) not in desired:
                    nsenter_ip(pid, ["addr", "del", "%s/%d" % (addr, prefix),
                                     "dev", "tap0"])
            record["aliases_scanned"] = True

    for key in list(applied):
        if key not in desired:
            addr, prefix = key
            nsenter_ip(pid, ["addr", "del", "%s/%d" % (addr, prefix),
                             "dev", "tap0"])
            applied.pop(key, None)

    for (addr, prefix), net in desired.items():
        if (addr, prefix) in applied:
            continue
        rc, err = nsenter_ip(pid, ["addr", "add", "%s/%d" % (addr, prefix),
                                   "dev", "tap0"])
        if rc != 0 and "File exists" not in err:
            message = "cannot add LAN alias %s/%d (pid %d): %s" % (
                addr, prefix, pid, err or "ip failed")
            if message not in errors:
                errors.add(message)
                log(message)
            continue
        # Keep the default route through slirp's gateway; the automatically
        # created connected route would make the container ARP for LAN clients.
        nsenter_ip(pid, ["route", "del", "%s/%d" % (net, prefix),
                         "dev", "tap0"])
        applied[(addr, prefix)] = net


def start_slirp(pid, sock):
    try:
        os.unlink(sock)
    except FileNotFoundError:
        pass
    env = dict(os.environ)
    env.pop("LD_PRELOAD", None)
    env.pop("LD_DEBUG", None)
    try:
        out = open(SLIRP_LOG, "ab", buffering=0)
    except OSError:
        out = subprocess.DEVNULL
    args = [
        SLIRP,
        "--configure",
        "--netns-type=path",
        "--api-socket=" + sock,
        "/proc/%d/ns/net" % pid,
        "tap0",
    ]
    try:
        proc = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            close_fds=True,
            start_new_session=True,
            env=env,
        )
    except OSError as exc:
        log("cannot start slirp4netns for pid %d: %s" % (pid, exc))
        try:
            out.close()
        except Exception:
            pass
        return None
    if out is not subprocess.DEVNULL:
        try:
            out.close()
        except OSError:
            pass
    for _ in range(50):
        if stop_requested:
            break
        if proc.poll() is not None:
            log("slirp4netns exited for pid %d (rc=%s)" % (pid, proc.returncode))
            return None
        if os.path.exists(sock):
            return proc
        time.sleep(0.1)
    try:
        proc.terminate()
        proc.wait(timeout=1)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    log("slirp4netns did not create API socket for pid %d" % pid)
    return None


def slirp_request(sock, proto, host_ip, host_port, guest_port):
    request = {
        "execute": "add_hostfwd",
        "arguments": {
            "proto": proto,
            "host_addr": host_ip,
            "host_port": host_port,
            "guest_addr": GUEST_ADDR,
            "guest_port": guest_port,
        },
    }
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client.settimeout(3)
    try:
        client.connect(sock)
        client.sendall((json.dumps(request) + "\n").encode("utf-8"))
        data = b""
        while b"\n" not in data:
            chunk = client.recv(4096)
            if not chunk:
                break
            data += chunk
        if not data:
            return {"error": {"desc": "empty response"}}
        return json.loads(data.decode("utf-8", "replace").splitlines()[0])
    except (OSError, ValueError) as exc:
        return {"error": {"desc": str(exc)}}
    finally:
        client.close()


def add_forward(sock, proto, host_ip, host_port, guest_port, label):
    response = slirp_request(sock, proto, host_ip, host_port, guest_port)
    if "error" in response:
        reason = (response.get("error") or {}).get("desc", "unknown error")
        log("port forward failed %s -> %s:%d/%s for %s: %s" %
            ("%s:%d/%s" % (host_ip, host_port, proto),
             GUEST_ADDR, guest_port, proto, label, reason))
        return False
    return True


def fix_resolv_conf(paths):
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                content = fh.read()
            if "127.0.0.11" not in content:
                continue
            new_content = re.sub(r"(?m)^nameserver\s+127\.0\.0\.11\b",
                                 "nameserver 10.0.2.3", content)
            if new_content != content:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(new_content)
        except OSError:
            pass


def stop_client(record):
    sock = record.get("sock")
    proc = record.get("proc")
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
                proc.wait(timeout=1)
            except Exception:
                pass
    if sock:
        try:
            os.unlink(sock)
        except OSError:
            pass


def collect_containers():
    try:
        containers = docker_json("/containers/json?all=0")
    except Exception as exc:
        log_throttled("waiting for docker: %s" % exc)
        return None
    groups = {}
    for item in containers or []:
        cid = item.get("Id")
        if not cid:
            continue
        try:
            info = docker_json("/containers/%s/json" % cid)
        except Exception:
            continue
        state = info.get("State") or {}
        if not state.get("Running"):
            continue
        try:
            pid = int(state.get("Pid") or 0)
        except (TypeError, ValueError):
            pid = 0
        if pid <= 0:
            continue
        try:
            netns = os.readlink("/proc/%d/ns/net" % pid)
        except OSError:
            continue
        hostcfg = info.get("HostConfig") or {}
        mode = (hostcfg.get("NetworkMode") or "").strip()
        if mode in ("host", "none") or mode.startswith("container:"):
            continue
        if netns == self_netns:
            continue
        name = info.get("Name") or cid[:12]
        group = groups.get(netns)
        if group is None:
            group = {
                "pid": pid,
                "names": [],
                "ports": set(),
                "resolv": set(),
            }
            groups[netns] = group
        group["names"].append(name.lstrip("/"))
        bindings = hostcfg.get("PortBindings") or {}
        for key, entries in bindings.items():
            try:
                container_port, proto = key.split("/", 1)
                guest_port = int(container_port)
            except (ValueError, AttributeError):
                continue
            proto = proto.lower()
            if proto not in ("tcp", "udp"):
                continue
            for entry in entries or []:
                host_port_raw = entry.get("HostPort")
                try:
                    host_port = int(host_port_raw)
                except (TypeError, ValueError):
                    continue
                if host_port <= 0:
                    continue
                host_ip = normalize_host_ip(entry.get("HostIp"))
                if host_ip is None:
                    log("skipping IPv6-only port binding %s for %s" %
                        (key, name))
                    continue
                group["ports"].add((proto, host_ip, host_port, guest_port))
        resolv_path = info.get("ResolvConfPath")
        if resolv_path:
            group["resolv"].add(resolv_path)
    return groups


def handle_signal(signum, frame):
    global stop_requested
    stop_requested = True


def main():
    global self_netns
    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    os.makedirs(RUN_DIR, exist_ok=True)
    try:
        self_netns = os.readlink("/proc/self/ns/net")
    except OSError:
        self_netns = ""
    ensure_tun_device()
    cleanup_stale()
    active = {}
    failures = {}
    log("casaos-netd started")
    while not stop_requested:
        if not ensure_tun_device():
            time.sleep(5)
            continue
        groups = collect_containers()
        if groups is None:
            time.sleep(POLL_SECONDS)
            continue
        # Stop helpers whose container/netns disappeared or whose slirp died.
        for netns, record in list(active.items()):
            proc = record.get("proc")
            if netns not in groups or proc is None or proc.poll() is not None:
                stop_client(record)
                active.pop(netns, None)
                log("detached networking from %s" % record.get("label"))
        for netns, group in groups.items():
            if netns in active:
                continue
            now = time.time()
            if failures.get(netns, 0) > now:
                continue
            label = ",".join(group["names"]) or netns
            sock = os.path.join(RUN_DIR, "net-%s.sock" % netns_id(netns))
            proc = start_slirp(group["pid"], sock)
            if proc is None:
                failures[netns] = now + 5
                continue
            failures.pop(netns, None)
            fix_resolv_conf(group["resolv"])
            forwarded = 0
            seen_udp_guests = set()
            for proto, host_ip, host_port, guest_port in sorted(group["ports"]):
                # libslirp matches incoming UDP replies to host forwards by the
                # guest source port alone, so two host ports forwarded to the
                # same guest UDP port would deliver replies with the wrong
                # source port.  Keep the first mapping only.
                if proto == "udp" and guest_port in seen_udp_guests:
                    log("skipping duplicate UDP forward %s:%d -> %d for %s" %
                        (host_ip, host_port, guest_port, label))
                    continue
                if add_forward(sock, proto, host_ip, host_port, guest_port,
                               label):
                    forwarded += 1
                    if proto == "udp":
                        seen_udp_guests.add(guest_port)
            record = {
                "sock": sock,
                "proc": proc,
                "label": label,
                "pid": group["pid"],
                "aliases": {},
                "alias_errors": set(),
            }
            active[netns] = record
            log("attached networking to %s (pid %d, %d/%d ports)" %
                (label, group["pid"], forwarded, len(group["ports"])))
        subnets = host_lan_subnets()
        for netns, record in active.items():
            group = groups.get(netns)
            if group:
                record["pid"] = group["pid"]
                sync_lan_aliases(record, subnets)
        time.sleep(POLL_SECONDS)
    for record in list(active.values()):
        stop_client(record)
    log("casaos-netd stopped")


if __name__ == "__main__":
    main()
