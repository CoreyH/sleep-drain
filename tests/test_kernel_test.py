#!/usr/bin/env python3
"""test-kernel, without root, GRUB, a boot partition or a kernel: install (with the safe sep-ro entry, without it, and
--safe-only), boot (plain and --safe-sepro), list and remove.

The script runs as it stands, as uid 0 in a bubblewrap user namespace, with its paths pointed into a scratch directory
through its TK_* variables and tar's, mkinitcpio's, GRUB's, df's, pacman's and uname's places taken by stubs on PATH
(tar is the real one: the package is a real .tar.zst made here). sleep-drain-safe is the real script too, a copy with
its two GRUB paths pointed at the same scratch directory, so the safe entry's command line is what its sepro-cmdline
says; a stub stands in for it where it must fail or say something else. grub-mkconfig's stub is
tests/safe_boot_boot_test.py's: the regular section, then every executable script of the scratch grub.d between its
BEGIN and END lines. What this shows is what the script writes, selects and removes; no boot is made.

    python3 -I -B tests/test_kernel_test.py
"""
import fcntl
import glob
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.realpath(os.path.join(HERE, "..", "test-kernel"))
SAFE_TOOL = os.path.realpath(os.path.join(HERE, "..", "sleep-drain-safe"))
SEP_RO = "apple_sep.xart_writes=0 apple_sep.provision_keybag=0"
TARGETS = ("sleep", "suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate")
MASKS = " ".join(f"systemd.mask={x}.target" for x in TARGETS)
REG = "root=UUID=aaaa rw quiet splash"
REL = "9.9.9-test"
K = "/aurora-test/s2r/vmlinuz"
PLAIN, SAFE = "aurora-test-s2r", "aurora-test-s2r-safe"
MIB = 1048576
fails = 0


def check(ok, what, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails += 1
        if detail:
            print("     " + detail.replace("\n", "\n     "))


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)


def stub(t, name, body):
    write(os.path.join(t, "bin", name), "#!/bin/bash\n" + body, 0o755)


# The words systemd makes of a command line of a unit file: split at spaces, a single-quoted stretch one word's part, \'
# inside it a quote. Enough for the two commands here. As source, since the systemctl fixture, a program of its own, has
# the same function; the test holds it against the live unit where there is one.
EXEC_WORDS_SRC = r'''
def exec_words(line):
    out, cur, q, i = [], None, False, 0
    while i < len(line):
        ch = line[i]
        if q:
            if ch == "\\" and line[i + 1:i + 2] == "'":
                cur += "'"
                i += 1
            elif ch == "'":
                q = False
            else:
                cur += ch
        elif ch == "'":
            q, cur = True, cur or ""
        elif ch == " ":
            if cur is not None:
                out.append(cur)
            cur = None
        else:
            cur = (cur or "") + ch
        i += 1
    return out + ([cur] if cur is not None else [])
'''
exec(EXEC_WORDS_SRC)

SYSTEMCTL_STUB = r'''#!/usr/bin/python3 -I
import glob, os, shutil, subprocess, sys
T = "@T@"
args = sys.argv[1:]
with open(T + "/calls/log", "a") as f:
    f.write("systemctl " + " ".join(args) + "\n")
if os.path.exists(T + "/calls/systemctl-broken"):
    sys.exit(1)
UNIT, DROP, LOADED = T + "/unit", T + "/dropins", T + "/calls/loaded"


def read(p):
    with open(p) as f:
        return f.read()


def files(unit, confs):
    out = [("unit", read(unit))] if os.path.isfile(unit) else []
    return out + [(os.path.basename(c), read(c)) for c in sorted(glob.glob(confs + "/*.conf")) if os.path.isfile(c)]


def disk():
    return files(UNIT, DROP)


def loaded():
    return files(LOADED + "/unit", LOADED) if os.path.isdir(LOADED) else files(UNIT, T + "/nowhere")

''' + EXEC_WORDS_SRC + r'''

if args[:1] == ["cat"]:
    if not os.path.isfile(UNIT):
        sys.exit(1)
    for i, (name, text) in enumerate(disk()):
        print(("" if i == 0 else "\n") + "# " + ("/usr/lib/systemd/system/linux-modules-cleanup.service" if i == 0 else "/etc/systemd/system/linux-modules-cleanup.service.d/" + name))
        print(text, end="")
elif args[:1] == ["daemon-reload"]:
    if os.path.exists(T + "/calls/reload-fails"):
        sys.exit(1)
    if not os.path.exists(T + "/calls/reload-nothing"):
        shutil.rmtree(LOADED, ignore_errors=True)
        os.makedirs(LOADED)
        for name, text in disk():
            with open(LOADED + "/" + name, "w") as f:
                f.write(text)
elif args[:3] == ["show", "-p", "LoadState"]:
    print("masked" if os.path.exists(T + "/calls/masked") and loaded() else "loaded" if loaded() else "not-found")
elif args[:3] == ["show", "-p", "UnitFileState"]:
    print(read(T + "/calls/masked").strip() if os.path.exists(T + "/calls/masked") else "enabled" if loaded() else "")
elif args[:3] == ["show", "-p", "NeedDaemonReload"]:
    print("yes" if disk() != loaded() else "no")
elif args[:3] == ["show", "-p", "ExecStart"] and os.path.exists(T + "/calls/masked"):
    print()
elif args[:3] == ["show", "-p", "ExecStart"]:
    cmds = []
    for _, text in loaded():
        for l in text.splitlines():
            if l.startswith("ExecStart="):
                cmds = cmds + [l[10:]] if l[10:] else []
    rel = subprocess.run(["uname", "-r"], capture_output=True, text=True).stdout.strip()
    for c in cmds:
        w = exec_words(c)
        print("{ path=%s ; argv[]=%s ; ignore_errors=no ; start_time=[n/a] ; stop_time=[n/a] ; pid=0 ; code=(null) ; status=0/0 }" % (w[0], " ".join(w).replace("%v", rel)))
    if not cmds:
        print()
else:
    sys.exit(1)
'''


def regular_section(regular):
    return ("### BEGIN /etc/grub.d/10_linux ###\nmenuentry 'Omarchy' --id regular {\n"
            f"    linux /vmlinuz-linux-aurora {regular}\n    initrd /initramfs-linux-aurora.img\n}}\n### END /etc/grub.d/10_linux ###\n")


def setup(t, regular=REG, hook=True, avail=200, initramfs_mib=40):
    for sub in ("boot/grub", "etc/grub.d", "etc/initcpio/hooks", "etc/initcpio/install", "modules", "state", "bin", "pkg", "calls"):
        os.makedirs(os.path.join(t, sub))
    if hook:
        for f in ("etc/initcpio/hooks/sleepdrain-safe", "etc/initcpio/install/sleepdrain-safe"):
            write(os.path.join(t, f), "")
    with open(os.path.join(t, "boot/initramfs-linux-aurora.img"), "wb") as f:
        f.truncate(initramfs_mib * MIB)
    # The package: a kernel of 2 MiB, a module, and the two things install leaves out.
    tree = os.path.join(t, "pkg/usr/lib/modules", REL)
    write(os.path.join(tree, "kernel/foo.ko"), "a module\n")
    write(os.path.join(tree, "pkgbase"), "linux-aurora\n")
    write(os.path.join(tree, "dtbs/x.dtb"), "a device tree\n")
    with open(os.path.join(tree, "vmlinuz"), "wb") as f:
        f.write(b"the kernel\n")
        f.truncate(2 * MIB)
    # Owned by root, as a package's files are: the uid the sandbox has.
    subprocess.run(["tar", "--zstd", "--owner=0", "--group=0", "-cf", os.path.join(t, "k.pkg.tar.zst"), "-C", os.path.join(t, "pkg"), "usr"], check=True)
    # The real sleep-drain-safe, reading this scratch grub.cfg.
    src = open(SAFE_TOOL).read()
    for old, new in (("GRUB_CFG=/boot/grub/grub.cfg", f"GRUB_CFG={t}/boot/grub/grub.cfg"),
                     ("SCRIPT=/etc/grub.d/44_sleep_drain_safe", f"SCRIPT={t}/etc/grub.d/44_sleep_drain_safe")):
        assert src.count(old) == 1, old
        src = src.replace(old, new)
    write(os.path.join(t, "sleep-drain-safe"), src, 0o755)
    # depmod leaves modules.dep in the tree, as the real one does; calls/depmod-nothing makes it leave none.
    stub(t, "depmod", f'echo "depmod $*" >> {t}/calls/log\n[[ -e {t}/calls/depmod-nothing ]] || echo "kernel/foo.ko:" > {t}/modules/$1/modules.dep\n')
    # systemctl, for linux-modules-cleanup.service, with its backing files and the manager's state kept apart (Pullfrog on
    # #141). The backing files are the scratch file unit (there if kernel-modules-hook is installed) and dropins/*.conf.
    # The manager's state is what it read at the last daemon-reload (calls/loaded), or the unit alone, as at a boot
    # before any drop-in was written. "cat" lists the backing files as they are on disk. "show -p ExecStart --value"
    # prints the commands the manager would run, one a line in systemd's own form, worked out as systemd does from
    # what it loaded: the unit's ExecStart lines and then each drop-in's in the order of their names, an empty
    # ExecStart= emptying the list. "show -p NeedDaemonReload" says whether the files changed since. "show -p LoadState"
    # says loaded or not-found. A mask (calls/masked, holding what UnitFileState then reads: "masked" for one made for
    # good, "masked-runtime" for one that lasts this boot, as this Mac's systemd has them): LoadState says masked for
    # either, and no command is shown. daemon-reload reads the files (calls/reload-fails: it fails; calls/reload-nothing: it
    # returns 0 and reads nothing). calls/systemctl-broken: every call fails.
    write(os.path.join(t, "bin/systemctl"), SYSTEMCTL_STUB.replace("@T@", t), 0o755)
    # mkinitcpio: the image says what it was built with; calls/mk-fail-safe fails the build that has -A, and
    # calls/mk-edit is a command run during that build (the regular line changing under it).
    stub(t, "mkinitcpio", f'''echo "mkinitcpio $*" >> {t}/calls/log
out= add=
while (($#)); do
  case $1 in -g) out=$2; shift ;; -A) add=$2; shift ;; esac
  shift
done
if [[ -n $add ]]; then
  [[ ! -e {t}/calls/mk-fail-safe ]] || {{ echo "==> ERROR: module not found: overlay"; exit 1; }}
  [[ ! -e {t}/calls/mk-edit ]] || bash {t}/calls/mk-edit
fi
echo "image hooks: base {'$'}{{add:-}}" > "$out"
''')
    stub(t, "lsinitcpio", f'[[ -e {t}/calls/no-hook ]] && exit 0; grep -o "sleepdrain-safe" "$2" | sed "s|^|hooks/|"; exit 0\n')
    # grub-probe runs after install's first checks and before it creates anything: calls/probe-hook, if there, is run
    # then, for the cases where something appears between the check and the creation.
    stub(t, "grub-probe", f"[[ ! -e {t}/calls/probe-hook ]] || bash {t}/calls/probe-hook\necho 553C-45DC\n")
    stub(t, "grub-reboot", f'echo "$1" > {t}/next\n')
    stub(t, "grub-editenv", f'''if [[ $2 == unset ]]; then
  [[ ! -e {t}/calls/unset-fails ]] || exit 1
  [[ -e {t}/calls/unset-noop ]] || rm -f {t}/next
else
  [[ ! -e {t}/calls/list-fails ]] || exit 1
  [[ ! -e {t}/calls/saved ]] || echo "saved_entry=$(cat {t}/calls/saved)"
  [[ -f {t}/next ]] && echo "next_entry=$(cat {t}/next)"
fi
exit 0
''')
    stub(t, "sync", "exit 0\n")
    stub(t, "df", f'echo Avail; echo "$(cat {t}/calls/avail)M"\n')
    stub(t, "pacman", "exit 1\n")
    # mktemp: calls/fail-mktemp says how it fails: by its exit, with no name, or with the name of nothing.
    # (calls/hold-mktemp: it waits until calls/release is there: an install held between its checks and its first write.)
    stub(t, "mktemp", f'''if [[ -e {t}/calls/hold-mktemp ]]; then touch {t}/calls/holding; while [[ ! -e {t}/calls/release ]]; do /usr/bin/sleep 0.05; done; fi
case $(cat {t}/calls/fail-mktemp 2> /dev/null) in
  fail) exit 1 ;;
  empty) exit 0 ;;
  nodir) echo {t}/nothere/tmp.x; exit 0 ;;
esac
exec /usr/bin/mktemp "$@"
''')
    stub(t, "uname", "echo 7.2.11-test\n")
    write(os.path.join(t, "calls/avail"), f"{avail}\n")
    write(os.path.join(t, "regular"), regular_section(regular))
    stub(t, "grub-mkconfig", f'''out=
while (($#)); do [[ $1 == -o ]] && out=$2; shift; done
{{
  cat {t}/regular
  for s in {t}/etc/grub.d/*; do
    [[ -x $s ]] || continue
    echo
    echo "### BEGIN $s ###"
    "$s"
    echo "### END $s ###"
  done
}} > "$out"
''')
    write(os.path.join(t, "boot/grub/grub.cfg"), regular_section(regular))


def run(t, *args, root=True, safe=None, start=False):
    env = {"PATH": os.path.join(t, "bin") + ":/usr/bin", "TK_BOOT": f"{t}/boot", "TK_STATE": f"{t}/state", "TK_GRUB_D": f"{t}/etc/grub.d",
           "TK_MODULES": f"{t}/modules", "TK_INITCPIO": f"{t}/etc/initcpio", "TK_SAFE": safe or f"{t}/sleep-drain-safe",
           "TK_SYSTEMCTL": f"{t}/bin/systemctl", "TK_DROPIN_DIR": f"{t}/dropins", "TK_LOCK": f"{t}/lock"}
    cmd = [TOOL, *args]
    if root:
        cmd = ["bwrap", "--unshare-user", "--uid", "0", "--gid", "0", "--dev-bind", "/", "/"] + cmd
    if start:
        return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


def kernels(out):
    """list's lines about kernels: all but its last, which is about the boot-time clean-up of module trees."""
    return "".join(l for l in out.splitlines(True) if not l.startswith("linux-modules-cleanup.service"))


def install(t, *flags, **kw):
    return run(t, "install", *flags, os.path.join(t, "k.pkg.tar.zst"), "s2r", **kw)


def cfg_of(t):
    return open(os.path.join(t, "boot/grub/grub.cfg")).read()


def script_of(t):
    p = os.path.join(t, "etc/grub.d/43_aurora_test_s2r")
    return open(p).read() if os.path.exists(p) else None


