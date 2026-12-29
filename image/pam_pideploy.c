/*
 * pam_pideploy - keep /etc/default/pideploy-password in sync with passwd.
 *
 * Loaded as an optional password-phase PAM module.  Whenever the Linux
 * password is changed through passwd(1) or chpasswd(8), the new plaintext
 * password is written atomically to /etc/default/pideploy-password so the
 * Android app can show the container's real password and keep using it on
 * later starts.  The image mounts that file from a shared app-readable cache.
 */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define PAM_SUCCESS 0
#define PAM_AUTHTOK 6
#define PAM_UPDATE_AUTHTOK 0x2000

struct pam_handle;
typedef struct pam_handle pam_handle_t;

extern int pam_get_item(const pam_handle_t *pamh, int item_type,
                        const void **item);

int pam_sm_chauthtok(pam_handle_t *pamh, int flags, int argc,
                     const char **argv)
{
    const void *item = NULL;
    const char *password;
    size_t len;
    int fd;
    static const char target[] = "/etc/default/pideploy-password";
    static const char temporary[] = "/etc/default/pideploy-password.tmp";

    (void)argc;
    (void)argv;

    /* Only the final password update carries the new authtok. */
    if (!(flags & PAM_UPDATE_AUTHTOK))
        return PAM_SUCCESS;

    if (pam_get_item(pamh, PAM_AUTHTOK, &item) != PAM_SUCCESS)
        return PAM_SUCCESS;

    password = (const char *)item;
    if (!password)
        return PAM_SUCCESS;
    len = strlen(password);
    if (len == 0)
        return PAM_SUCCESS;

    fd = open(temporary, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0)
        return PAM_SUCCESS;

    if (write(fd, password, len) != (ssize_t)len ||
        write(fd, "\n", 1) != 1) {
        close(fd);
        unlink(temporary);
        return PAM_SUCCESS;
    }
    if (close(fd) != 0) {
        unlink(temporary);
        return PAM_SUCCESS;
    }
    chmod(temporary, 0600);
    if (rename(temporary, target) != 0) {
        /* The image bind-mounts a shared file on this path, so replacing the
         * mount point fails; rewrite the mounted file in place instead. */
        int direct = open(target, O_WRONLY | O_CREAT | O_TRUNC, 0600);
        if (direct >= 0) {
            if (write(direct, password, len) != (ssize_t)len ||
                write(direct, "\n", 1) != 1) {
                /* Nothing else can be done safely here. */
            }
            close(direct);
        }
        unlink(temporary);
    }
    return PAM_SUCCESS;
}
