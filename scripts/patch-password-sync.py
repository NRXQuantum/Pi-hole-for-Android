#!/usr/bin/env python3
"""Keep the profile's User password and the container password in sync.

The container file ``/etc/default/pideploy-password`` is the canonical
plaintext copy.  The image ships a small PAM module (``pam_pideploy.so``) that
rewrites this file whenever ``passwd`` or ``chpasswd`` changes the Linux
password from a terminal.  A bind mount maps the file onto
``files/run/container-password`` so the Android app can read it directly.

* Opening/resuming Properties reads the shared file and updates the
  ``user_password`` preference (and summary) to the container's real password.
* Leaving Properties dumps the profile and runs ``cli.sh password``, which
  writes the edited password into the container and updates ``/etc/shadow``
  immediately, even if the container is stopped.
"""

import pathlib
import sys

base = pathlib.Path(sys.argv[1])
smali = base / "smali_classes2/com/desktopecho/pideploy"


def replace_once(path, old, new, label):
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


# --- remove the 8-character UI limit on User password --------------------
properties = base / "res/xml/properties.xml"
text = properties.read_text(encoding="utf-8")
old = 'android:maxLength="8" '
if old not in text:
    if 'android:key="user_password"' not in text or 'android:maxLength' in text:
        raise SystemExit("properties.xml: unexpected user_password entry")
else:
    properties.write_text(text.replace(old, "", 1), encoding="utf-8")

# --- PropertiesFragment: refresh from the container on resume -------------
frag = smali / "fragment/PropertiesFragment.smali"