def entry(cfg, eid, word="linux"):
    """The line starting with word in the menu entry with that id, or None."""
    inside = False
    for l in cfg.splitlines():
        if f"--id {eid} " in l:
            inside = True
        elif inside and l.strip().startswith(word + " "):
            return l.strip()
        elif inside and l.startswith("}"):
            inside = False
    return None


def nxt(t):
    p = os.path.join(t, "next")
    return open(p).read().strip() if os.path.exists(p) else None


def calls(t, word):
    p = os.path.join(t, "calls/log")
    return [l for l in open(p).read().splitlines() if l.startswith(word + " ")] if os.path.exists(p) else []


def written(t):
    """Everything the tool could have written: every directory, file and link under the boot partition, grub.d, the
    modules and the state directory, a file with a hash of its contents. A refused install must leave this as it was."""
    out = {}
    for sub in ("boot", "etc", "modules", "state", "dropins"):
        for d, dirs, files in os.walk(os.path.join(t, sub)):
            out[os.path.relpath(d, t) + "/"] = "a directory"
            for f in files + [x for x in dirs if os.path.islink(os.path.join(d, x))]:
                p = os.path.join(d, f)
                out[os.path.relpath(p, t)] = "-> " + os.readlink(p) if os.path.islink(p) else hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


def state(t):
    p = os.path.join(t, "state/s2r")
    return open(p).read() if os.path.exists(p) else None


def images(t):
    d = os.path.join(t, "boot/aurora-test/s2r")
    return sorted(os.listdir(d)) if os.path.isdir(d) else None


SAFE_LINE = f"linux {K} {REG} {SEP_RO} sleepdrain.safe"
PLAIN_LINE = f"linux {K} {REG}"


def both_entries():
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        p = install(t)
        cfg, scr = cfg_of(t), script_of(t) or ""
        mk = calls(t, "mkinitcpio")
        check(p.returncode == 0 and entry(cfg, PLAIN) == PLAIN_LINE and entry(cfg, PLAIN, "initrd") == "initrd /aurora-test/s2r/initramfs.img"
              and entry(cfg, SAFE) == SAFE_LINE and entry(cfg, SAFE, "initrd") == "initrd /aurora-test/s2r/initramfs-safe.img"
              and scr.count("menuentry ") == 2 and cfg.count("menuentry ") == 3 and cfg.count("apple_sep.") == 2 and cfg.count("sleepdrain.safe") == 1
              and regular_section(REG) in cfg and "with a safe entry" in p.stdout and "test-kernel boot s2r --safe-sepro" in p.stdout,
              "install with the hook there: two entries in the one script, the plain one with the regular line and the safe one with what"
              " sleep-drain-safe sepro-cmdline says for this kernel's path, each with its own initramfs; the regular entry as it was",
              p.stdout + p.stderr + cfg)
        check(mk == [f"mkinitcpio -k {REL} -g {t}/boot/aurora-test/s2r/initramfs.img",
                     f"mkinitcpio -k {REL} -A sleepdrain-safe -g {t}/boot/aurora-test/s2r/initramfs-safe.img.new"]
              and images(t) == ["initramfs-safe.img", "initramfs.img", "mkinitcpio-safe.log", "vmlinuz"]
              and "sleepdrain-safe" in open(os.path.join(t, "boot/aurora-test/s2r/initramfs-safe.img")).read()
              and "sleepdrain-safe" not in open(os.path.join(t, "boot/aurora-test/s2r/initramfs.img")).read(),
              "the two images: the plain one as before, the safe one built for the same release with -A sleepdrain-safe, staged and renamed", "\n".join(mk) + str(images(t)))
        tree = os.path.join(t, "modules", REL)
        check(os.path.exists(os.path.join(tree, "kernel/foo.ko")) and not os.path.exists(os.path.join(tree, "pkgbase")) and not os.path.exists(os.path.join(tree, "dtbs"))
              and state(t) == f"{REL}\nentries=plain,safe\n" and nxt(t) is None,
              "the modules without pkgbase and dtbs, as before; the state file has the release and entries=plain,safe; nothing selected", str(state(t)))
        p = run(t, "list")
        check(p.returncode == 0 and kernels(p.stdout) == f"s2r\t{REL}\tin grub.cfg; safe entry: in grub.cfg\n", "list: both entries in grub.cfg", p.stdout + p.stderr)
        p = run(t, "boot", "s2r")
        check(p.returncode == 0 and nxt(t) == PLAIN and "the next restart boots s2r once" in p.stdout and "safe boot" not in p.stdout,
              "boot s2r: the plain entry is selected and read back", p.stdout + p.stderr)
        for args in (["boot", "s2r", "--safe-sepro"], ["boot", "--safe-sepro", "s2r"]):
            os.remove(os.path.join(t, "next"))
            p = run(t, *args)
            check(p.returncode == 0 and nxt(t) == SAFE and f"the next restart boots s2r ({REL}) once, as a safe boot" in p.stdout
                  and f"asked to open its store read-only ({SEP_RO})" in p.stdout and "whether it did is the driver's to say, in that boot: sleep-drain-safe status" in p.stdout,
                  f"{' '.join(args)}: the safe entry is selected and read back; the message says the store being read-only is the driver's to say",
                  p.stdout + p.stderr)
        p = run(t, "list")
        check(kernels(p.stdout) == f"s2r\t{REL}\tin grub.cfg; safe entry: in grub.cfg, boots next (the safe entry)\n", "list after it: the safe entry boots next", p.stdout + p.stderr)
        # The selection's read-back, as sleep-drain-safe boot makes it.
        for body, why, left in (("exit 1\n", "grub-reboot failed; nothing new selected", SAFE), ("exit 0\n", f"the next entry isn't {PLAIN}: next_entry={SAFE}", SAFE)):
            stub(t, "grub-reboot", body)
            p = run(t, "boot", "s2r")
            check(p.returncode != 0 and why in p.stderr and nxt(t) == left and "the next restart" not in p.stdout,
                  f"boot s2r with a grub-reboot that {'fails' if 'exit 1' in body else 'returns 0 and writes nothing'}: refused, no boot announced, the queued entry stays", p.stdout + p.stderr)
        os.remove(os.path.join(t, "next"))
        p = run(t, "boot", "s2r", "--safe-sepro")
        check(p.returncode != 0 and f"the next entry isn't {SAFE}: none is set" in p.stderr and "the next restart" not in p.stdout,
              "boot s2r --safe-sepro with a grub-reboot that returns 0 and writes nothing: refused, no safe boot announced", p.stdout + p.stderr)
        stub(t, "grub-reboot", f'echo "$1" > {t}/next\n')
        good = open(os.path.join(t, "bin/grub-editenv")).read()
        stub(t, "grub-editenv", "exit 1\n")
        p = run(t, "boot", "s2r", "--safe-sepro")
        check(p.returncode != 0 and "couldn't be read back" in p.stderr and "isn't known" in p.stderr and "the next restart" not in p.stdout,
              "boot s2r --safe-sepro with a GRUB environment that can't be read back: fails saying the selection isn't known", p.stdout + p.stderr)
        write(os.path.join(t, "bin/grub-editenv"), good, 0o755)
        os.remove(os.path.join(t, "next"))
        for args in (["boot", "s2r", "--safe"], ["boot", "s2r", "--safe-sepro", "--safe-sepro"], ["boot", "s2r", "other"], ["install", "--safe-only", "x"],
                     ["install", "a", "b", "c"], ["install", "--bogus", "a", "b"], []):
            p = run(t, *args)
            check(p.returncode == 2 and "usage: test-kernel install [--nosep | --safe-only | --safe-masked-only] <pkg.tar.zst> <name> | boot <name> [--nosep | --safe-sepro | --safe-masked]" in p.stderr and nxt(t) is None,
                  f"{' '.join(args) or '(no command)'}: the usage, nothing selected", p.stdout + p.stderr)
        # What --safe-sepro refuses: an entry that isn't a safe sep-ro one any more, by the script's own reading of grub.cfg.
        good_cfg = cfg_of(t)
        for what, old, new, why in (
                ("without apple_sep.xart_writes=0", " apple_sep.xart_writes=0", "", "doesn't have apple_sep.xart_writes=0 as its one setting"),
                ("with apple_sep.xart_writes=1", "apple_sep.xart_writes=0", "apple_sep.xart_writes=1", "doesn't have apple_sep.xart_writes=0 as its one setting"),
                ("with a later apple-sep.xart-writes=1 as well", " sleepdrain.safe", " apple-sep.xart-writes=1 sleepdrain.safe", "doesn't have apple_sep.xart_writes=0 as its one setting"),
                ("without apple_sep.provision_keybag=0", " apple_sep.provision_keybag=0", "", "doesn't have apple_sep.provision_keybag=0 as its one setting"),
                ("with a bare apple_sep.provision_keybag before it", " apple_sep.provision_keybag=0", " apple_sep.provision_keybag apple_sep.provision_keybag=0",
                 "doesn't have apple_sep.provision_keybag=0 as its one setting"),
                ("without sleepdrain.safe", " sleepdrain.safe", "", "its last word isn't sleepdrain.safe"),
                ("with a word after sleepdrain.safe", " sleepdrain.safe", " sleepdrain.safe single", "its last word isn't sleepdrain.safe"),
                ("with a -- before the two words", f" {SEP_RO}", f" -- {SEP_RO}", "it has a -- in it"),
                ("with a quote in it", " quiet", ' "quiet"', "a character GRUB may read another way"),
                ("that boots another kernel", f"linux {K} {REG} {SEP_RO}", f"linux /vmlinuz-linux-aurora {REG} {SEP_RO}", "doesn't boot /aurora-test/s2r/vmlinuz"),
                ("that loads the plain initramfs", "initrd /aurora-test/s2r/initramfs-safe.img", "initrd /aurora-test/s2r/initramfs.img", "doesn't load /aurora-test/s2r/initramfs-safe.img"),
                ("that isn't there", f"--id {SAFE} ", "--id aurora-test-other ", "has no safe entry")):
            bad = good_cfg.replace(old, new) if old in SAFE_LINE or "initrd" in old or "--id" in old else None
            if bad is None or bad == good_cfg:
                # The replacement is of the safe entry's line alone.
                bad = good_cfg.replace(SAFE_LINE, SAFE_LINE.replace(old, new))
            assert bad != good_cfg, what
            write(os.path.join(t, "boot/grub/grub.cfg"), bad)
            p = run(t, "boot", "s2r", "--safe-sepro")
            check(p.returncode != 0 and why in p.stderr and "nothing selected" in p.stderr.lower() and nxt(t) is None and "the next restart" not in p.stdout,
                  f"boot s2r --safe-sepro with a safe entry {what}: refused, nothing selected", p.stdout + p.stderr)
        write(os.path.join(t, "boot/grub/grub.cfg"), good_cfg)
        img = os.path.join(t, "boot/aurora-test/s2r/initramfs-safe.img")
        os.rename(img, img + ".away")
        p = run(t, "boot", "s2r", "--safe-sepro")
        check(p.returncode != 0 and "its safe image isn't in" in p.stderr and nxt(t) is None, "boot s2r --safe-sepro with the safe image gone: refused", p.stdout + p.stderr)
        os.rename(img + ".away", img)
        write(os.path.join(t, "calls/no-hook"), "")
        p = run(t, "boot", "s2r", "--safe-sepro")
        check(p.returncode != 0 and "safe image has no sleepdrain-safe hook" in p.stderr and nxt(t) is None,
              "boot s2r --safe-sepro with a safe image that doesn't show the hook: refused", p.stdout + p.stderr)
        os.remove(os.path.join(t, "calls/no-hook"))
        # The regular line changes after the install: the safe entry is of the older line, and isn't selected; the plain one still is.
        changed = good_cfg.replace(f"linux /vmlinuz-linux-aurora {REG}\n", f"linux /vmlinuz-linux-aurora {REG} loglevel=3\n")
        assert changed != good_cfg
        write(os.path.join(t, "boot/grub/grub.cfg"), changed)
        p = run(t, "boot", "s2r", "--safe-sepro")
        check(p.returncode != 0 and "made from another command line than the regular entry has now" in p.stderr and nxt(t) is None,
              "boot s2r --safe-sepro after the regular entry's line changed: refused, remove and install again", p.stdout + p.stderr)
        write(os.path.join(t, "boot/grub/grub.cfg"), good_cfg.replace(f"linux /vmlinuz-linux-aurora {REG}\n", f'linux /vmlinuz-linux-aurora {REG} "x"\n'))
        p = run(t, "boot", "s2r", "--safe-sepro")
        check(p.returncode != 0 and "sepro-cmdline fails now" in p.stderr and "GRUB may read another way" in p.stderr and nxt(t) is None,
              "boot s2r --safe-sepro with a regular line sleep-drain-safe can't follow: refused, with its reason", p.stdout + p.stderr)
        write(os.path.join(t, "boot/grub/grub.cfg"), good_cfg)
        # regen_grub's rule with two entries in the section: a regeneration that would change anything outside it is not taken.
        write(os.path.join(t, "regular"), regular_section(REG + " loglevel=3"))
        run(t, "boot", "s2r", "--safe-sepro")
        p = run(t, "remove", "s2r")
        check(p.returncode != 0 and "would change more than the test entry" in p.stderr and "grub.cfg not regenerated" in p.stderr and cfg_of(t) == good_cfg
              and nxt(t) == SAFE and images(t) is not None and state(t) is not None,
              "remove with a grub-mkconfig that would change the regular entry too: grub.cfg left as it is, both entries still in it, the files and the selection in place",
              p.stdout + p.stderr)
        write(os.path.join(t, "regular"), regular_section(REG))
        # remove deleted the script before it regenerated, as it always has: put it back for the removal that works.
        write(os.path.join(t, "etc/grub.d/43_aurora_test_s2r"), scr, 0o755)
        p = run(t, "remove", "s2r")
        check(p.returncode == 0 and cfg_of(t) == regular_section(REG) and script_of(t) is None and images(t) is None and state(t) is None
              and not os.path.exists(os.path.join(t, "modules", REL)) and nxt(t) is None and f"removed s2r ({REL})" in p.stdout,
              "remove: both entries out of grub.cfg, the script, both images, the modules and the state gone, and the queued safe entry unselected", p.stdout + p.stderr + cfg_of(t))
    # A regeneration that changes the regular section at install: the two-entry section isn't taken either.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "regular"), regular_section(REG + " loglevel=3"))
        before = cfg_of(t)
        p = install(t)
        check(p.returncode != 0 and "would change more than the test entry" in p.stderr and cfg_of(t) == before and "not in grub.cfg yet" in p.stderr,
              "install with a grub-mkconfig that would change the regular entry too: grub.cfg left as it is, and the install says it isn't in it yet", p.stdout + p.stderr)
    # A regeneration that would publish the safe entry without one of its words: refused before it replaces grub.cfg.
    for drop in ("apple_sep.xart_writes=0", "apple_sep.provision_keybag=0", "sleepdrain.safe"):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            mk = os.path.join(t, "bin/grub-mkconfig")
            body = open(mk).read()
            write(mk, body.replace('    "$s"\n', f'    "$s" | sed "s/ {drop}//"\n'), 0o755)
            before = cfg_of(t)
            p = install(t)
            check(p.returncode != 0 and "doesn't have the test kernel's entries as written" in p.stderr and cfg_of(t) == before,
                  f"install with a regeneration whose safe entry would lack {drop}: the candidate is refused, grub.cfg as it was", p.stdout + p.stderr)


