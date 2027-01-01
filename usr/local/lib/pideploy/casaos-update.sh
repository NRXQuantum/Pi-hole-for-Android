#!/bin/bash
#
# CasaOS updater for Pi Deploy's systemd-less (SysV init) Android chroot.
#
# Upstream CasaOS assumes systemd for service management and for several
# migration checks.  This script keeps the official package download,
# migration and setup flow, but:
#   * manages services through /etc/init.d/casaos instead of systemctl,
#   * passes -f to the app-management migration tool so it skips its
#     direct /run/systemd/private check,
#   * removes systemctl calls from the package setup scripts,
#   * restores the local update.sh wrapper after the upstream package
#     overwrites /usr/share/casaos/shell/update.sh.
#
# The UI calls this script through /etc/casaos/casaos.conf:
#   UpdateUrl = file:///usr/local/lib/pideploy/casaos-update.sh
#
set -u

export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
unset LD_PRELOAD LD_DEBUG

readonly CASAOS_VERSION="v0.4.15"
readonly UPGRADE_PATH="/var/log/casaos"
readonly UPGRADE_FILE="${UPGRADE_PATH}/upgrade.log"
readonly TMP_ROOT="/tmp/casaos-installer"
readonly UPDATE_URL="file:///usr/local/lib/pideploy/casaos-update.sh"
readonly UPDATE_WRAPPER="/usr/share/casaos/shell/update.sh"
readonly UNINSTALL_URL="https://get.casaos.io/uninstall.sh"
readonly UNINSTALL_PATH="/usr/bin/casaos-uninstall"

mkdir -p "${UPGRADE_PATH}" 2>/dev/null || true
: >> "${UPGRADE_FILE}" 2>/dev/null || true

Show() {
	case "$1" in
		0) echo "- OK $2" | tee -a "${UPGRADE_FILE}" ;;
		1) echo "- FAILED $2" | tee -a "${UPGRADE_FILE}" ;;
		2) echo "- INFO $2" | tee -a "${UPGRADE_FILE}" ;;
		3) echo "- NOTICE $2" | tee -a "${UPGRADE_FILE}" ;;
	esac
}

TMP_DIR=""
STARTED=0

cleanup() {
	if [ -n "${TMP_DIR}" ] && [ -d "${TMP_DIR}" ]; then
		rm -rf "${TMP_DIR}" 2>/dev/null || true
	fi
}

fail() {
	Show 1 "$1"
	cleanup
	# If the update failed before the new services came up, try to bring the
	# existing installation back so the UI becomes reachable again.
	if [ "${STARTED}" -eq 0 ]; then
		/etc/init.d/casaos start >/dev/null 2>&1 || true
	fi
	exit 1
}

notify_failure() {
	trap - ERR
	fail "$1"
}

trap 'notify_failure "Update interrupted"' INT TERM

install_rclone() {
	if [ -x /usr/bin/rclone ] || command -v rclone >/dev/null 2>&1; then
		Show 2 "rclone already installed."
		return 0
	fi

	local zip="${TMP_DIR}/rclone.zip"
	local dir="${TMP_DIR}/rclone"
	local url="https://downloads.rclone.org/v1.61.1/rclone-v1.61.1-linux-${RCLONE_ARCH}.zip"

	Show 2 "Installing rclone v1.61.1 (${RCLONE_ARCH})..."
	if ! curl -fL --retry 3 --connect-timeout 15 -o "${zip}" "${url}" >>"${UPGRADE_FILE}" 2>&1; then
		Show 3 "Could not download rclone; CasaOS will still be updated without it."
		return 0
	fi
	mkdir -p "${dir}" || return 0
	if ! unzip -q -o "${zip}" -d "${dir}" >>"${UPGRADE_FILE}" 2>&1; then
		Show 3 "Could not extract rclone; CasaOS will still be updated without it."
		return 0
	fi
	local bin
	bin=$(find "${dir}" -type f -name rclone | head -n 1)
	if [ -n "${bin}" ] && [ -f "${bin}" ]; then
		if install -m 0755 "${bin}" /usr/bin/rclone; then
			Show 0 "rclone v1.61.1 installed."
		else
			Show 3 "Could not install rclone; CasaOS will still be updated without it."
		fi
	else
		Show 3 "rclone binary not found in archive; continuing without it."
	fi
	return 0
}

patch_casaos_conf() {
	local conf=/etc/casaos/casaos.conf
	[ -f "${conf}" ] || return 0

	if grep -qE '^[[:space:]]*UpdateUrl[[:space:]]*=' "${conf}"; then
		sed -i -E "s#^[[:space:]]*UpdateUrl[[:space:]]*=.*#UpdateUrl = ${UPDATE_URL}#" "${conf}" || true
	elif grep -q '^\[server\]' "${conf}"; then
		sed -i "/^\\[server\\]/a UpdateUrl = ${UPDATE_URL}" "${conf}" || true
	else
		printf '\n[server]\nUpdateUrl = %s\n' "${UPDATE_URL}" >> "${conf}" || true
	fi
}