replace_once(
    frag,
    '''.method public onResume()V
    .locals 1

    .line 61
    invoke-super {p0}, Landroidx/preference/PreferenceFragmentCompat;->onResume()V

    .line 62
    invoke-virtual {p0}, Lcom/desktopecho/pideploy/fragment/PropertiesFragment;->getPreferenceScreen()Landroidx/preference/PreferenceScreen;

    move-result-object v0

    invoke-virtual {v0}, Landroidx/preference/PreferenceScreen;->getSharedPreferences()Landroid/content/SharedPreferences;

    move-result-object v0

    invoke-interface {v0, p0}, Landroid/content/SharedPreferences;->registerOnSharedPreferenceChangeListener(Landroid/content/SharedPreferences$OnSharedPreferenceChangeListener;)V

    .line 63
    return-void
.end method''',
    '''.method private syncUserPasswordFromContainer()V
    .locals 4

    :try_start_0
    invoke-virtual {p0}, Lcom/desktopecho/pideploy/fragment/PropertiesFragment;->getContext()Landroid/content/Context;

    move-result-object v0

    if-nez v0, :cond_0

    return-void

    :cond_0
    invoke-static {v0}, Lcom/desktopecho/pideploy/PrefStore;->getEnvDir(Landroid/content/Context;)Ljava/lang/String;

    move-result-object v0

    new-instance v1, Ljava/io/File;

    new-instance v2, Ljava/lang/StringBuilder;

    invoke-direct {v2}, Ljava/lang/StringBuilder;-><init>()V

    invoke-virtual {v2, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v0, "/run/container-password"

    invoke-virtual {v2, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-direct {v1, v0}, Ljava/io/File;-><init>(Ljava/lang/String;)V

    invoke-virtual {v1}, Ljava/io/File;->exists()Z

    move-result v0

    if-nez v0, :cond_1

    return-void

    :cond_1
    new-instance v0, Ljava/io/BufferedReader;

    new-instance v2, Ljava/io/FileReader;

    invoke-direct {v2, v1}, Ljava/io/FileReader;-><init>(Ljava/io/File;)V

    invoke-direct {v0, v2}, Ljava/io/BufferedReader;-><init>(Ljava/io/Reader;)V

    invoke-virtual {v0}, Ljava/io/BufferedReader;->readLine()Ljava/lang/String;

    move-result-object v1

    invoke-virtual {v0}, Ljava/io/BufferedReader;->close()V

    if-nez v1, :cond_2

    return-void

    :cond_2
    invoke-virtual {v1}, Ljava/lang/String;->trim()Ljava/lang/String;

    move-result-object v1

    invoke-virtual {v1}, Ljava/lang/String;->isEmpty()Z

    move-result v0

    if-eqz v0, :cond_3

    return-void

    :cond_3
    const-string v0, "user_password"

    invoke-virtual {p0, v0}, Lcom/desktopecho/pideploy/fragment/PropertiesFragment;->findPreference(Ljava/lang/CharSequence;)Landroidx/preference/Preference;

    move-result-object v0

    check-cast v0, Landroidx/preference/EditTextPreference;

    if-nez v0, :cond_4

    return-void

    :cond_4
    invoke-virtual {v0}, Landroidx/preference/EditTextPreference;->getText()Ljava/lang/String;

    move-result-object v2

    invoke-virtual {v1, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v2

    if-nez v2, :cond_5

    invoke-virtual {v0, v1}, Landroidx/preference/EditTextPreference;->setText(Ljava/lang/String;)V

    :cond_5
    invoke-virtual {v0}, Landroidx/preference/EditTextPreference;->getText()Ljava/lang/String;

    move-result-object v2

    invoke-virtual {v0, v2}, Landroidx/preference/Preference;->setSummary(Ljava/lang/CharSequence;)V

    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0

    return-void

    :catch_0
    move-exception v0

    return-void
.end method

.method public onResume()V
    .locals 1

    .line 61
    invoke-super {p0}, Landroidx/preference/PreferenceFragmentCompat;->onResume()V

    .line 62
    invoke-virtual {p0}, Lcom/desktopecho/pideploy/fragment/PropertiesFragment;->getPreferenceScreen()Landroidx/preference/PreferenceScreen;

    move-result-object v0

    invoke-virtual {v0}, Landroidx/preference/PreferenceScreen;->getSharedPreferences()Landroid/content/SharedPreferences;

    move-result-object v0

    invoke-interface {v0, p0}, Landroid/content/SharedPreferences;->registerOnSharedPreferenceChangeListener(Landroid/content/SharedPreferences$OnSharedPreferenceChangeListener;)V

    invoke-direct {p0}, Lcom/desktopecho/pideploy/fragment/PropertiesFragment;->syncUserPasswordFromContainer()V

    .line 63
    return-void
.end method''',
    "PropertiesFragment.onResume password sync",
)

# --- PropertiesActivity: push edited password to the container -------------
activity = smali / "activity/PropertiesActivity.smali"
replace_once(
    activity,
    '''.method protected onPause()V
    .locals 0

    .line 47
    invoke-super {p0}, Landroidx/appcompat/app/AppCompatActivity;->onPause()V

    .line 50
    invoke-static {p0}, Lcom/desktopecho/pideploy/PrefStore;->dumpProperties(Landroid/content/Context;)Z

    .line 51
    return-void
.end method''',
    '''.method protected onPause()V
    .locals 2

    .line 47
    invoke-super {p0}, Landroidx/appcompat/app/AppCompatActivity;->onPause()V

    .line 50
    invoke-static {p0}, Lcom/desktopecho/pideploy/PrefStore;->dumpProperties(Landroid/content/Context;)Z

    const-string v0, "password"

    const/4 v1, 0x0

    invoke-static {p0, v0, v1}, Lcom/desktopecho/pideploy/EnvUtils;->execService(Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;)V

    .line 51
    return-void
.end method''',
    "PropertiesActivity.onPause password apply",
)

# --- cli.sh: shared canonical file, bind mount, PAM install, command -------
cli = base / "assets/env/cli.sh"