def plain_only():
    WRONG = (("no sleepdrain.safe", f"{REG} {SEP_RO}", "its last word isn't sleepdrain.safe"),
             ("apple_sep.xart_writes=1", f"{REG} apple_sep.xart_writes=1 apple_sep.provision_keybag=0 sleepdrain.safe", "doesn't have apple_sep.xart_writes=0"),
             ("neither word", f"{REG} sleepdrain.safe", "doesn't have apple_sep.xart_writes=0"),
             ("two lines", f"{REG} {SEP_RO} sleepdrain.safe\\nsecond", "a character GRUB may read another way"),
             ("nothing", "", "it is empty"))
    cases = [("the sleepdrain-safe hook isn't installed", dict(hook=False), None, None, "the sleepdrain-safe mkinitcpio hook isn't installed"),
             ("a regular line sleep-drain-safe refuses (a quote)", dict(regular='root=UUID=aaaa rw "quiet"'), None, None, "sepro-cmdline failed"),
             ("a regular line that keeps apple_sep out", dict(regular="root=UUID=aaaa rw module_blacklist=apple_sep"), None, None, "the driver wouldn't load in a --sep-ro boot"),
             ("a sleep-drain-safe without sepro-cmdline", {}, "echo 'usage: sleep-drain-safe boot | status' >&2; exit 2\n", None, "sepro-cmdline failed: usage: sleep-drain-safe boot"),
             ("no sleep-drain-safe at all", {}, None, None, "sepro-cmdline failed"),
             ("mkinitcpio failing for the safe image", {}, None, "mk-fail-safe", "mkinitcpio failed for the safe image"),
             ("a safe image that doesn't show the hook", {}, None, "no-hook", "the safe image as built has no sleepdrain-safe hook"),
             ("the regular line changing while the images are built", {}, None, "mk-edit", "changed while the images were built")]
    cases += [(f"a sleep-drain-safe whose line has {what}", {}, f"printf '{line}\\n'\n", None, why) for what, line, why in WRONG]
    for what, kw, safe_stub, flag, why in cases:
        with tempfile.TemporaryDirectory() as t:
            setup(t, **kw)
            regular = kw.get("regular", REG)
            safe = None
            if safe_stub:
                stub(t, "fake-safe", safe_stub)
                safe = os.path.join(t, "bin/fake-safe")
            elif what == "no sleep-drain-safe at all":
                safe = os.path.join(t, "nowhere/sleep-drain-safe")
            if flag == "mk-edit":
                # The plain entry keeps the line read before the build, as it always has; only the safe one is held to the line as it is after.
                write(os.path.join(t, "calls/mk-edit"), f"sed -i 's/quiet splash$/quiet splash loglevel=3/' {t}/boot/grub/grub.cfg {t}/regular\n")
            elif flag:
                write(os.path.join(t, "calls", flag), "")
            for mode in ((), ("--safe-only",)):
                before = written(t)
                p = install(t, *mode, safe=safe)
                cfg = cfg_of(t)
                if mode:
                    # mk-edit changed the regular line itself; everything of the kernel's is gone all the same.
                    now = written(t)
                    same = now == before if flag != "mk-edit" else set(now) == set(before)
                    check(p.returncode != 0 and why in p.stderr and "--safe-only" in p.stderr and same and nxt(t) is None and "installed" not in p.stdout
                          and (flag != "mk-fail-safe" or "==> ERROR: module not found: overlay" in p.stderr),
                          f"install --safe-only with {what}: it fails, and nothing is installed or left behind (no script, no entry, no image, no modules, no state)",
                          p.stdout + p.stderr + str(sorted(set(now) ^ set(before))))
                    if flag == "mk-edit":
                        write(os.path.join(t, "boot/grub/grub.cfg"), regular_section(REG))
                        write(os.path.join(t, "regular"), regular_section(REG))
                        os.remove(os.path.join(t, "calls/mk-edit"))
                else:
                    check(p.returncode == 0 and "no safe entry for s2r, the plain entry only" in p.stderr and why in p.stderr
                          and entry(cfg, PLAIN) == f"linux {K} {regular}" and entry(cfg, SAFE) is None and "-safe" not in cfg and "sleepdrain.safe" not in cfg
                          and (script_of(t) or "").count("menuentry ") == 1 and state(t) == f"{REL}\nentries=plain\n"
                          and images(t) in (["initramfs.img", "vmlinuz"], ["initramfs.img", "mkinitcpio-safe.log", "vmlinuz"]),
                          f"install with {what}: the plain entry only, as before, and it says why there is no safe one",
                          p.stdout + p.stderr + cfg + str(images(t)))
                    p = run(t, "list")
                    check(kernels(p.stdout) == f"s2r\t{REL}\tin grub.cfg; no safe entry\n", "    list: no safe entry", p.stdout + p.stderr)
                    p = run(t, "boot", "s2r", "--safe-sepro", safe=safe)
                    check(p.returncode != 0 and "s2r has no safe entry" in p.stderr and nxt(t) is None, "    boot s2r --safe-sepro: refused, nothing selected", p.stdout + p.stderr)
                    p = run(t, "boot", "s2r")
                    check(p.returncode == 0 and nxt(t) == PLAIN, "    boot s2r: selected as before", p.stdout + p.stderr)
                    if flag == "mk-edit":
                        os.remove(os.path.join(t, "calls/mk-edit"))
                    p = run(t, "remove", "s2r")
                    check(p.returncode == 0 and script_of(t) is None and images(t) is None and state(t) is None and nxt(t) is None, "    remove: gone", p.stdout + p.stderr)
                    if flag == "mk-edit":
                        write(os.path.join(t, "calls/mk-edit"), f"sed -i 's/quiet splash$/quiet splash loglevel=3/' {t}/boot/grub/grub.cfg {t}/regular\n")
                        write(os.path.join(t, "boot/grub/grub.cfg"), regular_section(REG))
                        write(os.path.join(t, "regular"), regular_section(REG))
    # A state file from before the safe entry: the release alone.
    with tempfile.TemporaryDirectory() as t:
        setup(t, hook=False)
        install(t)
        write(os.path.join(t, "state/s2r"), REL + "\n")
        p, q, r = run(t, "list"), run(t, "boot", "s2r", "--safe-sepro"), run(t, "boot", "s2r")
        check(kernels(p.stdout) == f"s2r\t{REL}\tin grub.cfg; no safe entry\n" and q.returncode != 0 and "has no safe entry" in q.stderr and r.returncode == 0 and nxt(t) == PLAIN,
              "a state file from before the safe entry (the release alone): a plain kernel to list and boot, with no safe entry", p.stdout + q.stderr + r.stderr)
        p = run(t, "remove", "s2r")
        check(p.returncode == 0 and state(t) is None and not os.path.exists(os.path.join(t, "modules", REL)), "    and remove takes it away by that release", p.stdout + p.stderr)


def safe_only():
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        p = install(t, "--safe-only")
        cfg, scr = cfg_of(t), script_of(t) or ""
        check(p.returncode == 0 and entry(cfg, SAFE) == SAFE_LINE and entry(cfg, SAFE, "initrd") == "initrd /aurora-test/s2r/initramfs-safe.img"
              and scr.count("menuentry ") == 1 and cfg.count("menuentry ") == 2 and f"--id {PLAIN} " not in scr and f"--id {PLAIN} " not in cfg
              and "initramfs.img" not in scr.replace("initramfs-safe.img", "") and f"linux {K} {REG}\n" not in cfg and f"linux {K} {REG}\n" not in scr
              and all(l.endswith(" sleepdrain.safe") for l in (scr + cfg).splitlines() if l.strip().startswith(f"linux {K} "))
              and "with the safe entry alone: no plain entry and no plain initramfs" in p.stdout,
              "install --safe-only: one entry, the safe one; no plain entry and no line for this kernel without the two words and the flag, in the script or in grub.cfg",
              p.stdout + p.stderr + cfg)
        check(calls(t, "mkinitcpio") == [f"mkinitcpio -k {REL} -A sleepdrain-safe -g {t}/boot/aurora-test/s2r/initramfs-safe.img.new"]
              and images(t) == ["initramfs-safe.img", "mkinitcpio-safe.log", "vmlinuz"] and state(t) == f"{REL}\nentries=safe\n",
              "    one image built, the safe one; no plain initramfs on the boot partition; the state file says entries=safe", str(calls(t, "mkinitcpio")) + str(images(t)))
        p = run(t, "list")
        check(kernels(p.stdout) == f"s2r\t{REL}\tsafe entry only (--safe-only): in grub.cfg\n", "    list says so", p.stdout + p.stderr)
        p = run(t, "boot", "s2r")
        check(p.returncode != 0 and "s2r has only the safe entry (installed with --safe-only): test-kernel boot s2r --safe-sepro" in p.stderr and nxt(t) is None
              and "the next restart" not in p.stdout,
              "    boot s2r without --safe-sepro: refused, saying this kernel has only the safe entry; nothing selected", p.stdout + p.stderr)
        p = run(t, "boot", "s2r", "--safe-sepro")
        check(p.returncode == 0 and nxt(t) == SAFE and "as a safe boot" in p.stdout, "    boot s2r --safe-sepro: selected", p.stdout + p.stderr)
        p = run(t, "install", os.path.join(t, "k.pkg.tar.zst"), "s2r")
        check(p.returncode != 0 and "s2r is installed already" in p.stderr, "    a second install under the name: refused", p.stdout + p.stderr)
        p = run(t, "remove", "s2r")
        check(p.returncode == 0 and cfg_of(t) == regular_section(REG) and script_of(t) is None and images(t) is None and state(t) is None
              and not os.path.exists(os.path.join(t, "modules", REL)) and nxt(t) is None,
              "    remove: the entry, the script, the image, the modules and the state gone, the selection unset", p.stdout + p.stderr)
    # Failures after the first write, which the cases in plain_only() don't reach: GRUB's side.
    for what, mk_body, why in (("grub-mkconfig failing", "exit 1\n", "grub-mkconfig failed"),
                               ("a grub-mkconfig that would change the regular entry too", None, "would change more than the test entry"),
                               ("a regeneration whose entry would lack apple_sep.xart_writes=0", "sed", "doesn't have the test kernel's entries as written")):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            mk = os.path.join(t, "bin/grub-mkconfig")
            if mk_body == "sed":
                write(mk, open(mk).read().replace('    "$s"\n', '    "$s" | sed "s/ apple_sep.xart_writes=0//"\n'), 0o755)
            elif mk_body:
                stub(t, "grub-mkconfig", mk_body)
            before = written(t)
            if mk_body is None:
                write(os.path.join(t, "regular"), regular_section(REG + " loglevel=3"))
                before = written(t)
            p = install(t, "--safe-only")
            check(p.returncode != 0 and why in p.stderr and "grub.cfg wasn't taken" in p.stderr and "nothing of s2r is left behind" in p.stderr and written(t) == before,
                  f"install --safe-only with {what}: it fails, grub.cfg as it was, and nothing is left behind", p.stdout + p.stderr + str(sorted(set(written(t)) ^ set(before))))