restore_update_wrapper() {
	mkdir -p "$(dirname "${UPDATE_WRAPPER}")" 2>/dev/null || true
	cat > "${UPDATE_WRAPPER}" <<'WRAPPER'
#!/bin/sh
exec /usr/local/lib/pideploy/casaos-update.sh "$@"
WRAPPER
	chmod 0755 "${UPDATE_WRAPPER}" 2>/dev/null || true
}

patch_appstore_conf() {
	local conf=/etc/casaos/app-management.conf
	[ -f "${conf}" ] || return 0
	# The upstream v0.4.x sample includes a dead big-bear repository URL.
	sed -i '/big-bear-casaos/d' "${conf}" 2>/dev/null || true
	if ! grep -qE '^[[:space:]]*appstore[[:space:]]*=' "${conf}"; then
		if grep -q '^\[server\]' "${conf}"; then
			sed -i '/^\[server\]/a appstore = https://casaos.app/store/main.zip' "${conf}" || true
		else
			printf '\n[server]\nappstore = https://casaos.app/store/main.zip\n' >> "${conf}" || true
		fi
	fi
}

# --- Step 1: architecture -----------------------------------------------------
case "$(uname -m)" in
	armv7l|armv7*) TARGET_ARCH="arm-7"; RCLONE_ARCH="arm-v7" ;;
	aarch64|arm64) TARGET_ARCH="arm64"; RCLONE_ARCH="arm64" ;;
	x86_64|amd64)  TARGET_ARCH="amd64"; RCLONE_ARCH="amd64" ;;
	*) fail "Unsupported or unknown architecture: $(uname -m)" ;;
esac
Show 0 "Your hardware architecture is : $(uname -m)"

# Pin the package set currently published by the official installer
# (https://get.casaos.io/, installer v0.4.16), which is CasaOS v0.4.15.
CASA_PACKAGES=(
	"https://github.com/IceWhaleTech/CasaOS-Gateway/releases/download/v0.4.9-alpha4/linux-${TARGET_ARCH}-casaos-gateway-v0.4.9-alpha4.tar.gz"
	"https://github.com/IceWhaleTech/CasaOS-MessageBus/releases/download/v0.4.4-3-alpha2/linux-${TARGET_ARCH}-casaos-message-bus-v0.4.4-3-alpha2.tar.gz"
	"https://github.com/IceWhaleTech/CasaOS-UserService/releases/download/v0.4.8/linux-${TARGET_ARCH}-casaos-user-service-v0.4.8.tar.gz"
	"https://github.com/IceWhaleTech/CasaOS-LocalStorage/releases/download/v0.4.4/linux-${TARGET_ARCH}-casaos-local-storage-v0.4.4.tar.gz"
	"https://github.com/IceWhaleTech/CasaOS-AppManagement/releases/download/v0.4.10-alpha2/linux-${TARGET_ARCH}-casaos-app-management-v0.4.10-alpha2.tar.gz"
	"https://github.com/IceWhaleTech/CasaOS/releases/download/${CASAOS_VERSION}/linux-${TARGET_ARCH}-casaos-${CASAOS_VERSION}.tar.gz"
	"https://github.com/IceWhaleTech/CasaOS-CLI/releases/download/v0.4.4-3-alpha1/linux-${TARGET_ARCH}-casaos-cli-v0.4.4-3-alpha1.tar.gz"
	"https://github.com/IceWhaleTech/CasaOS-UI/releases/download/v0.4.25/linux-all-casaos-v0.4.25.tar.gz"
	"https://github.com/IceWhaleTech/CasaOS-AppStore/releases/download/v0.4.5/linux-all-appstore-v0.4.5.tar.gz"
)

# --- Step 2: download and extract packages ------------------------------------
mkdir -p "${TMP_ROOT}" || fail "Failed to create temporary directory"
TMP_DIR=$(mktemp -d -p "${TMP_ROOT}" 2>/dev/null) || fail "Failed to create temporary directory"

pushd "${TMP_DIR}" >/dev/null || fail "Failed to enter temporary directory"
for PACKAGE in "${CASA_PACKAGES[@]}"; do
	Show 2 "Downloading ${PACKAGE}..."
	PACKAGE_FILE=$(basename "${PACKAGE}")
	curl -fL --retry 3 --connect-timeout 15 -o "${PACKAGE_FILE}" "${PACKAGE}" >>"${UPGRADE_FILE}" 2>&1 || {
		popd >/dev/null
		fail "Failed to download package"
	}
done

for PACKAGE_FILE in linux-*.tar.gz; do
	[ -f "${PACKAGE_FILE}" ] || continue
	Show 2 "Extracting ${PACKAGE_FILE}..."
	tar zxf "${PACKAGE_FILE}" >>"${UPGRADE_FILE}" 2>&1 || {
		popd >/dev/null
		fail "Failed to extract package"
	}
done
popd >/dev/null || fail "Failed to leave temporary directory"