replace_once(
    cli,
    '''# Hand the configured password to the image's first-boot script and apply it
# after start (so changing User password in Properties takes effect on the
# next start without waiting for another first boot).
configure_credentials()
{
    rm -f "${CHROOT_DIR}/etc/default/pideploy-password" 2>/dev/null
    [ -n "${USER_PASSWORD}" ] || return 0
    [ -n "${USER_NAME}" ] || USER_NAME="android"
    mkdir -p "${CHROOT_DIR}/etc/default" 2>/dev/null
    printf '%s\\n' "${USER_PASSWORD}" > "${CHROOT_DIR}/etc/default/pideploy-password" 2>/dev/null
    chmod 600 "${CHROOT_DIR}/etc/default/pideploy-password" 2>/dev/null
    local init="${CHROOT_DIR}/etc/init.d/android-raspbian"
    if [ -f "${init}" ] && ! grep -q 'pideploy-password' "${init}" 2>/dev/null; then
        # '#' is the sed delimiter because the replacement contains '||'.
        sed -i 's#PASSWORD=$(xkcdpass -C first -n 4 -d-)#PASSWORD=$(cat /etc/default/pideploy-password 2>/dev/null || xkcdpass -C first -n 4 -d-)#' "${init}" 2>/dev/null
    fi
}

apply_credentials()
{
    [ -n "${USER_PASSWORD}" ] || return 0
    [ -n "${USER_NAME}" ] || USER_NAME="android"
    printf '%s:%s\\n' "${USER_NAME}" "${USER_PASSWORD}" | chroot_exec -u root chpasswd >/dev/null 2>&1
    return 0
}
''',
    '''# --- container password synchronization -----------------------------------
# The container file /etc/default/pideploy-password is the canonical plaintext
# password.  A copy is kept in files/run/container-password (readable by the
# app) and bind-mounted over the container path while it is mounted.  PAM
# captures terminal changes through pam_pideploy.so.
credentials_shared_file()
{
    echo "${ENV_DIR%/}/run/container-password"
}

credentials_root()
{
    if container_mounted; then
        echo "${CHROOT_DIR%/}"
        return 0
    fi
    case "${TARGET_TYPE:-directory}" in
    file|partition)
        return 1
    ;;
    esac
    local target="${TARGET_PATH%/}"
    local base="${ENV_DIR:-$(pwd)}"
    case "${target}" in
    /*) ;;
    *) target="${base%/}/${target#./}" ;;
    esac
    [ -n "${target}" ] && [ -d "${target}" ] && [ -e "${target}/etc/passwd" ] || return 1
    echo "${target%/}"
}

credentials_ensure_shared()
{
    local shared=$(credentials_shared_file)
    local owner
    mkdir -p "${shared%/*}" 2>/dev/null || true
    if [ ! -e "${shared}" ]; then
        : > "${shared}" 2>/dev/null || return 1
    fi
    owner=$(ls -nd "${ENV_DIR}" 2>/dev/null | awk '{print $3":"$4}')
    [ -n "${owner}" ] && chown "${owner}" "${shared}" 2>/dev/null || true
    chmod 644 "${shared}" 2>/dev/null || true
    return 0
}

credentials_write()
{
    local file="$1"
    local value="$2"
    local mode="${3:-600}"
    mkdir -p "${file%/*}" 2>/dev/null || true
    [ -n "${value}" ] || return 1
    # Rewrite in place: the file may be bind-mounted into the container and
    # replacing the inode would detach the mount from the shared copy.
    printf '%s\\n' "${value}" > "${file}" 2>/dev/null || return 1
    chmod "${mode}" "${file}" 2>/dev/null || true
    return 0
}

credentials_shared_write()
{
    local value="$1"
    local shared=$(credentials_shared_file)
    credentials_ensure_shared || return 1
    credentials_write "${shared}" "${value}" 644 || return 1
    return 0
}

credentials_read_shared()
{
    local shared=$(credentials_shared_file)
    local value
    [ -s "${shared}" ] || return 1
    value=$(head -n 1 "${shared}" 2>/dev/null)
    [ -n "${value}" ] || return 1
    printf '%s' "${value}"
}

credentials_install_pam()
{
    local root="$1"
    local libdir=""
    local arch=""
    if [ -d "${root}/usr/lib/arm-linux-gnueabihf/security" ]; then
        libdir="${root}/usr/lib/arm-linux-gnueabihf/security"
        arch="armhf"
    elif [ -d "${root}/usr/lib/aarch64-linux-gnu/security" ]; then
        libdir="${root}/usr/lib/aarch64-linux-gnu/security"
        arch="arm64"
    else
        return 0
    fi
    local src="${ENV_DIR%/}/lib/pam/${arch}/pam_pideploy.so"
    if [ ! -s "${libdir}/pam_pideploy.so" ] && [ -s "${src}" ]; then
        cp -f "${src}" "${libdir}/pam_pideploy.so" 2>/dev/null || true
        chmod 644 "${libdir}/pam_pideploy.so" 2>/dev/null || true
    fi
    [ -s "${libdir}/pam_pideploy.so" ] || return 0
    local conf="${root}/etc/pam.d/common-password"
    if [ -f "${conf}" ] && ! grep -q 'pam_pideploy.so' "${conf}" 2>/dev/null; then
        printf '\\npassword\\toptional\\t\\t\\tpam_pideploy.so\\n' >> "${conf}" 2>/dev/null || true
    fi
    return 0
}

credentials_apply_shadow()
{
    local root="$1"
    local user="$2"
    local password="$3"
    [ -n "${user}" ] || user="android"
    [ -n "${password}" ] || return 0
    local passwd_bin=""
    if [ -x "${root}/usr/sbin/chpasswd" ]; then
        passwd_bin="/usr/sbin/chpasswd"
    elif [ -x "${root}/usr/bin/chpasswd" ]; then
        passwd_bin="/usr/bin/chpasswd"
    elif [ -x "${root}/sbin/chpasswd" ]; then
        passwd_bin="/sbin/chpasswd"
    else
        return 0
    fi
    printf '%s:%s\\n' "${user}" "${password}" | \\
        PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \\
        chroot "${root}" "${passwd_bin}" >/dev/null 2>&1 || true
    return 0
}

credentials_bind()
{
    local root="$1"
    local shared=$(credentials_shared_file)
    local target="${root}/etc/default/pideploy-password"
    container_mounted || return 0
    [ "${root%/}" = "${CHROOT_DIR%/}" ] || return 0
    is_mounted "${target}" && return 0
    credentials_ensure_shared || return 0
    mkdir -p "${root}/etc/default" 2>/dev/null || true
    [ -e "${target}" ] || : > "${target}" 2>/dev/null || true
    mount -o bind "${shared}" "${target}" >/dev/null 2>&1 || true
    return 0
}

credentials_prepare()
{
    local root
    root=$(credentials_root) || return 0
    local shared=$(credentials_shared_file)
    local rootfile="${root}/etc/default/pideploy-password"
    local canonical=""

    canonical=$(credentials_read_shared) || true
    if [ -z "${canonical}" ] && [ -s "${rootfile}" ]; then
        canonical=$(head -n 1 "${rootfile}" 2>/dev/null)
    fi
    [ -n "${canonical}" ] || canonical="${USER_PASSWORD}"

    credentials_ensure_shared || true
    if [ -n "${canonical}" ]; then
        credentials_shared_write "${canonical}" || true
        if ! is_mounted "${rootfile}"; then
            credentials_write "${rootfile}" "${canonical}" 600 || true
        fi
    fi
    credentials_install_pam "${root}"
    credentials_bind "${root}"

    local init="${root}/etc/init.d/android-raspbian"
    if [ -f "${init}" ] && ! grep -q 'pideploy-password' "${init}" 2>/dev/null; then
        # '#' is the sed delimiter because the replacement contains '||'.
        sed -i 's#PASSWORD=$(xkcdpass -C first -n 4 -d-)#PASSWORD=$(cat /etc/default/pideploy-password 2>/dev/null || xkcdpass -C first -n 4 -d-)#' "${init}" 2>/dev/null
    fi
    if [ -n "${canonical}" ]; then
        credentials_apply_shadow "${root}" "${USER_NAME:-android}" "${canonical}"
    fi
    return 0
}

configure_credentials()
{
    credentials_prepare
}

apply_credentials()
{
    local root
    root=$(credentials_root) || return 0
    local canonical=""
    canonical=$(credentials_read_shared) || true
    [ -n "${canonical}" ] || canonical="${USER_PASSWORD}"
    [ -n "${canonical}" ] || return 0
    local rootfile="${root}/etc/default/pideploy-password"
    if ! is_mounted "${rootfile}"; then
        credentials_write "${rootfile}" "${canonical}" 600 || true
    fi
    credentials_apply_shadow "${root}" "${USER_NAME:-android}" "${canonical}"
    return 0
}

sync_password()
{
    [ -n "${USER_PASSWORD}" ] || return 0
    local root
    root=$(credentials_root) || return 0
    credentials_shared_write "${USER_PASSWORD}" || true
    local rootfile="${root}/etc/default/pideploy-password"
    if ! is_mounted "${rootfile}"; then
        credentials_write "${rootfile}" "${USER_PASSWORD}" 600 || true
    fi
    credentials_install_pam "${root}"
    credentials_bind "${root}"
    credentials_apply_shadow "${root}" "${USER_NAME:-android}" "${USER_PASSWORD}"
    return 0
}
''',
    "cli.credentials helpers",
)