def space_and_names():
    # The kernel is 2 MiB and the regular initramfs 40: one image needs 74 MiB with the margin, two need 114.
    for avail, mode, hook, ok in ((113, (), True, False), (114, (), True, True), (74, (), False, True), (73, (), False, False),
                                  (74, ("--safe-only",), True, True), (73, ("--safe-only",), True, False)):
        with tempfile.TemporaryDirectory() as t:
            setup(t, hook=hook, avail=avail)
            before = written(t)
            p = install(t, *mode)
            n = 114 if hook and not mode else 74
            if ok:
                check(p.returncode == 0, f"install {' '.join(mode)}{'' if hook else '(no hook)'} with {avail} MiB free on /boot, the {n} it needs: taken", p.stdout + p.stderr)
            else:
                check(p.returncode != 0 and f"/boot has {avail} MiB free; s2r needs about {n} MiB" in p.stderr and written(t) == before,
                      f"install {' '.join(mode)}{'' if hook else '(no hook)'} with {avail} MiB free on /boot, one short of the {n} it needs"
                      f" ({'both images counted' if n == 114 else 'the one image'}): refused, nothing written", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        before = written(t)
        for name in ("s2r-safe", "safe-safe"):
            p = run(t, "install", os.path.join(t, "k.pkg.tar.zst"), name)
            check(p.returncode != 0 and "a name can't end in -safe" in p.stderr and written(t) == before, f"install under the name {name}: refused, since that is the form of a safe entry's id", p.stdout + p.stderr)
        write(os.path.join(t, "state/s2r-safe"), REL + "x\n")
        before = written(t)
        p = install(t)
        check(p.returncode != 0 and "s2r-safe is installed" in p.stderr and written(t) == before, "install s2r with an older kernel named s2r-safe there: refused, the ids would collide", p.stdout + p.stderr)
        os.remove(os.path.join(t, "state/s2r-safe"))
        os.makedirs(os.path.join(t, "modules", REL))
        before = written(t)
        for mode in ((), ("--safe-only",)):
            p = install(t, *mode)
            check(p.returncode != 0 and "refusing to touch it" in p.stderr and written(t) == before and os.path.isdir(os.path.join(t, "modules", REL)),
                  f"install {' '.join(mode)} of a release whose module tree is there already: refused, and the tree is still there", p.stdout + p.stderr)
        for args in (["list"], ["install", os.path.join(t, "k.pkg.tar.zst"), "s2r"], ["boot", "s2r", "--safe-sepro"], ["remove", "s2r"]):
            p = run(t, *args, root=False)
            check(p.returncode != 0 and "run as root (pkexec)" in p.stderr and written(t) == before, f"{args[0]} without root: refused", p.stdout + p.stderr)


def not_ours():
    """What an install may write over or take back is only what that run created (Pullfrog on #136)."""
    D, S = "boot/aurora-test/s2r", "etc/grub.d/43_aurora_test_s2r"
    # The reviewer's reproduction: a file in the image directory of that name, no record, and a grub-mkconfig that fails.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, D, "keep"), "somebody's file\n")
        stub(t, "grub-mkconfig", "exit 1\n")
        before = written(t)
        for mode in (("--safe-only",), ()):
            p = install(t, *mode)
            check(p.returncode != 0 and written(t) == before and os.path.isfile(os.path.join(t, D, "keep"))
                  and "there is no record of a kernel named s2r, and yet this is there" in p.stderr and f"{t}/{D} (a directory holding: keep )" in p.stderr
                  and "Nothing installed" in p.stderr and calls(t, "mkinitcpio") == [] and "taken back" not in p.stderr,
                  f"install {' '.join(mode)} with a file in the image directory of that name, no record, and grub-mkconfig failing (the reviewer's case):"
                  " refused before anything is written; the file is still there", p.stdout + p.stderr)
    # One per thing found beforehand, in both modes, with a GRUB that works: refused up front, what was found is said, nothing touched.
    def there_dir(t): write(os.path.join(t, D, "vmlinuz"), "an older kernel\n")
    def there_empty_dir(t): os.makedirs(os.path.join(t, D))
    def there_file(t): write(os.path.join(t, D), "a file where the directory would be\n")
    def there_link(t): os.makedirs(os.path.join(t, "boot/aurora-test")); os.symlink("/nonexistent", os.path.join(t, D))
    def there_script(t): write(os.path.join(t, S), "#!/bin/sh\necho somebody's entry\n", 0o755)
    def there_script_link(t): os.symlink("/nonexistent", os.path.join(t, S))
    def there_both(t): there_dir(t); there_script(t)
    for what, do, names in (("an image directory of that name", there_dir, [D + " (a directory holding: vmlinuz )"]),
                            ("an empty image directory of that name", there_empty_dir, [D + " (a directory holding: )"]),
                            ("a file where the image directory would be", there_file, [D + " (not a directory)"]),
                            ("a dangling link where the image directory would be", there_link, [D + " (not a directory)"]),
                            ("a GRUB script of that name", there_script, [S]),
                            ("a dangling link where the GRUB script would be", there_script_link, [S]),
                            ("both", there_both, [D, S])):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            do(t)
            before = written(t)
            for mode in ((), ("--safe-only",)):
                p = install(t, *mode)
                check(p.returncode != 0 and "there is no record of a kernel named s2r, and yet this is there" in p.stderr and all(f"{t}/{n}" in p.stderr for n in names)
                      and "Nothing installed" in p.stderr and written(t) == before and os.path.lexists(os.path.join(t, D if D in names[0] else S))
                      and state(t) is None and not os.path.exists(os.path.join(t, "modules", REL)) and calls(t, "mkinitcpio") == [] and cfg_of(t) == regular_section(REG),
                      f"install {' '.join(mode)} with {what} and no record: refused before anything is written, saying what is there; it is left as it was", p.stdout + p.stderr)
    # Something that appears between the first checks and its creation (here: while grub-probe runs). The creation
    # fails; what this run had created by then is taken back, and the thing that appeared is not.
    made = {"the module tree": (f"modules/{REL}/theirs", f"mkdir -p {{t}}/modules/{REL} && echo theirs > {{t}}/modules/{REL}/theirs", "couldn't create", []),
            "the record": ("state/s2r", "echo theirs > {t}/state/s2r", "couldn't create the record", [f"modules/{REL}"]),
            "the image directory": (D + "/theirs", "mkdir -p {t}/" + D + " && echo theirs > {t}/" + D + "/theirs", "couldn't create", [f"modules/{REL}", "state/s2r"]),
            "the GRUB script": (S, "echo theirs > {t}/" + S, "couldn't create", [f"modules/{REL}", "state/s2r", D])}
    for what, (path, hook, why, ours) in made.items():
        for mode in ((), ("--safe-only",)):
            with tempfile.TemporaryDirectory() as t:
                setup(t)
                before = written(t)
                write(os.path.join(t, "calls/probe-hook"), hook.format(t=t) + "\n")
                p = install(t, *mode)
                now = written(t)
                # What is there now and wasn't before: the thing that appeared (and a directory it was made in), nothing else.
                top = path.split("/theirs")[0]
                only_theirs = (all(now.get(k) == v for k, v in before.items())
                               and all(k.rstrip("/") == top or k.startswith(top + "/") or top.startswith(k) for k in now if k not in before))
                check(p.returncode != 0 and why in p.stderr and only_theirs and os.path.isfile(os.path.join(t, path)) and open(os.path.join(t, path)).read() == "theirs\n"
                      and all(not os.path.lexists(os.path.join(t, o)) for o in ours if o != os.path.dirname(path) and o != path)
                      and all((f"{t}/{o}" in p.stderr) for o in ours) and f"{t}/{top}" not in (p.stderr.split("taken back", 1) + [""])[1] and "installed" not in p.stdout
                      and (("taken back" in p.stderr) == bool(ours) or bool(mode)),
                      f"install {' '.join(mode)} when {what} appears after the first checks: its creation fails; "
                      + (f"the {len(ours)} thing{'s' if len(ours) > 1 else ''} this run had created {'are' if len(ours) > 1 else 'is'} taken back, and named" if ours else "nothing had been created yet")
                      + "; what appeared is left where it is, untouched", p.stdout + p.stderr + str(sorted(set(now.items()) ^ set(before.items()))))
    # The two directories those live in, made by a first install that fails: gone again.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        os.rmdir(os.path.join(t, "state"))
        stub(t, "grub-mkconfig", "exit 1\n")
        p = install(t, "--safe-only")
        check(p.returncode != 0 and not os.path.exists(os.path.join(t, "boot/aurora-test")) and not os.path.exists(os.path.join(t, "state")),
              "install --safe-only failing where neither /boot/aurora-test nor the state directory was there before: both are gone again", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "boot/aurora-test/other/vmlinuz"), "another kernel\n")
        stub(t, "grub-mkconfig", "exit 1\n")
        before = written(t)
        p = install(t, "--safe-only")
        check(p.returncode != 0 and written(t) == before and "nothing of s2r is left behind" in p.stderr,
              "install --safe-only failing beside another kernel's image directory: that one is untouched", p.stdout + p.stderr)
    # A plain install that fails after its four things exist is what it was: left for remove.
    with tempfile.TemporaryDirectory() as t:
        setup(t, hook=False)
        stub(t, "grub-mkconfig", "exit 1\n")
        p = install(t)
        check(p.returncode != 0 and "not in grub.cfg yet" in p.stderr and state(t) == f"{REL}\nentries=plain\n" and images(t) == ["initramfs.img", "vmlinuz"] and "taken back" not in p.stderr,
              "a plain install whose grub-mkconfig fails: as before, installed and not in grub.cfg yet, nothing taken back", p.stdout + p.stderr)
        stub(t, "grub-mkconfig", "out=\nwhile (($#)); do [[ $1 == -o ]] && out=$2; shift; done\ncat " + t + "/regular > \"$out\"\n")
        p = run(t, "remove", "s2r")
        check(p.returncode == 0 and state(t) is None and images(t) is None and script_of(t) is None, "    and remove takes it away", p.stdout + p.stderr)


def scratch_dir():
    """The scratch directory the package is unpacked in is the first part of paths: checked by hand (Pullfrog on #136)."""
    for how, what in (("fail", "fails"), ("empty", "returns 0 and names nothing"), ("nodir", "names a directory that is not there")):
        for mode in ((), ("--safe-only",)):
            with tempfile.TemporaryDirectory() as t:
                setup(t)
                write(os.path.join(t, "calls/fail-mktemp"), how + "\n")
                before = written(t)
                p = install(t, *mode)
                check(p.returncode != 0 and "couldn't make a scratch directory (mktemp -d); nothing installed" in p.stderr and written(t) == before
                      and calls(t, "depmod") == [] and calls(t, "mkinitcpio") == [] and "installed" not in p.stdout and "taken back:" not in p.stderr,
                      f"install {' '.join(mode)} with a mktemp -d that {what}: it ends there; nothing unpacked, created or taken back", p.stdout + p.stderr)


