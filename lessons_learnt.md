# Lessons Learnt: Pi + rpi-rgb-led-matrix + uv + boto3 + Firebase

Postmortem from getting `polar_plan_sign` running on real hardware for the first
time. Grouped by root cause, not chronology. If you're building something similar
(Raspberry Pi, `rpi-rgb-led-matrix` Python bindings via `uv`, AWS/Firebase calls,
tested via manual `sudo` runs before a systemd service exists), check these first.

## Contents
1. [Wrong Python headers despite correct toolchain detection](#1-wrong-python-headers-despite-correct-toolchain-detection)
2. [Missing `Imaging.h` for the Pillow interop shim](#2-missing-imagingh-for-the-pillow-interop-shim)
3. [Named AWS profiles don't survive `sudo`](#3-named-aws-profiles-dont-survive-sudo)
4. [`drop_privileges=True` breaks all home-directory file access](#4-drop_privilegestrue-breaks-all-home-directory-file-access)
5. [Permission-test red herring: mismatched cwd](#5-permission-test-red-herring-mismatched-cwd)
6. [`uv add <local-path>` can silently reuse a stale/broken build](#6-uv-add-local-path-can-silently-reuse-a-stalebroken-build)
7. [`sudo -E` doesn't reliably carry env vars across the privilege boundary](#7-sudo--e-doesnt-reliably-carry-env-vars-across-the-privilege-boundary)
8. [Blank panel with clean logs = hardware_mapping mismatch](#8-blank-panel-with-clean-logs--hardware_mapping-mismatch)

---

## 1. Wrong Python headers despite correct toolchain detection

**What broke:** `rgbmatrix` (hzeller's rpi-rgb-led-matrix Python bindings) built via
`uv add <local-path>` repeatedly produced a `core.so` with
`undefined symbol: PyThreadState_GetUnchecked`, even though CMake's configure step
correctly reported Python 3.12.14 for both compile (`-isystem .../cpython-3.12.14.../include/python3.12`)
and link (`libpython3.12.so`).

**Root cause:** A stray `CPATH=/usr/include/python3.13` environment variable (left
over from earlier ad-hoc troubleshooting) was silently prepended ahead of the
correct `-isystem` flag by gcc/g++. The compile used the wrong Python's headers
regardless of what the build tool reported or detected.

**Red herrings chased first:** wrong Python interpreter picked by uv's build
isolation (ruled out — it was correct); a Cython 3.3.0 regression (ruled out by
downgrading to 3.0.12 — identical failure).

**Rule for next time:** when a build *reports* using the correct toolchain but
produces ABI-mismatched output, check `CPATH` / `C_INCLUDE_PATH` /
`CPLUS_INCLUDE_PATH` before doubting the build tool. Get the literal compiler
invocation (`uv add --verbose`, grep for the actual `cc`/`c++` line and its
`-I`/`-isystem` flags) rather than trusting configure-step summary logs.

## 2. Missing `Imaging.h` for the Pillow interop shim

**What broke:** Once CPATH was fixed, the build failed on
`shims/pillow.c: fatal error: Imaging.h: No such file or directory`.

**Root cause:** `Imaging.h` is Pillow's *internal* build header — never shipped in
a normal `pip`/`uv`-installed Pillow wheel, only produced when Pillow is built from
source. `rgbmatrix`'s CMakeLists.txt assumes it's already on the include path with
no mechanism to provide it.

**Fix:** Download Pillow's sdist tarball, copy just `Imaging.h`, `ImPlatform.h`,
`Mode.h`, `Arrow.h`, `ImagingUtils.h` from `src/libImaging/` into `rgbmatrix`'s
`bindings/python/rgbmatrix/shims/` directory (already on that compile step's `-I`
path — no CMake changes needed).

**Before doing this, check whether you even need it:** confirm the app's driver
code actually calls the PIL-based `SetImage()` path. This project only used
`graphics.DrawText`/`DrawLine`, so the shim was dead code and merely getting it to
*compile* was sufficient — the exact Pillow version didn't matter. A project that
actually passes PIL images through this path needs the vendored `Imaging.h` to
match its runtime Pillow version's ABI, not just any version.

## 3. Named AWS profiles don't survive `sudo`

**What broke:** `boto3.Session(profile_name=...)` worked fine standalone but failed
with `ProfileNotFound` specifically when run under `sudo` for the real hardware
path.

**Root cause:** `sudo -E` does not reliably carry a named `~/.aws` profile lookup
across the privilege boundary the way you'd expect — `HOME` handling under `sudo`
is inconsistent (`always_set_home` in sudoers overrides `-E` for `HOME`
specifically, even when other vars pass through fine).

**Fix:** Stop using a named AWS profile. Use plain `AWS_ACCESS_KEY_ID` /
`AWS_SECRET_ACCESS_KEY` / `AWS_DEFAULT_REGION` env vars sourced from `.env` — these
survive privilege/UID changes because they're just process environment, not a file
boto3 has to go re-read from a possibly-wrong `HOME`.

**Rule for next time:** for any service that might run under a changing privilege
context (`sudo`, or a library that drops privileges internally — see #4), prefer
plain credential env vars over named profile files.

## 4. `drop_privileges=True` breaks all home-directory file access

**What broke:** Even after switching to env-var AWS credentials (#3), things kept
failing in new ways every time one more file needed to be read — AWS credentials,
then botocore's own bundled data files, then a Firebase service-account JSON key.
Each looked like a fresh, unrelated bug until the pattern was recognized.

**Root cause:** `RGBMatrixOptions.drop_privileges = True` makes the native driver
silently drop the process from root to the low-privilege `daemon` account (uid 1)
immediately after GPIO/hardware init. Two compounding problems:

- It does **not** call `initgroups()`/refresh supplementary groups when dropping.
  Confirmed empirically: `usermod -aG <owner-group> daemon` had **no effect** on
  what the dropped process could read, even though `id daemon` and
  `/proc/self/status` *inside* the dropped process both correctly showed the new
  group membership. Don't trust a group-based fix for this specific mechanism
  without testing it end-to-end — it looks like it should work and doesn't.
- The dropped-to `daemon` account can't traverse into the invoking user's home
  directory at all if that directory isn't world-traversable (this project's
  `/home/<user>` was `700`). That one directory permission blocks everything
  nested under it — the venv, fonts, secrets, all of it.

**Fix applied (testing-only patches, not final):** `chmod o+x` on the home
directory itself (traverse-only — doesn't expose directory listings or other
top-level dotfiles, which keep their own permissions), then `chmod o+r` on the
specific Firebase secret file. That second one is a real tradeoff: Claude Code's
own safety classifier blocked doing it silently for an actual credential file,
which was the right call — get explicit sign-off before loosening permissions on a
real secret, even on a single-user home device.

**Better long-term fix — pick one, don't just patch permissions forever:**
- (a) Keep every file the app needs to read under a path the dropped-to user can
  already reach without touching home-directory permissions, or
- (b) fetch/read everything needed *before* constructing the hardware driver
  (i.e. before privileges drop), or
- (c) don't drop privileges at all on a single-user personal device
  (`drop_privileges = False`) if the complexity isn't worth the security benefit, or
- (d) **the actual right answer**, already documented in this project's own
  runbook (Part 5.5) but not used during manual testing: run via a systemd service as the
  regular non-root user with just `CAP_SYS_NICE`/`AmbientCapabilities` for
  realtime scheduling. The process is then never root, and the internal
  privilege-drop path never triggers at all.

**Flag clearly for a rebuild:** the home-directory and world-readable-secret
workarounds above were only needed because of the manual `sudo uv run ...` testing
methodology. Default straight to the systemd/capabilities deployment instead of
ever invoking the app via raw `sudo`, and this entire category of bug disappears.

## 5. Permission-test red herring: mismatched cwd

**What happened:** While diagnosing #4, testing file access via
`sudo -u daemon <cmd>` from a plain SSH login shell (default cwd = the user's home
directory) gave misleading, inconsistent results compared to the real app, which
explicitly `cd`s into the project directory before running.

**Rule for next time:** don't debug privilege/permission issues from a
differently-configured shell than the one the real process actually runs under —
match cwd exactly. Better yet, `strace -f -e trace=openat` the actual failing call
to see the literal syscall, path, and errno rather than reasoning about
permissions abstractly from a different vantage point.

## 6. `uv add <local-path>` can silently reuse a stale/broken build

**What happened:** Iterating on a local path dependency's build config (CMakeLists
tweaks, deleting/regenerating Cython-generated files) didn't always produce a fresh
build on the next `uv add --reinstall` — a previously-cached broken build could get
silently reused.

**Rule for next time:** when changing a local path dependency's build inputs,
explicitly delete stale generated artifacts (e.g. a gitignored generated `core.cpp`
from Cython that won't regenerate if it already exists) and run `uv cache clean`
before re-testing, or you'll spend time debugging a fix that was never actually
built.

## 7. `sudo -E` doesn't reliably carry env vars across the privilege boundary

**What happened:** `sudo -E env HOME=X ...` and exporting vars via
`set -a; source .env; set +a` in the parent shell before `sudo -E` behaved
inconsistently for which variables actually crossed into the elevated process.

**Rule for next time:** when in doubt, source `.env` (or set the critical vars)
*inside* the already-elevated `sudo bash -c '...'` shell, rather than relying on
`-E` to faithfully carry the parent shell's exports across.

## 8. Blank panel with clean logs = hardware_mapping mismatch

**What happened:** Software ran end-to-end with zero errors — data fetched,
render calls made, driver constructed successfully — but the physical LED panel
stayed completely blank.

**Root cause:** `PANEL_HARDWARE_MAPPING=adafruit-hat-pwm` requires a physical
GPIO4-to-GPIO18 solder bridge modification on the Adafruit RGB Matrix Bonnet/HAT.
Without that mod, the wrong GPIO pin is used for the strobe signal — the driver
initializes without error and the panel just never lights up.

**Fix:** Use `adafruit-hat` (no `-pwm` suffix) unless the solder mod has actually
been done.

**Rule for next time:** for LED matrix panels specifically, "no error + blank
panel" almost always means a `hardware_mapping`/wiring mismatch, not an
application bug. Check that before deep-diving into application code when the
panel stays dark despite clean logs.

## 9. A writable SD card does not survive being switched off at the mains

**What happened:** The first sign was switched off at the mains while running and the
Raspberry Pi's SD card was corrupted, so the sign wouldn't boot.

**Root cause:** The root filesystem was writable, and journald (the default log
store) plus Python's `.pyc` files and any apt/system activity can write to it at any
moment. A power cut mid-write corrupts the filesystem. The sign itself keeps no
state, so none of those writes were needed.

**Fix:** Keep logs in RAM (`journald` `Storage=volatile`), stop `.pyc` writes
(`PYTHONDONTWRITEBYTECODE=1`), and run the root filesystem as a read-only overlay
with writes in RAM (`raspi-config` overlay file system), with a maintenance-mode
procedure for deploying. See `docs/runbook.md`, Part 6.

**Rule for next time:** an appliance that is switched off at the mains must not be
writing to its SD card while it runs. If it has no state, make the filesystem read-only.