replace_once(
    cli,
    '''        container_mount root proc sys dev shm pts fd tty tun binfmt_misc
''',
    '''        container_mount root proc sys dev shm pts fd tty tun binfmt_misc credentials
''',
    "cli.container_mount credentials",
)

replace_once(
    cli,
    '''    binfmt_misc)
        multiarch_support || return 0
        local binfmt_dir="/proc/sys/fs/binfmt_misc"
        if ! is_mounted "${binfmt_dir}" ; then
            msg -n "${binfmt_dir} ... "
            mount -t binfmt_misc binfmt_misc "${binfmt_dir}"
            is_ok "fail" "done"
        fi
    ;;
    esac

    return 0
}

container_mount()''',
    '''    binfmt_misc)
        multiarch_support || return 0
        local binfmt_dir="/proc/sys/fs/binfmt_misc"
        if ! is_mounted "${binfmt_dir}" ; then
            msg -n "${binfmt_dir} ... "
            mount -t binfmt_misc binfmt_misc "${binfmt_dir}"
            is_ok "fail" "done"
        fi
    ;;
    credentials)
        msg -n "/etc/default/pideploy-password ... "
        local root="${CHROOT_DIR%/}"
        local rootfile="${root}/etc/default/pideploy-password"
        local shared=$(credentials_shared_file)
        if ! is_mounted "${rootfile}"; then
            credentials_ensure_shared || true
            local seed=""
            seed=$(credentials_read_shared) || true
            if [ -z "${seed}" ] && [ -s "${rootfile}" ]; then
                seed=$(head -n 1 "${rootfile}" 2>/dev/null)
            fi
            [ -n "${seed}" ] || seed="${USER_PASSWORD}"
            if [ -n "${seed}" ]; then
                credentials_shared_write "${seed}" || true
                credentials_write "${rootfile}" "${seed}" 600 || true
            fi
            [ -e "${rootfile}" ] || : > "${rootfile}" 2>/dev/null || true
            mount -o bind "${shared}" "${rootfile}" 2>/dev/null || true
        fi
        is_mounted "${rootfile}" && msg "done" || msg "skip"
    ;;
    esac

    return 0
}

container_mount()''',
    "cli.mount credentials",
)

replace_once(
    cli,
    '''start)
    # parse options
    OPTIND=1
    while getopts :m FLAG''',
    '''password)
    sync_password
;;
start)
    # parse options
    OPTIND=1
    while getopts :m FLAG''',
    "cli.password command",
)

print("patched bidirectional password sync")