def masked():
    """install --safe-masked-only and boot --safe-masked: the safe entry whose line masks systemd's five sleep targets."""
    MASKED_LINE = f"linux {K} {REG} {MASKS} sleepdrain.safe"
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        p = install(t, "--safe-masked-only")
        cfg, scr = cfg_of(t), script_of(t) or ""
        check(p.returncode == 0 and entry(cfg, SAFE) == MASKED_LINE and entry(cfg, SAFE, "initrd") == "initrd /aurora-test/s2r/initramfs-safe.img"
              and scr.count("menuentry ") == 1 and cfg.count("menuentry ") == 2 and f"--id {PLAIN} " not in scr + cfg and "apple_sep" not in scr + cfg
              and "systemd sleep targets masked" in scr and all(scr.count(f"systemd.mask={x}.target ") == 1 for x in TARGETS),
              "install --safe-masked-only: one entry, the safe one, its line what sleep-drain-safe masked-cmdline says for this kernel's path: the regular line, the five"
              " masks, the flag; no plain entry, and no word for the Secure Enclave's driver anywhere", p.stdout + p.stderr + cfg)
        check(calls(t, "mkinitcpio") == [f"mkinitcpio -k {REL} -A sleepdrain-safe -g {t}/boot/aurora-test/s2r/initramfs-safe.img.new"]
              and images(t) == ["initramfs-safe.img", "mkinitcpio-safe.log", "vmlinuz"] and state(t) == f"{REL}\nentries=safe-masked\n"
              and "systemd's sleep targets masked in it" in p.stdout and "asks nothing of the Secure Enclave's driver" in p.stdout and "test-kernel boot s2r --safe-masked" in p.stdout,
              "    one image, the safe one; the state file says entries=safe-masked; install says the entry asks nothing of the enclave's driver, and how to boot it",
              p.stdout + str(images(t)) + str(state(t)))
        p = run(t, "list")
        check(kernels(p.stdout) == f"s2r\t{REL}\tsafe entry only, systemd's sleep targets masked (--safe-masked-only): in grub.cfg\n", "    list says which kind it has", p.stdout + p.stderr)
        p = run(t, "boot", "s2r")
        check(p.returncode != 0 and "s2r has only the safe entry (installed with --safe-masked-only): test-kernel boot s2r --safe-masked" in p.stderr and nxt(t) is None,
              "    boot s2r: refused, it has only the safe entry, and the option that boots it is named", p.stdout + p.stderr)
        p = run(t, "boot", "s2r", "--safe-sepro")
        check(p.returncode != 0 and "s2r's safe entry is the kind with systemd's sleep targets masked" in p.stderr and "test-kernel boot s2r --safe-masked" in p.stderr
              and "Nothing selected" in p.stderr and nxt(t) is None,
              "    boot s2r --safe-sepro: refused, saying which kind this kernel's safe entry is; nothing selected", p.stdout + p.stderr)
        for args in (["boot", "s2r", "--safe-masked"], ["boot", "--safe-masked", "s2r"]):
            p = run(t, *args)
            check(p.returncode == 0 and nxt(t) == SAFE and f"the next restart boots s2r ({REL}) once, as a safe boot" in p.stdout
                  and "with systemd's five sleep targets masked from the start" in p.stdout and "only a write to /sys/power/state" in p.stdout
                  and "asks nothing of the Secure Enclave's driver" in p.stdout and "asked to open its store read-only" not in p.stdout,
                  f"    {' '.join(args)}: selected and read back; it says no sleep starts through systemd in that boot, and that the enclave's store isn't asked read-only",
                  p.stdout + p.stderr)
            os.remove(os.path.join(t, "next"))
        for args in (["boot", "s2r", "--safe-masked", "--safe-sepro"], ["boot", "s2r", "--safe-masked", "--safe-masked"], ["install", "--safe-only", "--safe-masked-only", "a", "b"],
                     ["install", "--safe-masked-only", "a"]):
            p = run(t, *args)
            check(p.returncode == 2 and "[--nosep | --safe-only | --safe-masked-only]" in p.stderr and "[--nosep | --safe-sepro | --safe-masked]" in p.stderr and nxt(t) is None,
                  f"    {' '.join(args)}: the usage, which names both kinds", p.stderr)
        stub(t, "grub-reboot", "exit 0\n")
        p = run(t, "boot", "s2r", "--safe-masked")
        check(p.returncode != 0 and f"the next entry isn't {SAFE}: none is set" in p.stderr and "the next restart" not in p.stdout,
              "    boot s2r --safe-masked with a grub-reboot that returns 0 and writes nothing: refused by the read-back", p.stdout + p.stderr)
        stub(t, "grub-reboot", f'echo "$1" > {t}/next\n')
        # The entry's line, by the script's own reading.
        good = cfg_of(t)
        cases = [(f"without the mask of {x}.target", f" systemd.mask={x}.target", "", f"it has systemd.mask={x}.target 0 times, not once") for x in TARGETS]
        cases += [("with one mask twice", " sleepdrain.safe", " systemd.mask=suspend.target sleepdrain.safe", "it has systemd.mask=suspend.target 2 times, not once"),
                  ("with a mask of something that only looks like one", " systemd.mask=hibernate.target", " systemd.mask=hibernate.targets", "it has systemd.mask=hibernate.target 0 times"),
                  ("without sleepdrain.safe", " sleepdrain.safe", "", "its last word isn't sleepdrain.safe"),
                  ("with a word after sleepdrain.safe", " sleepdrain.safe", " sleepdrain.safe single", "its last word isn't sleepdrain.safe"),
                  ("with a -- before the masks", f" {MASKS}", f" -- {MASKS}", "it has a -- in it"),
                  ("with a quote in it", " quiet", ' "quiet"', "a character GRUB may read another way"),
                  ("that is a sep-ro line", MASKS, SEP_RO, "it has systemd.mask=sleep.target 0 times")]
        for what, old, new, why in cases:
            bad = good.replace(MASKED_LINE, MASKED_LINE.replace(old, new))
            assert bad != good, what
            write(os.path.join(t, "boot/grub/grub.cfg"), bad)
            p = run(t, "boot", "s2r", "--safe-masked")
            check(p.returncode != 0 and why in p.stderr and "isn't a masked safe one" in p.stderr and "nothing selected" in p.stderr and nxt(t) is None,
                  f"    boot s2r --safe-masked with a safe entry {what}: refused, nothing selected", p.stdout + p.stderr)
        write(os.path.join(t, "boot/grub/grub.cfg"), good.replace(f"linux /vmlinuz-linux-aurora {REG}\n", f"linux /vmlinuz-linux-aurora {REG} loglevel=3\n"))
        p = run(t, "boot", "s2r", "--safe-masked")
        check(p.returncode != 0 and "made from another command line than the regular entry has now" in p.stderr and nxt(t) is None,
              "    boot s2r --safe-masked after the regular entry's line changed: refused", p.stdout + p.stderr)
        write(os.path.join(t, "boot/grub/grub.cfg"), good)
        assert run(t, "boot", "s2r", "--safe-masked").returncode == 0
        p = run(t, "unselect")
        check(p.returncode == 0 and nxt(t) is None and f"cleared the selection of {SAFE}" in p.stdout, "    unselect clears its selection", p.stdout + p.stderr)
        assert run(t, "boot", "s2r", "--safe-masked").returncode == 0
        p = run(t, "remove", "s2r")
        check(p.returncode == 0 and cfg_of(t) == regular_section(REG) and script_of(t) is None and images(t) is None and state(t) is None and nxt(t) is None
              and not os.path.exists(os.path.join(t, "modules", REL)), "    remove: everything of it gone, the selection unset", p.stdout + p.stderr)
    # The other way round: a kernel whose safe entry is the sep-ro kind.
    for mode, what in ((("--safe-only",), "--safe-only"), ((), "both entries")):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            assert install(t, *mode).returncode == 0
            p = run(t, "boot", "s2r", "--safe-masked")
            check(p.returncode != 0 and "s2r's safe entry is the kind that asks the Secure Enclave's driver for a read-only store" in p.stderr
                  and "test-kernel boot s2r --safe-sepro" in p.stderr and "Nothing selected" in p.stderr and nxt(t) is None,
                  f"boot s2r --safe-masked on a kernel installed with {what}: refused, saying which kind its safe entry is", p.stdout + p.stderr)
            p = run(t, "boot", "s2r", "--safe-sepro")
            check(p.returncode == 0 and nxt(t) == SAFE, "    and --safe-sepro still selects it", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t, hook=False)
        assert install(t).returncode == 0
        p = run(t, "boot", "s2r", "--safe-masked")
        check(p.returncode != 0 and "s2r has no safe entry" in p.stderr and nxt(t) is None, "boot s2r --safe-masked on a kernel with the plain entry only: no safe entry", p.stdout + p.stderr)
    # A regular line that masks some of them already: none is said twice.
    for own, rest in (("systemd.mask=suspend.target", [x for x in TARGETS if x != "suspend"]), (MASKS, [])):
        with tempfile.TemporaryDirectory() as t:
            reg = f"root=UUID=aaaa rw {own} quiet"
            setup(t, regular=reg)
            p = install(t, "--safe-masked-only")
            want = f"linux {K} {reg}" + "".join(f" systemd.mask={x}.target" for x in rest) + " sleepdrain.safe"
            check(p.returncode == 0 and entry(cfg_of(t), SAFE) == want and all(want.count(f"systemd.mask={x}.target ") == 1 for x in TARGETS),
                  f"install --safe-masked-only with a regular line that masks {'one' if rest else 'all five'} already: each of the five is in the entry's line once", p.stdout + p.stderr + cfg_of(t))
            p = run(t, "boot", "s2r", "--safe-masked")
            check(p.returncode == 0 and nxt(t) == SAFE, "    and it is selected", p.stdout + p.stderr)
    # What it can't do, it doesn't half do: nothing left behind.
    fails_ = (("the sleepdrain-safe hook isn't installed", dict(hook=False), None, None, "the sleepdrain-safe mkinitcpio hook isn't installed"),
              ("a regular line sleep-drain-safe refuses (a quote)", dict(regular='root=UUID=aaaa rw "quiet"'), None, None, "masked-cmdline failed"),
              ("a regular line with one mask twice", dict(regular="root=UUID=aaaa rw systemd.mask=sleep.target systemd.mask=sleep.target"), None, None, "exactly once"),
              ("a sleep-drain-safe without masked-cmdline", {}, "echo 'usage: sleep-drain-safe boot | status | sepro-cmdline' >&2; exit 2\n", None, "masked-cmdline failed: usage: sleep-drain-safe"),
              ("a sleep-drain-safe that prints the sep-ro line for it", {}, f"echo '{REG} {SEP_RO} sleepdrain.safe'\n", None, "can't be a safe entry's (it has systemd.mask=sleep.target 0 times"),
              ("a sleep-drain-safe that prints four of the five", {}, f"echo '{REG} {MASKS.replace(' systemd.mask=hibernate.target', '')} sleepdrain.safe'\n", None, "it has systemd.mask=hibernate.target 0 times"),
              ("mkinitcpio failing for the safe image", {}, None, "mk-fail-safe", "mkinitcpio failed for the safe image"),
              ("a safe image that doesn't show the hook", {}, None, "no-hook", "the safe image as built has no sleepdrain-safe hook"),
              ("grub-mkconfig failing", {}, None, "grub", "grub.cfg wasn't taken"))
    for what, kw, safe_stub, flag, why in fails_:
        with tempfile.TemporaryDirectory() as t:
            setup(t, **kw)
            safe = None
            if safe_stub:
                stub(t, "fake-safe", safe_stub)
                safe = os.path.join(t, "bin/fake-safe")
            if flag == "grub":
                stub(t, "grub-mkconfig", "exit 1\n")
            elif flag:
                write(os.path.join(t, "calls", flag), "")
            before = written(t)
            p = install(t, "--safe-masked-only", safe=safe)
            check(p.returncode != 0 and why in p.stderr and "--safe-masked-only" in p.stderr and written(t) == before and nxt(t) is None and "installed" not in p.stdout,
                  f"install --safe-masked-only with {what}: it fails, named by its own option, and nothing is installed or left behind", p.stdout + p.stderr)
    # A candidate grub.cfg whose entry would lack a mask: refused before it replaces the live one.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        mk = os.path.join(t, "bin/grub-mkconfig")
        write(mk, open(mk).read().replace('    "$s"\n', '    "$s" | sed "s/ systemd.mask=suspend.target//"\n'), 0o755)
        before = written(t)
        p = install(t, "--safe-masked-only")
        check(p.returncode != 0 and "doesn't have the test kernel's entries as written" in p.stderr and written(t) == before,
              "install --safe-masked-only with a regeneration whose entry would lack one mask: the candidate is refused, nothing left behind", p.stdout + p.stderr)
    # The five words are the same in the three tools that each read them for themselves.
    root = os.path.dirname(TOOL)
    words = []
    for f in ("test-kernel", "sleep-drain-safe"):
        m = [l for l in open(os.path.join(root, f)).read().splitlines() if l.startswith("MASK_WORDS=")]
        words.append(m[0] if len(m) == 1 else None)
    check(words == [f'MASK_WORDS="{MASKS}"'] * len(words), "test-kernel and sleep-drain-safe have the same five mask words", str(words))


UNIT = r"""[Unit]
Description=Clean up modules from old kernels

[Service]
Type=oneshot
ExecStart=/bin/bash -exc 'for i in /usr/lib/modules/[0-9]*; do if [[ $${i##*/} = \'%v\' ]] || pacman -Qo "$${i}"; then continue; fi; rsync -AHXal "$${i}" /usr/lib/modules/.old/; rm -rf "$${i}"; done'

[Install]
WantedBy=basic.target
"""
# The drop-in as it was put in place by hand on the Mac, where it was seen to work, with this tool's own two comment lines.
DROPIN_EXEC = (r"""ExecStart=/bin/bash -exc 'for i in /usr/lib/modules/[0-9]*; do if [[ $${i##*/} = \'%v\' ]] || pacman -Qo "$${i}" """
               r"""|| grep -q -x -F -- "$${i##*/}" /var/lib/sleep-drain/test-kernels/* 2>/dev/null; then continue; fi; rsync -AHXal "$${i}" /usr/lib/modules/.old/; rm -rf "$${i}"; done'"""
               "\n")
DROPIN_TEXT = ("# Written by sleep-drain's test-kernel: the boot-time clean-up leaves the module trees of installed test kernels alone\n"
               "# (their releases are the first lines of the files in /var/lib/sleep-drain/test-kernels). It goes with the last of them.\n"
               "[Service]\nExecStart=\n" + DROPIN_EXEC)
BY_HAND = "# Written for sleep-drain's test-kernel (2026-11-30): leave the module trees of installed test kernels alone.\n[Service]\nExecStart=\n" + DROPIN_EXEC
DROPIN = "dropins/sleep-drain-test-kernels.conf"
IN_PLACE = "linux-modules-cleanup.service is on this system, and what systemd would run for it leaves test kernels' module trees alone: the drop-in's command and no other"
NOT_IN_PLACE = "linux-modules-cleanup.service is on this system, and what systemd would run for it does NOT leave test kernels' module trees alone: "
NO_UNIT = "linux-modules-cleanup.service isn't on this system: nothing moves module trees away at boot"
STOCK_EXEC = UNIT.splitlines()[5] + "\n"
# Later drop-ins, by name, of somebody else's: one that puts the package's command back, one that adds a second command.
RESET = "[Service]\nExecStart=\n" + STOCK_EXEC
SECOND = "[Service]\n" + STOCK_EXEC


def dropin(t):
    p = os.path.join(t, DROPIN)
    return open(p).read() if os.path.isfile(p) else None


def reloads(t):
    p = os.path.join(t, "calls/log")
    return sum(l == "systemctl daemon-reload" for l in (open(p).read().splitlines() if os.path.exists(p) else []))


def manager_reads(t):
    """The manager reads the unit's files as they are now, as at a boot or a daemon-reload made by somebody else: not a call of the tool's."""
    d = os.path.join(t, "calls/loaded")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    shutil.copy(os.path.join(t, "unit"), os.path.join(d, "unit"))
    for f in glob.glob(os.path.join(t, "dropins/*.conf")):
        shutil.copy(f, d)


def manager_has(t):
    d = os.path.join(t, "calls/loaded")
    return sorted(f for f in os.listdir(d) if f.endswith(".conf")) if os.path.isdir(d) else []


def second_pkg(t, rel="8.8.8-test"):
    """A second package, of another release, for a second test kernel."""
    tree = os.path.join(t, "pkg2/usr/lib/modules", rel)
    write(os.path.join(tree, "kernel/foo.ko"), "a module\n")
    with open(os.path.join(tree, "vmlinuz"), "wb") as f:
        f.write(b"another kernel\n")
    subprocess.run(["tar", "--zstd", "--owner=0", "--group=0", "-cf", os.path.join(t, "k2.pkg.tar.zst"), "-C", os.path.join(t, "pkg2"), "usr"], check=True)
    return os.path.join(t, "k2.pkg.tar.zst")