BUILD_DIR=$(realpath -e "${TMP_DIR}/build" 2>/dev/null) || fail "Failed to find build directory"
SYSROOT_DIR=$(realpath -e "${BUILD_DIR}/sysroot" 2>/dev/null) || fail "Failed to find sysroot directory"
MIGRATION_SCRIPT_DIR=$(realpath -e "${BUILD_DIR}/scripts/migration/script.d" 2>/dev/null) || fail "Failed to find migration script directory"
SETUP_SCRIPT_DIR=$(realpath -e "${BUILD_DIR}/scripts/setup/script.d" 2>/dev/null) || fail "Failed to find setup script directory"

# --- Step 3: stop services and run migrations ---------------------------------
Show 2 "Stopping CasaOS services..."
/etc/init.d/casaos stop >>"${UPGRADE_FILE}" 2>&1 || Show 3 "Failed to stop one or more CasaOS services."

for MIGRATION_SCRIPT in "${MIGRATION_SCRIPT_DIR}"/*.sh; do
	[ -f "${MIGRATION_SCRIPT}" ] || continue
	Show 2 "Running ${MIGRATION_SCRIPT}..."
	# The v0.4.0-alpha7 app-management migration tool checks systemd state
	# directly via /run/systemd/private unless -f is supplied.  Other tools
	# work through the bundled systemctl shim, so only patch this one.
	if [ "$(basename "${MIGRATION_SCRIPT}")" = "06-migrate-app-management.sh" ]; then
		sed -i 's#^\([[:space:]]*\)${MIGRATION_TOOL_PATH}$#\1${MIGRATION_TOOL_PATH} -f#' "${MIGRATION_SCRIPT}" || true
	fi
	bash "${MIGRATION_SCRIPT}" >>"${UPGRADE_FILE}" 2>&1 || fail "Failed to run migration script"
done

# --- Step 4: install sysroot --------------------------------------------------
Show 2 "Installing CasaOS..."
MANIFEST_FILE="${SYSROOT_DIR}/var/lib/casaos/manifest"
mkdir -p "$(dirname "${MANIFEST_FILE}")" || fail "Failed to create manifest directory"
: > "${MANIFEST_FILE}" || fail "Failed to create manifest file"
find "${SYSROOT_DIR}" -type f | cut -c "${#SYSROOT_DIR}"- | cut -c 2- | tee "${MANIFEST_FILE}" >/dev/null || fail "Failed to create manifest file"

cp -rf "${SYSROOT_DIR}"/* / >>"${UPGRADE_FILE}" 2>&1 || fail "Failed to install CasaOS"

# --- Step 5: setup scripts (without systemd) ----------------------------------
# Remove direct systemctl calls from the updater's temporary setup scripts.
# Config files are still initialized by those scripts.
find "${BUILD_DIR}/scripts/setup" -type f -name '*.sh' -exec \
	sed -i -E '/^[[:space:]]*systemctl([[:space:]]|$)/d' {} + 2>/dev/null || true

for SETUP_SCRIPT in "${SETUP_SCRIPT_DIR}"/*.sh; do
	[ -f "${SETUP_SCRIPT}" ] || continue
	Show 2 "Running ${SETUP_SCRIPT}..."
	bash "${SETUP_SCRIPT}" >>"${UPGRADE_FILE}" 2>&1 || fail "Failed to run setup script"
done

# Make sure every config file exists even if a package's setup script layout
# changes in the future.
for pair in "gateway.ini:gateway.ini.sample" \
	"user-service.conf:user-service.conf.sample" \
	"casaos.conf:casaos.conf.sample" \
	"local-storage.conf:local-storage.conf.sample" \
	"message-bus.conf:message-bus.conf.sample" \
	"app-management.conf:app-management.conf.sample"; do
	cfg="${pair%%:*}"
	sample="${pair##*:}"
	if [ ! -f "/etc/casaos/${cfg}" ] && [ -f "/etc/casaos/${sample}" ]; then
		cp -f "/etc/casaos/${sample}" "/etc/casaos/${cfg}" || true
	fi
done

patch_casaos_conf
patch_appstore_conf
restore_update_wrapper

UI_EVENTS_REG_SCRIPT=/etc/casaos/start.d/register-ui-events.sh
if [ -f "${UI_EVENTS_REG_SCRIPT}" ]; then
	chmod 0755 "${UI_EVENTS_REG_SCRIPT}" 2>/dev/null || true
fi

# Download the matching uninstall helper (optional; do not fail the update if
# the network hiccups here).
if curl -fsSL --retry 2 --connect-timeout 15 "${UNINSTALL_URL}" -o "${TMP_DIR}/casaos-uninstall" >>"${UPGRADE_FILE}" 2>&1; then
	install -m 0755 "${TMP_DIR}/casaos-uninstall" "${UNINSTALL_PATH}" || true
else
	Show 3 "Could not download uninstall script; continuing."
fi

install_rclone

# --- Step 6: start services ---------------------------------------------------
Show 2 "Starting CasaOS services..."
if /etc/init.d/casaos start >>"${UPGRADE_FILE}" 2>&1; then
	STARTED=1
else
	fail "Failed to start CasaOS services"
fi

sleep 2
if ! /etc/init.d/casaos status >>"${UPGRADE_FILE}" 2>&1; then
	Show 3 "One or more CasaOS services did not report running; check /var/log/casaos/."
fi

cleanup
Show 0 "CasaOS upgrade successfully"
exit 0
