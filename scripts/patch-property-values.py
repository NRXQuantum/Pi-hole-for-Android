#!/usr/bin/env python3
"""Trim user-entered profile values before they are stored or dumped.

Pasting a disk-image URL into Source path can bring a leading newline with it.
The old code wrote that newline straight into ``config/<profile>.conf``:

    SOURCE_PATH="
    https://github.com/.../openclaw-arm64.tgz"

``cli.sh`` reads the file with ``eval`` and aborts with
``syntax error: unterminated quoted string``.  Every value after the broken
line is left unset, so a deploy silently does nothing.

Trim values at the three points where they cross the Java/shell boundary:
``ParamUtils.set`` (new edits), ``ParamUtils.get(Context, key)`` (what the
Properties screen shows), and ``ParamUtils.writeConf`` (what the CLI reads).
"""

import pathlib
import sys

base = pathlib.Path(sys.argv[1])
smali = base / "smali_classes2/com/desktopecho/pideploy"
params = smali / "ParamUtils.smali"


def replace_once(path, old, new, label):
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


# What the Properties screen reads.
replace_once(
    params,
    """    invoke-virtual {p0, p1, p2, v5}, Lcom/desktopecho/pideploy/ParamUtils;->fixOutputParam(Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v5

    return-object v5
.end method""",
    """    invoke-virtual {p0, p1, p2, v5}, Lcom/desktopecho/pideploy/ParamUtils;->fixOutputParam(Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v5

    invoke-virtual {v5}, Ljava/lang/String;->trim()Ljava/lang/String;

    move-result-object v5

    return-object v5
.end method""",
    "ParamUtils.get(Context, String)",
)

# What the CLI reads from config/<profile>.conf.
replace_once(
    params,
    """    .line 52
    .local v4, "value":Ljava/lang/String;
    new-instance v5, Ljava/lang/StringBuilder;""",
    """    .line 52
    .local v4, "value":Ljava/lang/String;
    invoke-virtual {v4}, Ljava/lang/String;->trim()Ljava/lang/String;

    move-result-object v4

    new-instance v5, Ljava/lang/StringBuilder;""",
    "ParamUtils.writeConf",
)

# What a new edit stores in SharedPreferences.
replace_once(
    params,
    """    .param p3, "value"    # Ljava/lang/String;

    .line 101
    iget-object v0, p0, Lcom/desktopecho/pideploy/ParamUtils;->name:Ljava/lang/String;""",
    """    .param p3, "value"    # Ljava/lang/String;

    invoke-virtual {p3}, Ljava/lang/String;->trim()Ljava/lang/String;

    move-result-object p3

    .line 101
    iget-object v0, p0, Lcom/desktopecho/pideploy/ParamUtils;->name:Ljava/lang/String;""",
    "ParamUtils.set",
)

print("property-value trimming patched")