def module_trees():
    """The module tree has to outlast the regular boots between the install and the test boot. On the Mac it didn't:
    kernel-modules-hook's linux-modules-cleanup.service moved every test kernel's tree away at each boot, and four runs
    were made with a kernel that had none of its modules, while list, boot and the trial's check all passed."""
    # No such unit on the system: nothing is written, nothing reloaded, and it is said.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        p = install(t)
        check(p.returncode == 0 and dropin(t) is None and not os.path.exists(os.path.join(t, "dropins")) and reloads(t) == 0 and "boot-time clean-up" not in p.stdout,
              "install on a system without linux-modules-cleanup.service: no drop-in written, systemd not reloaded", p.stdout + p.stderr)
        p = run(t, "list")
        check(p.stdout.splitlines()[-1] == NO_UNIT and kernels(p.stdout) == f"s2r\t{REL}\tin grub.cfg; safe entry: in grub.cfg\n", "    list says the unit isn't on this system", p.stdout)
        p = run(t, "check", "s2r")
        check(p.returncode == 0 and "ok      " + NO_UNIT in p.stdout and "everything of s2r is in place" in p.stdout and "NOT OK" not in p.stdout
              and f"ok      its module tree is there: {t}/modules/{REL}/modules.dep" in p.stdout and "the entry aurora-test-s2r is in grub.cfg" in p.stdout
              and "the entry aurora-test-s2r-safe is in grub.cfg" in p.stdout and "initramfs-safe.img is there" in p.stdout and "it isn't selected for the next restart" in p.stdout,
              "    check s2r: every finding ok, exit 0", p.stdout + p.stderr)
    # The unit is there: every mode of install puts the drop-in in place, reloads, and says so before it says installed.
    for mode in ((), ("--safe-only",), ("--safe-masked-only",)):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            write(os.path.join(t, "unit"), UNIT)
            p = install(t, *mode)
            log = open(os.path.join(t, "calls/log")).read().splitlines()
            shows = [i for i, l in enumerate(log) if l.startswith("systemctl show -p ExecStart")]
            check(p.returncode == 0 and dropin(t) == DROPIN_TEXT and reloads(t) == 1 and log.index("systemctl daemon-reload") < log.index(f"depmod {REL}")
                  and shows and shows[-1] > log.index("systemctl daemon-reload") and shows[-1] < log.index(f"depmod {REL}")
                  and "the boot-time clean-up (linux-modules-cleanup.service) leaves this kernel's module tree alone" in p.stdout and "sleep-drain-test-kernels.conf written" in p.stdout
                  and "its command is the one systemd would run" in p.stdout
                  and stat.S_IMODE(os.stat(os.path.join(t, DROPIN)).st_mode) == 0o644 and os.listdir(os.path.join(t, "dropins")) == ["sleep-drain-test-kernels.conf"],
                  f"install {' '.join(mode)} with linux-modules-cleanup.service on the system: the drop-in is written with exactly the text that worked by hand (and two comment"
                  " lines), systemd is reloaded once and then asked what it would run, before anything of the kernel is unpacked, and install says so",
                  p.stdout + p.stderr + str(dropin(t)))
            p = run(t, "list")
            check(p.stdout.splitlines()[-1].startswith(IN_PLACE) and "sleep-drain-test-kernels.conf is there)" in p.stdout and "MODULES MISSING" not in p.stdout,
                  "    list: what systemd would run leaves the trees alone", p.stdout)
            p = run(t, "check", "s2r")
            check(p.returncode == 0 and "ok      " + IN_PLACE in p.stdout and "everything of s2r is in place" in p.stdout, "    check s2r: ok", p.stdout + p.stderr)
            p = run(t, "remove", "s2r")
            check(p.returncode == 0 and dropin(t) is None and not os.path.exists(os.path.join(t, "dropins")) and reloads(t) == 2
                  and "no test kernel is left: removed" in p.stdout and manager_has(t) == [],
                  "    remove, the last test kernel: the drop-in and its directory are gone, and systemd reloaded", p.stdout + p.stderr)
    # Two kernels: the drop-in is written once, stays while one is left, and goes with the last.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        assert install(t).returncode == 0
        ino = os.stat(os.path.join(t, DROPIN)).st_ino
        p = run(t, "install", second_pkg(t), "other")
        check(p.returncode == 0 and "sleep-drain-test-kernels.conf was there already" in p.stdout and os.stat(os.path.join(t, DROPIN)).st_ino == ino and dropin(t) == DROPIN_TEXT,
              "a second test kernel: the drop-in was there already, and isn't written again", p.stdout + p.stderr)
        p = run(t, "remove", "s2r")
        check(p.returncode == 0 and dropin(t) == DROPIN_TEXT and "no test kernel is left" not in p.stdout, "    remove one of the two: the drop-in stays", p.stdout + p.stderr)
        p = run(t, "list")
        check(p.stdout.splitlines()[-1].startswith(IN_PLACE) and kernels(p.stdout).startswith("other\t8.8.8-test\t"), "    list: the other one, and the trees left alone", p.stdout)
        p = run(t, "remove", "other")
        check(p.returncode == 0 and dropin(t) is None and "no test kernel is left: removed" in p.stdout, "    remove the last: the drop-in goes", p.stdout + p.stderr)
    # A file of that name with another text and the same command, loaded: the one put there by hand on the Mac. What the
    # manager would run is right, and that is said, with the file's text said beside it. install makes the text the tool's;
    # remove takes away only a text that is.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        write(os.path.join(t, DROPIN), BY_HAND)
        manager_reads(t)
        p = install(t)
        check(p.returncode == 0 and dropin(t) == DROPIN_TEXT and "had another text and has this tool's now" in p.stdout,
              "install with the drop-in put there by hand (another comment line), and loaded: it gets this tool's text, and install says it had another", p.stdout + p.stderr)
        write(os.path.join(t, DROPIN), BY_HAND)
        p = run(t, "check", "s2r")
        check(p.returncode != 0 and "NOT OK  " + NOT_IN_PLACE + "the unit's files changed on disk since systemd read them (NeedDaemonReload reads yes)" in p.stdout
              and "has another text than this tool's" in p.stdout,
              "    the file changed again and systemd not told: check says what the manager shows isn't what the next boot loads: NOT OK", p.stdout + p.stderr)
        manager_reads(t)
        p = run(t, "list")
        check(p.stdout.splitlines()[-1].startswith(IN_PLACE) and "has another text than this tool's)" in p.stdout,
              "    once systemd has read it: the command is the drop-in's, so the trees are left alone, and list says the file's text isn't the tool's", p.stdout)
        p = run(t, "remove", "s2r")
        check(p.returncode == 0 and dropin(t) == BY_HAND and "is left where it is: its text isn't this tool's" in p.stdout,
              "    remove with a text there that isn't this tool's: left where it is, and said", p.stdout + p.stderr)
    # The reviewer's case: every file is there to list, and a drop-in that sorts later decides what runs.
    for what, name, text, why in (("puts the package's command back", "zz-theirs.conf", RESET, "systemd would run the package's own command, which moves them away"),
                                  ("adds a second command, the package's", "zz-theirs.conf", SECOND, "systemd would run 2 commands for it, not the drop-in's alone"),
                                  ("puts another command in", "zz-theirs.conf", "[Service]\nExecStart=\nExecStart=/bin/true\n", "systemd would run another command than the drop-in's: /bin/true")):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            write(os.path.join(t, "unit"), UNIT)
            assert install(t).returncode == 0
            write(os.path.join(t, "dropins", name), text)
            manager_reads(t)
            cat = subprocess.run([os.path.join(t, "bin/systemctl"), "cat", "linux-modules-cleanup.service"], capture_output=True, text=True).stdout
            p = run(t, "check", "s2r")
            check(DROPIN_EXEC.strip() in cat.splitlines() and p.returncode != 0 and "NOT OK  " + NOT_IN_PLACE + why in p.stdout and "sleep-drain-test-kernels.conf is there)" in p.stdout,
                  f"check with a later drop-in that {what}: the tool's drop-in is still on disk and still listed by systemctl cat, and check says what systemd would run: NOT OK",
                  p.stdout + p.stderr)
            p = run(t, "list")
            check(p.stdout.splitlines()[-1].startswith(NOT_IN_PLACE + why), "    list says the same", p.stdout)
            p = run(t, "boot", "s2r")
            check(p.returncode == 0 and nxt(t) == PLAIN and "WARNING: " + NOT_IN_PLACE + why in p.stderr, "    boot s2r: selected, with that as a warning", p.stdout + p.stderr)
            before = written(t)
            p = run(t, "install", second_pkg(t), "other")
            check(p.returncode != 0 and ("after the reload, what systemd would run" in p.stderr or "isn't a command this tool knows" in p.stderr) and "Nothing installed" in p.stderr
                  and written(t) == before and not os.path.exists(os.path.join(t, "state/other")) and "installed other" not in p.stdout,
                  f"    install of another kernel with that later drop-in there: it fails, nothing installed; the tool's drop-in, there before, stays", p.stdout + p.stderr)
    # The same later drop-in there before the first install: the install's own drop-in is taken back.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        write(os.path.join(t, "dropins/zz-theirs.conf"), RESET)
        manager_reads(t)
        before = written(t)
        for mode in ((), ("--safe-only",), ("--safe-masked-only",)):
            p = install(t, *mode)
            check(p.returncode != 0 and "after the reload, what systemd would run for linux-modules-cleanup.service is not" in p.stderr
                  and "systemd would run the package's own command" in p.stderr and written(t) == before and state(t) is None and calls(t, "depmod") == [],
                  f"install {' '.join(mode)} with a later drop-in that puts the package's command back: the files would all be there, and it fails on what systemd would run;"
                  " its own drop-in is taken back", p.stdout + p.stderr + str(sorted(set(written(t).items()) ^ set(before.items()))))
    # The file ours and the manager not having read it.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        assert install(t).returncode == 0
        shutil.rmtree(os.path.join(t, "calls/loaded"))
        p = run(t, "check", "s2r")
        check(p.returncode != 0 and "NOT OK  " + NOT_IN_PLACE + "systemd would run the package's own command" in p.stdout,
              "check when the drop-in is on disk and the manager goes by the unit alone: NOT OK", p.stdout + p.stderr)
        p = run(t, "install", second_pkg(t), "other")
        check(p.returncode == 0 and reloads(t) == 2 and manager_has(t) == ["sleep-drain-test-kernels.conf"],
              "    the next install reloads systemd though the file was there, and asks again what it would run", p.stdout + p.stderr)
    # A mask (Pullfrog on #141). LoadState reads masked for one made for good and for one that lasts this boot only;
    # only the first means the clean-up can't run at the next boot. While it is masked the manager shows no command.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        write(os.path.join(t, "calls/masked"), "masked\n")
        p = install(t)
        check(p.returncode == 0 and dropin(t) is None and reloads(t) == 0 and "is masked for good (UnitFileState reads masked) and can't run; no drop-in is written" in p.stdout,
              "install with the unit masked for good: installed, no drop-in written, and it says why none is needed", p.stdout + p.stderr)
        p = run(t, "list")
        check(p.stdout.splitlines()[-1] == "linux-modules-cleanup.service isn't on this system to run (it is masked for good: UnitFileState reads masked): nothing moves module trees away at boot",
              "    list says it is masked for good", p.stdout)
        p = run(t, "check", "s2r")
        check(p.returncode == 0 and "ok      linux-modules-cleanup.service isn't on this system to run (it is masked for good" in p.stdout, "    check s2r: ok", p.stdout + p.stderr)
        # The same kernel, and the mask one that lasts this boot only: nothing guards the tree at the next.
        write(os.path.join(t, "calls/masked"), "masked-runtime\n")
        RUNTIME = "linux-modules-cleanup.service is on this system and masked for this boot only (UnitFileState reads masked-runtime): the mask is gone at the next boot"
        p = run(t, "check", "s2r")
        check(p.returncode != 0 and "NOT OK  " + RUNTIME in p.stdout and "NOT known to be safe from it" in p.stdout and "1 of these don't hold" in p.stdout
              and "everything of s2r is in place" not in p.stdout,
              "check with the unit masked for this boot only: NOT OK, exit non-zero; a mask that is gone at the next boot is not protection", p.stdout + p.stderr)
        p = run(t, "list")
        check(p.stdout.splitlines()[-1].startswith(RUNTIME), "    list says which kind of mask it is", p.stdout)
        p = run(t, "boot", "s2r")
        check(p.returncode == 0 and nxt(t) == PLAIN and "WARNING: " + RUNTIME in p.stderr, "    boot s2r: selected, with that as a warning", p.stdout + p.stderr)
        before = written(t)
        p = run(t, "install", second_pkg(t), "other")
        check(p.returncode != 0 and "masked for this boot only (UnitFileState reads masked-runtime)" in p.stderr and "systemctl unmask --runtime linux-modules-cleanup.service" in p.stderr
              and "Nothing installed" in p.stderr and written(t) == before and not os.path.exists(os.path.join(t, "state/other")),
              "    install of another kernel: it fails, saying what the mask is and how to go on; nothing installed, no drop-in written on a guess", p.stdout + p.stderr)
        # A mask systemd doesn't name as either kind: not known.
        for odd in ("bad", "", "disabled"):
            write(os.path.join(t, "calls/masked"), odd + "\n")
            p = run(t, "check", "s2r")
            q = run(t, "install", second_pkg(t), "other")
            check(p.returncode != 0 and "NOT OK  systemd couldn't be asked about linux-modules-cleanup.service" in p.stdout and q.returncode != 0 and "Nothing installed" in q.stderr
                  and written(t) == before,
                  f"check and install with LoadState masked and UnitFileState reading {odd!r}: not known, NOT OK, nothing installed", p.stdout + q.stderr)
    # A runtime mask with the tool's drop-in already in place and loaded: still not shown, so still NOT OK.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        assert install(t).returncode == 0 and run(t, "check", "s2r").returncode == 0
        write(os.path.join(t, "calls/masked"), "masked-runtime\n")
        p = run(t, "check", "s2r")
        check(p.returncode != 0 and "masked for this boot only" in p.stdout and "sleep-drain-test-kernels.conf is there)" in p.stdout,
              "check with the drop-in in place and the unit then masked for this boot: what it would run at the next can't be read, so NOT OK, with the file said to be there",
              p.stdout + p.stderr)
        os.remove(os.path.join(t, "calls/masked"))
        p = run(t, "check", "s2r")
        check(p.returncode == 0 and "ok      " + IN_PLACE in p.stdout, "    the mask off again: ok", p.stdout + p.stderr)
    for mode in ((), ("--safe-only",), ("--safe-masked-only",)):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            write(os.path.join(t, "unit"), UNIT)
            write(os.path.join(t, "calls/masked"), "masked-runtime\n")
            before = written(t)
            p = install(t, *mode)
            check(p.returncode != 0 and "masked for this boot only" in p.stderr and "Nothing installed" in p.stderr and written(t) == before and dropin(t) is None
                  and calls(t, "depmod") == [] and "installed" not in p.stdout,
                  f"install {' '.join(mode)} with the unit masked for this boot only: it fails before anything is unpacked; nothing installed", p.stdout + p.stderr)
    # What this systemd prints for the two kinds of mask, where it has a unit of each kind (read only).
    r = subprocess.run(["systemctl", "list-unit-files", "--state=masked,masked-runtime", "--no-legend"], capture_output=True, text=True)
    kinds = {}
    for l in r.stdout.splitlines():
        w = l.split()
        if len(w) >= 2 and w[1] in ("masked", "masked-runtime") and w[1] not in kinds:
            kinds[w[1]] = w[0]
    for kind, unit in sorted(kinds.items()):
        got = [subprocess.run(["systemctl", "show", "-p", prop, "--value", unit], capture_output=True, text=True).stdout.strip() for prop in ("LoadState", "UnitFileState", "ExecStart")]
        check(got == ["masked", kind, ""], f"a unit this system has {kind} ({unit}): LoadState masked, UnitFileState {kind}, no command shown, as the fixture has it", str(got))
    if len(kinds) < 2:
        print(f"skip this system has no unit of {'either kind of mask' if not kinds else 'the other kind of mask'}: the fixture's form of it is not held against a live one in this run")
    # systemd not answering is not a system without the unit.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        assert install(t).returncode == 0
        write(os.path.join(t, "calls/systemctl-broken"), "")
        p = run(t, "check", "s2r")
        check(p.returncode != 0 and "NOT OK  systemd couldn't be asked about linux-modules-cleanup.service" in p.stdout and "is NOT known" in p.stdout and NO_UNIT not in p.stdout,
              "check when systemctl fails: not taken for a system without the unit; NOT OK, not known", p.stdout + p.stderr)
        p = run(t, "list")
        check("systemd couldn't be asked about linux-modules-cleanup.service" in p.stdout.splitlines()[-1], "    list says so", p.stdout)
        before = written(t)
        p = run(t, "install", second_pkg(t), "other")
        check(p.returncode != 0 and "systemd couldn't be asked whether linux-modules-cleanup.service is on this system" in p.stderr and "Nothing installed" in p.stderr and written(t) == before,
              "    install: it fails, nothing installed", p.stdout + p.stderr)
    # What stops an install, in every mode, with nothing installed or left behind.
    stops = (("a linux-modules-cleanup.service whose command isn't the one this tool knows", lambda t: write(os.path.join(t, "unit"), UNIT.replace("rsync -AHXal", "rsync -a")),
              "its command isn't the one this tool knows"),
             ("the drop-in's directory impossible to make", lambda t: write(os.path.join(t, "dropins"), "a file where the directory would be\n"), "couldn't create"),
             ("a directory where the drop-in would be", lambda t: os.makedirs(os.path.join(t, DROPIN)), "isn't a regular file"),
             ("a daemon-reload that fails", lambda t: write(os.path.join(t, "calls/reload-fails"), ""), "systemctl daemon-reload failed"),
             ("a daemon-reload after which systemd would still run the package's command", lambda t: write(os.path.join(t, "calls/reload-nothing"), ""), "after the reload, what systemd would run"))
    for what, do, why in stops:
        for mode in ((), ("--safe-only",), ("--safe-masked-only",)):
            with tempfile.TemporaryDirectory() as t:
                setup(t)
                write(os.path.join(t, "unit"), UNIT)
                do(t)
                before = written(t)
                p = install(t, *mode)
                check(p.returncode != 0 and why in p.stderr and "nothing installed" in p.stderr.lower() and written(t) == before and "installed" not in p.stdout
                      and calls(t, "depmod") == [] and state(t) is None,
                      f"install {' '.join(mode)} with {what}: it fails before the kernel is unpacked; nothing installed, and no drop-in left that this run made",
                      p.stdout + p.stderr + str(sorted(set(written(t).items()) ^ set(before.items()))))
    # The same two reload failures over a drop-in put there by hand: its text is put back.
    for flagname in ("reload-fails", "reload-nothing"):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            write(os.path.join(t, "unit"), UNIT)
            write(os.path.join(t, DROPIN), BY_HAND)
            write(os.path.join(t, "calls", flagname), "")
            p = install(t)
            check(p.returncode != 0 and dropin(t) == BY_HAND and "its earlier text is back" in p.stderr and state(t) is None,
                  f"install over another text with {flagname.replace('-', ' ')}: it fails, and the text that was there is back", p.stdout + p.stderr)
    # An install that fails later takes the drop-in back if this run made it, and leaves one that was there.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        stub(t, "grub-mkconfig", "exit 1\n")
        before = written(t)
        p = install(t, "--safe-only")
        check(p.returncode != 0 and written(t) == before and dropin(t) is None and "sleep-drain-test-kernels.conf" in p.stderr and reloads(t) == 2 and manager_has(t) == [],
              "install --safe-only that fails at grub.cfg: the drop-in this run wrote is taken back with everything else, and systemd reloaded again", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        assert run(t, "install", second_pkg(t), "other").returncode == 0
        stub(t, "grub-mkconfig", "exit 1\n")
        p = install(t, "--safe-only")
        check(p.returncode != 0 and dropin(t) == DROPIN_TEXT and state(t) is None and os.path.exists(os.path.join(t, "state/other")),
              "the same with another test kernel installed: the drop-in, which was there before this run, stays", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        write(os.path.join(t, "calls/probe-hook"), f"mkdir -p {t}/boot/aurora-test/s2r && echo theirs > {t}/boot/aurora-test/s2r/theirs\n")
        p = install(t)
        check(p.returncode != 0 and dropin(t) is None and state(t) is None and os.path.isfile(os.path.join(t, "boot/aurora-test/s2r/theirs")),
              "a plain install that fails before its four things exist: the drop-in it wrote is taken back too", p.stdout + p.stderr)
    # depmod leaving no modules.dep.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "calls/depmod-nothing"), "")
        before = written(t)
        p = install(t, "--safe-only")
        check(p.returncode != 0 and "depmod left no" in p.stderr and written(t) == before, "install --safe-only when depmod leaves no modules.dep: it fails, nothing left behind", p.stdout + p.stderr)
    # The tree gone since the install: what happened on the Mac. boot refuses in each of its forms, list and check say it.
    for mode, boots in (((), (["boot", "s2r"], ["boot", "s2r", "--safe-sepro"])), (("--safe-only",), (["boot", "s2r", "--safe-sepro"],)), (("--safe-masked-only",), (["boot", "s2r", "--safe-masked"],))):
        for what, gone in (("its whole module tree moved away", lambda t: shutil.rmtree(os.path.join(t, "modules", REL))),
                           ("modules.dep gone from its tree", lambda t: os.remove(os.path.join(t, "modules", REL, "modules.dep")))):
            with tempfile.TemporaryDirectory() as t:
                setup(t)
                assert install(t, *mode).returncode == 0
                for b in boots:
                    assert run(t, *b).returncode == 0 and nxt(t) is not None, b
                    os.remove(os.path.join(t, "next"))
                gone(t)
                for b in boots:
                    p = run(t, *b)
                    check(p.returncode != 0 and "s2r's module tree is gone" in p.stderr and "something removed it since the install; remove s2r and install it again" in p.stderr
                          and "Nothing selected" in p.stderr and nxt(t) is None and "the next restart" not in p.stdout,
                          f"{' '.join(b)} on a kernel installed with {' '.join(mode) or 'both entries'} and {what}: refused, nothing selected", p.stdout + p.stderr)
                p = run(t, "list")
                check(kernels(p.stdout).rstrip("\n").endswith(", MODULES MISSING") and kernels(p.stdout).count("\n") == 1, "    list says MODULES MISSING", p.stdout)
                p = run(t, "check", "s2r")
                check(p.returncode != 0 and "NOT OK  MODULES MISSING" in p.stdout and "1 of these don't hold" in p.stdout and "everything of s2r is in place" not in p.stdout,
                      "    check s2r: NOT OK, exit non-zero", p.stdout + p.stderr)
                p = run(t, "remove", "s2r")
                check(p.returncode == 0 and state(t) is None and images(t) is None, "    remove still takes the rest away", p.stdout + p.stderr)
    # check's other findings, one at a time.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        assert install(t).returncode == 0 and run(t, "boot", "s2r", "--safe-sepro").returncode == 0
        p = run(t, "check", "s2r")
        check(p.returncode == 0 and "it boots next (the safe entry)" in p.stdout, "check s2r with its safe entry selected: said, exit 0", p.stdout + p.stderr)
        good_cfg = cfg_of(t)
        for what, do, undo, why in (("its kernel image gone", lambda: os.rename(f"{t}/boot/aurora-test/s2r/vmlinuz", f"{t}/away"), lambda: os.rename(f"{t}/away", f"{t}/boot/aurora-test/s2r/vmlinuz"), "vmlinuz isn't there"),
                                    ("its safe image gone", lambda: os.rename(f"{t}/boot/aurora-test/s2r/initramfs-safe.img", f"{t}/away"),
                                     lambda: os.rename(f"{t}/away", f"{t}/boot/aurora-test/s2r/initramfs-safe.img"), "initramfs-safe.img isn't there"),
                                    ("its plain image gone", lambda: os.rename(f"{t}/boot/aurora-test/s2r/initramfs.img", f"{t}/away"),
                                     lambda: os.rename(f"{t}/away", f"{t}/boot/aurora-test/s2r/initramfs.img"), "initramfs.img isn't there"),
                                    ("its safe entry out of grub.cfg", lambda: write(f"{t}/boot/grub/grub.cfg", good_cfg.replace(f"--id {SAFE} ", "--id other ")),
                                     lambda: write(f"{t}/boot/grub/grub.cfg", good_cfg), f"the entry {SAFE} is NOT in grub.cfg"),
                                    ("grub.cfg as before any test kernel", lambda: write(f"{t}/boot/grub/grub.cfg", regular_section(REG)),
                                     lambda: write(f"{t}/boot/grub/grub.cfg", good_cfg), f"the entry {PLAIN} is NOT in grub.cfg")):
            do()
            p = run(t, "check", "s2r")
            check(p.returncode != 0 and "NOT OK  " in p.stdout and why in p.stdout and "don't hold" in p.stdout, f"check s2r with {what}: NOT OK, exit non-zero", p.stdout + p.stderr)
            undo()
        for args, rc, why in ((["check"], 2, "usage"), (["check", "s2r", "x"], 2, "usage"), (["check", "nothere"], 1, "nothere isn't installed")):
            p = run(t, *args)
            check(p.returncode == rc and why in p.stderr, f"{' '.join(args)}: refused", p.stderr)
        p = run(t, "check", "s2r", root=False)
        check(p.returncode != 0 and "run as root" in p.stderr, "check without root: refused", p.stderr)
        p = run(t)
        check("| check <name> |" in p.stderr, "the usage names check", p.stderr)
    # The tool's two commands against the test's own writing-out of them, and the state directory the drop-in names.
    src = open(TOOL).read()
    check(STOCK_EXEC in src and DROPIN_EXEC in src and 'STATE=${TK_STATE:-/var/lib/sleep-drain/test-kernels}' in src and "/var/lib/sleep-drain/test-kernels/*" in DROPIN_EXEC,
          "the unit's command and the drop-in's are in the tool as written out here, and the drop-in names the tool's own state directory")
    # Where the unit is really installed: the form systemd shows its command in is the one the fixture prints, so what
    # the tool reads here is what it would read there. (Read only; as whoever runs the test.)
    r = subprocess.run(["systemctl", "show", "-p", "ExecStart", "--value", "linux-modules-cleanup.service"], capture_output=True, text=True)
    live = [l for l in r.stdout.splitlines() if l.startswith("{ path=")]
    if r.returncode == 0 and live:
        rel = os.uname().release
        want = {" ".join(exec_words(x.strip()[len("ExecStart="):])).replace("%v", rel) for x in (STOCK_EXEC, DROPIN_EXEC)}
        argv = [l.split(" ; argv[]=", 1)[1].split(" ; ignore_errors=", 1)[0] for l in live]
        check(len(live) == 1 and argv[0] in want and live[0].startswith("{ path=/bin/bash ; argv[]=/bin/bash -exc for i in "),
              "linux-modules-cleanup.service as loaded on this system: systemctl show prints its one command in the form the fixture prints the package's or the drop-in's in",
              r.stdout)
    else:
        print("skip linux-modules-cleanup.service isn't loaded here: the fixture's form of its command is not held against the live unit in this run")


def one_at_a_time():
    """Pullfrog on #141: a remove of the last kernel could take the drop-in away under an install that had just verified it
    and not yet written its record. install, remove, boot and unselect hold one lock, to their last line."""
    HELD = "another test-kernel install, remove, boot or unselect is at work"
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        assert install(t).returncode == 0 and run(t, "boot", "s2r").returncode == 0
        before, n = written(t), len(open(os.path.join(t, "calls/log")).read().splitlines())
        with open(os.path.join(t, "lock"), "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            for args in (["install", second_pkg(t), "other"], ["remove", "s2r"], ["boot", "s2r", "--safe-sepro"], ["unselect"]):
                p = run(t, *args)
                check(p.returncode != 0 and HELD in p.stderr and "nothing done" in p.stderr and written(t) == before and nxt(t) == PLAIN
                      and len(open(os.path.join(t, "calls/log")).read().splitlines()) == n and p.stdout == "",
                      f"{args[0]} while the lock is held: it ends at once, saying another is at work; nothing read, written or selected", p.stdout + p.stderr)
            p, q = run(t, "list"), run(t, "check", "s2r")
            check(p.returncode == 0 and q.returncode == 0 and kernels(p.stdout).startswith("s2r\t"), "    list and check, which change nothing, need no lock", p.stdout + q.stdout)
        p = run(t, "unselect")
        check(p.returncode == 0 and nxt(t) is None, "    unselect once the lock is free: done", p.stdout + p.stderr)
    # The race itself: the last kernel removed while an install sits between its verified drop-in and its record.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        assert run(t, "install", second_pkg(t), "other").returncode == 0
        write(os.path.join(t, "calls/hold-mktemp"), "")
        first = install(t, start=True)
        deadline = time.time() + 60
        while not os.path.exists(os.path.join(t, "calls/holding")) and time.time() < deadline:
            time.sleep(0.05)
        mid_state, mid_dropin = state(t), dropin(t)
        p = run(t, "remove", "other")
        still = os.path.exists(os.path.join(t, "state/other")) and dropin(t) == DROPIN_TEXT and manager_has(t) == ["sleep-drain-test-kernels.conf"]
        write(os.path.join(t, "calls/release"), "")
        out, err = first.communicate(timeout=120)
        check(os.path.exists(os.path.join(t, "calls/holding")) and mid_state is None and mid_dropin == DROPIN_TEXT and p.returncode != 0 and HELD in p.stderr and still,
              "remove of the only other kernel while an install is between its verified drop-in and its record: the remove ends at once; that kernel and the drop-in stay",
              p.stdout + p.stderr)
        q = run(t, "check", "s2r")
        check(first.returncode == 0 and state(t) is not None and dropin(t) == DROPIN_TEXT and q.returncode == 0 and "ok      " + IN_PLACE in q.stdout,
              "    the install then finishes, and its kernel's module tree is guarded: check says so", out + err + q.stdout)
        os.remove(os.path.join(t, "calls/hold-mktemp"))
        p = run(t, "remove", "other")
        check(p.returncode == 0 and dropin(t) == DROPIN_TEXT and state(t) is not None, "    remove of the other afterwards: done, and the drop-in stays for the one that is left", p.stdout + p.stderr)
    # A failed install holds the lock through its taking-back.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(os.path.join(t, "unit"), UNIT)
        # systemctl's second daemon-reload is the one the taking-back makes: the lock is tried there.
        real = os.path.join(t, "bin/systemctl.real")
        os.rename(os.path.join(t, "bin/systemctl"), real)
        stub(t, "systemctl", f'if [[ $1 == daemon-reload ]]; then flock -n {t}/lock true && echo free >> {t}/calls/lockseen || echo held >> {t}/calls/lockseen; fi\nexec {real} "$@"\n')
        stub(t, "grub-mkconfig", "exit 1\n")
        p = install(t, "--safe-only")
        seen = open(os.path.join(t, "calls/lockseen")).read().split() if os.path.exists(os.path.join(t, "calls/lockseen")) else []
        check(p.returncode != 0 and seen == ["held", "held"] and dropin(t) is None,
              "an install that fails: the lock is held at its own reload and still at the reload its taking-back makes", p.stdout + p.stderr + str(seen))
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        os.makedirs(os.path.join(t, "lock"))
        before = written(t)
        p = install(t)
        check(p.returncode != 0 and "couldn't open the lock" in p.stderr and written(t) == before, "install when the lock can't be opened: refused, nothing done", p.stdout + p.stderr)


def unselect():
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        assert install(t).returncode == 0
        for how, eid in ((["boot", "s2r"], PLAIN), (["boot", "s2r", "--safe-sepro"], SAFE)):
            assert run(t, *how).returncode == 0 and nxt(t) == eid
            p = run(t, "unselect")
            check(p.returncode == 0 and nxt(t) is None and f"cleared the selection of {eid}: the next restart is GRUB's default entry, the regular kernel" in p.stdout,
                  f"unselect after {' '.join(how)}: the selection of {eid} is cleared and read back, and it says the next restart is the default entry", p.stdout + p.stderr)
        p = run(t, "unselect")
        check(p.returncode == 0 and nxt(t) is None and "nothing is selected for the next restart" in p.stdout and "Nothing changed" in p.stdout,
              "unselect with nothing selected: says so, changes nothing", p.stdout + p.stderr)
        write(os.path.join(t, "calls/saved"), "regular\n")
        for other in ("sleep-drain-safe-sepro", "sleep-drain-safe", "aurora-testing", "xaurora-test-s2r", "0"):
            write(os.path.join(t, "next"), other + "\n")
            p = run(t, "unselect")
            check(p.returncode == 0 and nxt(t) == other and f"the next restart is the entry {other}, once: not one of test-kernel's" in p.stdout and "left as it is" in p.stdout,
                  f"unselect with another tool's entry selected ({other}): left alone, and said", p.stdout + p.stderr)
        write(os.path.join(t, "next"), "aurora-test-gone\n")
        p = run(t, "unselect")
        check(p.returncode == 0 and nxt(t) is None and "cleared the selection of aurora-test-gone" in p.stdout and "GRUB's default entry (regular)" in p.stdout,
              "unselect with an aurora-test entry of a kernel that isn't installed any more: cleared all the same; the saved default is named", p.stdout + p.stderr)
        write(os.path.join(t, "next"), SAFE + "\n")
        for flag, why in (("unset-fails", f"couldn't clear the selection: the next restart STILL boots {SAFE}"), ("unset-noop", f"the next entry still reads {SAFE}: NOT cleared"),
                          ("list-fails", "GRUB's environment block couldn't be read")):
            write(os.path.join(t, "calls", flag), "")
            p = run(t, "unselect")
            check(p.returncode != 0 and why in p.stderr and nxt(t) == SAFE and "cleared the selection" not in p.stdout,
                  f"unselect when {flag.replace('-', ' ')}: it fails and says the entry is still selected or not known; not called cleared", p.stdout + p.stderr)
            os.remove(os.path.join(t, "calls", flag))
        p = run(t, "unselect", "s2r")
        check(p.returncode == 2 and nxt(t) == SAFE, "unselect with an argument: the usage, nothing cleared", p.stderr)
        p = run(t, "unselect", root=False)
        check(p.returncode != 0 and "run as root" in p.stderr and nxt(t) == SAFE, "unselect without root: refused", p.stderr)
        p = run(t)
        check("| unselect |" in p.stderr, "the usage names unselect", p.stderr)


NOSEP = "aurora-test-s2r-nosep"


def nosep():
    """install --nosep: the plain install with one entry more, apple_sep on the kernel's module blacklist; boot --nosep."""
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        p = install(t, "--nosep")
        cfg = cfg_of(t)
        check(p.returncode == 0 and state(t) == f"{REL}\nentries=plain,safe,nosep\n" and entry(cfg, PLAIN) == PLAIN_LINE
              and entry(cfg, SAFE) == SAFE_LINE and entry(cfg, NOSEP) == f"{PLAIN_LINE} module_blacklist=apple_sep"
              and entry(cfg, NOSEP, "initrd") == "initrd /aurora-test/s2r/initramfs.img" and "boot s2r --nosep" in p.stdout
              and images(t) == ["initramfs-safe.img", "initramfs.img", "mkinitcpio-safe.log", "vmlinuz"] and nxt(t) is None,
              "install --nosep: the plain and safe entries as ever, a third on the plain image whose line ends with module_blacklist=apple_sep, entries=plain,safe,nosep, nothing selected",
              p.stdout + p.stderr + cfg + str(state(t)) + str(images(t)))
        p = run(t, "list")
        check(p.returncode == 0 and "entry without the Secure Enclave's driver: in grub.cfg" in kernels(p.stdout) and "boots next" not in p.stdout,
              "list names the entry without the Secure Enclave's driver", p.stdout + p.stderr)
        p = run(t, "check", "s2r")
        check(p.returncode == 0 and f"the entry {NOSEP} is in grub.cfg" in p.stdout and "everything of s2r is in place" in p.stdout,
              "check looks for it in grub.cfg", p.stdout + p.stderr)
        p = run(t, "list")
        check("safe entry: in grub.cfg" in kernels(p.stdout) and "no safe entry" not in p.stdout,
              "list still names its safe entry (entries=plain,safe,nosep is read as a kernel with one)", p.stdout)
        # check still holds such a kernel to its safe image and entry, and boot --nosep to the plain image.
        d = os.path.join(t, "boot/aurora-test/s2r")
        os.rename(f"{d}/initramfs-safe.img", f"{d}/aside")
        p = run(t, "check", "s2r")
        check(p.returncode != 0 and "initramfs-safe.img isn't there" in p.stdout, "check of a kernel with all three entries misses a safe image that is gone", p.stdout + p.stderr)
        os.rename(f"{d}/aside", f"{d}/initramfs-safe.img")
        os.rename(f"{d}/initramfs.img", f"{d}/aside")
        p = run(t, "boot", "s2r", "--nosep")
        check(p.returncode != 0 and nxt(t) is None and "its image isn't in" in p.stderr, "boot --nosep with the plain image gone: refused, nothing selected", p.stdout + p.stderr)
        os.rename(f"{d}/aside", f"{d}/initramfs.img")
        p = run(t, "boot", "s2r", "--nosep")
        check(p.returncode == 0 and nxt(t) == NOSEP and "module blacklist" in p.stdout and "keep the lid open" in p.stdout and "Not a safe boot" in p.stdout,
              "boot --nosep selects it, and says the disk is writable and the lid stays open", p.stdout + p.stderr + str(nxt(t)))
        p, q = run(t, "list"), run(t, "check", "s2r")
        check("boots next (the entry without the Secure Enclave's driver)" in p.stdout and "it boots next (the entry without the Secure Enclave's driver)" in q.stdout,
              "list and check say that it boots next", p.stdout + q.stdout)
        p = run(t, "boot", "s2r")
        check(p.returncode == 0 and nxt(t) == PLAIN, "boot without an option still selects the plain entry", p.stdout + p.stderr)
        p = run(t, "boot", "s2r", "--safe-sepro")
        check(p.returncode == 0 and nxt(t) == SAFE, "boot --safe-sepro still selects the safe entry", p.stdout + p.stderr)
        p = run(t, "boot", "s2r", "--nosep", "--safe-sepro")
        check(p.returncode == 2 and nxt(t) == SAFE, "two of the options: the usage, the selection as it was", p.stdout + p.stderr)
        run(t, "boot", "s2r", "--nosep")
        p = run(t, "unselect")
        check(p.returncode == 0 and nxt(t) is None and NOSEP in p.stdout, "unselect takes a selection of it back", p.stdout + p.stderr)
        # The entry in grub.cfg no longer keeps apple_sep out: not selected.
        cfgp = os.path.join(t, "boot/grub/grub.cfg")
        good = cfg_of(t)
        for what, bad, why in (("apple_sep gone from its list", good.replace(" module_blacklist=apple_sep", " module_blacklist=other"), "doesn't list apple_sep"),
                               ("a later list without apple_sep", good.replace(" module_blacklist=apple_sep", " module_blacklist=apple_sep module-blacklist=other"), "doesn't list apple_sep"),
                               ("a -- before its list", good.replace(" module_blacklist=apple_sep", " -- module_blacklist=apple_sep"), "it has a -- in it"),
                               ("no list at all", good.replace(" module_blacklist=apple_sep", ""), "doesn't list apple_sep"),
                               ("a line over the kernel's 2048 bytes", good.replace(" module_blacklist=apple_sep", " " + " ".join(f"w{i:04d}=1" for i in range(260)) + " module_blacklist=apple_sep"), "the kernel cuts it at 2048"),
                               ("another kernel's path", good.replace(f"linux {K} {REG} module_blacklist=apple_sep", f"linux /vmlinuz-linux-aurora {REG} module_blacklist=apple_sep"), "doesn't boot"),
                               ("the safe image", good.replace("initrd /aurora-test/s2r/initramfs.img\n}\nmenuentry 'Test kernel s2r (9.9.9-test), safe", "initrd /aurora-test/s2r/initramfs-safe.img\n}\nmenuentry 'Test kernel s2r (9.9.9-test), safe"), "doesn't load")):
            check(bad != good, f"(the test changed grub.cfg: {what})")
            write(cfgp, bad)
            p = run(t, "boot", "s2r", "--nosep")
            check(p.returncode != 0 and nxt(t) is None and why in p.stderr and "othing selected" in p.stderr,
                  f"boot --nosep with {what} in grub.cfg's entry: refused, nothing selected", p.stdout + p.stderr + str(nxt(t)))
        write(cfgp, good)
        run(t, "boot", "s2r", "--nosep")
        p = run(t, "remove", "s2r")
        check(p.returncode == 0 and nxt(t) is None and NOSEP not in cfg_of(t) and state(t) is None and images(t) is None,
              "remove takes the kernel, its three entries and a selection of the third away", p.stdout + p.stderr + cfg_of(t))
    # Without --nosep there is no such entry, and boot --nosep says so.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        install(t)
        p = run(t, "boot", "s2r", "--nosep")
        check(p.returncode != 0 and nxt(t) is None and "installed with --nosep" in p.stderr and NOSEP not in cfg_of(t),
              "boot --nosep of a kernel installed without it: refused, nothing selected", p.stdout + p.stderr)
        # And the id is then not its own (a kernel named s2r-nosep, from before the name was refused, has it for its
        # plain entry): check and list don't say it boots next, and remove leaves that selection.
        write(os.path.join(t, "next"), NOSEP + "\n")
        p = run(t, "check", "s2r")
        q = run(t, "list")
        check("it isn't selected for the next restart" in p.stdout and "boots next" not in kernels(q.stdout),
              "a pending aurora-test-s2r-nosep isn't taken for a selection of a kernel without that entry (check, list)", p.stdout + q.stdout)
        p = run(t, "remove", "s2r")
        check(p.returncode == 0 and nxt(t) == NOSEP and state(t) is None, "  and remove leaves that selection where it is", p.stdout + p.stderr + str(nxt(t)))
    # The line it is made from.
    LONG = ",".join(f"m{i:04d}" for i in range(170))
    for what, regular, want, entries in (
            ("a regular line with a module blacklist of its own", "root=UUID=aaaa rw module_blacklist=foo,bar quiet",
             "root=UUID=aaaa rw module_blacklist=foo,bar quiet module_blacklist=foo,bar,apple_sep", "plain,safe,nosep"),
            ("two lists, the kernel keeping the last", "root=UUID=aaaa rw module_blacklist=foo module-blacklist=bar",
             "root=UUID=aaaa rw module_blacklist=foo module-blacklist=bar module_blacklist=bar,apple_sep", "plain,safe,nosep"),
            ("a regular line that keeps apple_sep out already", "root=UUID=aaaa rw module_blacklist=x,apple_sep",
             "root=UUID=aaaa rw module_blacklist=x,apple_sep", "plain,nosep")):
        with tempfile.TemporaryDirectory() as t:
            setup(t, regular=regular)
            p = install(t, "--nosep")
            cfg = cfg_of(t)
            check(p.returncode == 0 and entry(cfg, NOSEP) == f"linux {K} {want}" and entry(cfg, PLAIN) == f"linux {K} {regular}" and state(t) == f"{REL}\nentries={entries}\n",
                  f"install --nosep with {what}: the entry's line is the plain one{'' if want == regular else ' and one more list, the last one repeated with apple_sep'} (entries={entries})",
                  p.stdout + p.stderr + cfg + str(state(t)))
            p = run(t, "boot", "s2r", "--nosep")
            check(p.returncode == 0 and nxt(t) == NOSEP, f"  and boot --nosep takes that line", p.stdout + p.stderr)
    for what, regular, why in (("a -- in the regular line", "root=UUID=aaaa rw -- init=/bin/sh", "it has a -- in it"),
                               ("a quote in the regular line", 'root=UUID=aaaa rw "quiet"', "a character GRUB may read another way"),
                               ("a GRUB variable in the regular line", "root=UUID=aaaa rw $extra", "a character GRUB may read another way"),
                               ("a module blacklist that would pass 1024 bytes", f"root=UUID=aaaa rw module_blacklist={LONG}", "the kernel drops one over 1024"),
                               ("a line that would pass the kernel's 2048 bytes", "root=UUID=aaaa rw " + " ".join(f"word{i:04d}=1" for i in range(182)), "2048 bytes")):
        with tempfile.TemporaryDirectory() as t:
            setup(t, regular=regular)
            before = written(t)
            p = install(t, "--nosep")
            check(p.returncode != 0 and why in p.stderr and "Nothing installed" in p.stderr and written(t) == before and nxt(t) is None,
                  f"install --nosep with {what}: refused before anything is written", p.stdout + p.stderr + str(sorted(set(written(t)) ^ set(before))))
    # The list at the kernel's limit: 1024 bytes are taken, 1025 dropped whole. (A list that long is one the regular line
    # has with apple_sep on it already: repeated, it would pass the line's own limit.)
    for n, ok in ((1024, True), (1025, False)):
        lst = "m" * (n - len(",apple_sep"))
        with tempfile.TemporaryDirectory() as t:
            setup(t, regular=f"root=UUID=aaaa rw module_blacklist={lst},apple_sep")
            before = written(t)
            p = install(t, "--nosep")
            if ok:
                check(p.returncode == 0 and (entry(cfg_of(t), NOSEP) or "").endswith(f" rw module_blacklist={lst},apple_sep"), f"install --nosep with a list that comes to {n} bytes: taken", p.stdout + p.stderr)
            else:
                check(p.returncode != 0 and "the kernel drops one over 1024" in p.stderr and written(t) == before, f"install --nosep with a list that comes to {n} bytes: refused, nothing written", p.stdout + p.stderr)
    # A regeneration that would write the entry another way: the candidate isn't taken.
    for what, sub in (("without its module blacklist", "s/ module_blacklist=apple_sep//"), ("on the safe image", "/nosep/,/^}/s/initramfs.img/initramfs-safe.img/")):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            mk = os.path.join(t, "bin/grub-mkconfig")
            body = open(mk).read()
            new = body.replace('    "$s"\n', f'    "$s" | sed "{sub}"\n')
            check(new != body, "(the test changed grub-mkconfig's stub)")
            write(mk, new, 0o755)
            before = cfg_of(t)
            p = install(t, "--nosep")
            check(p.returncode != 0 and "doesn't have the test kernel's entries as written" in p.stderr and cfg_of(t) == before,
                  f"install --nosep with a regeneration that would write the third entry {what}: the candidate is refused, grub.cfg as it was", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        before = written(t)
        pkg = os.path.join(t, "k.pkg.tar.zst")
        p = run(t, "install", "--nosep", pkg, "s2r-nosep")
        q = run(t, "install", "--nosep", "--safe-only", pkg, "s2r")
        r = run(t, "install", "--safe-only", "--nosep", pkg, "s2r")
        check(p.returncode != 0 and "can't end in -nosep" in p.stderr and q.returncode == 2 and r.returncode == 2 and written(t) == before,
              "a name ending in -nosep, and --nosep with --safe-only in either order: refused, nothing written", p.stderr + q.stderr + r.stderr)
        write(os.path.join(t, "state/s2r-nosep"), "7.7.7-test\nentries=plain\n")
        before = written(t)
        p = install(t)
        check(p.returncode != 0 and "s2r-nosep is installed" in p.stderr and written(t) == before,
              "a kernel whose name with -nosep is another kernel's: refused, nothing written", p.stdout + p.stderr)


def main():
    nosep()
    not_ours()
    module_trees()
    one_at_a_time()
    masked()
    scratch_dir()
    unselect()
    both_entries()
    plain_only()
    safe_only()
    space_and_names()
    print("all ok" if not fails else f"{fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
