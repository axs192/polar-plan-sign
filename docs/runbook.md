# Runbook: set up and run polar_plan_sign

One script, front to back. Follow Parts 1–6 in order the first time; Parts 7–9 are for
afterwards (operating it, fixing it, rolling back). Nothing else is needed: the README is only
an overview.

**What you're building:** a Raspberry Pi driving a HUB75 LED matrix that rotates between
*this week's training* (planned running hours from the active plan in runplan, against
hours actually run) and a *goal of the day* from Firestore. It keeps **no state and writes
nothing to disk while running**, so in Part 6 the Pi is switched to a read-only root
filesystem with logs in RAM. After that, switching it off at the mains can't corrupt the SD
card.

**Where things run**

| Where | What |
|---|---|
| Your dev machine | Create the credentials (Part 2), test the code (Part 3), push it to the Pi (Part 5) |
| The Pi | Runs `polar-plan-sign.service`, reads DynamoDB (account `runplan_dev`, region `eu-west-2`) and Firestore every 30 minutes |

**Conventions used below.** Commands marked *(dev)* run on your dev machine, *(pi)* on the
Pi. On the dev machine set these once per shell and the commands below use them:

```bash
export PI_USER=<your login on the Pi>      # e.g. pi
export PI_HOST=<the Pi's hostname or IP>
```

Never paste real keys into chat, commits or this file.

**Where the code and the configuration live.** The code comes from a private GitHub repo and
is updated with `git pull`. All configuration and credentials live **outside** the repo, so a
pull (or a fresh clone) can never overwrite or leak them:

| | Dev machine | Pi |
|---|---|---|
| Code (from GitHub) | this checkout | `~/polar_plan_sign` |
| Settings and AWS key (`env` file) | `~/.config/polar-plan-sign/env` | `/etc/polar-plan-sign/env` |
| Firebase key | `~/.config/polar-plan-sign/firebase-service-account.json` | `/etc/polar-plan-sign/firebase-service-account.json` |

`.env.example` in the repo is only the template for the `env` file.

---

## Part 1. Before you start

You need:

- The Pi with the LED matrix HAT/bonnet and panel wired up, and a good-quality SD card
  (A1/A2 rated, known brand).
- Admin access to the `runplan_dev` AWS account (IAM), and the `gcloud` CLI logged in
  (`gcloud auth login`) to the `learning-application-ec6f2` Firebase project.
- This repo on your dev machine with `uv sync` done.
- Know whether you did the PWM solder-bridge mod on the HAT. Almost certainly not, in which
  case `PANEL_HARDWARE_MAPPING` stays `adafruit-hat`. Using `adafruit-hat-pwm` without the mod
  gives a blank panel with clean logs.

## Part 2. Create the credentials (dev)

The sign gets its own read-only identity in each cloud, so its access can be reasoned
about and revoked on its own. Make **one key for your dev machine and a separate one for
the Pi**, so either can be revoked independently.

### 2.1 AWS: a read-only IAM user in `runplan_dev`

The runplan CLI profile (`runplan-dev`) is an assumed role and can't be used on the Pi, so
create an IAM **user**. Use a profile with IAM admin rights as `<admin-profile>`:

```bash
aws iam create-user --user-name polar-plan-sign-pi --profile <admin-profile>

cat > /tmp/runplan-read-policy.json <<'JSON'
{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "ReadActivePlanPointer", "Effect": "Allow",
     "Action": "dynamodb:GetItem",
     "Resource": "arn:aws:dynamodb:eu-west-2:<account-id>:table/<plans-table>"},
    {"Sid": "ReadSessionsAndExercises", "Effect": "Allow",
     "Action": "dynamodb:Query",
     "Resource": [
       "arn:aws:dynamodb:eu-west-2:<account-id>:table/<sessions-table>",
       "arn:aws:dynamodb:eu-west-2:<account-id>:table/<actuals-table>"
     ]}
  ]
}
JSON
aws iam put-user-policy --user-name polar-plan-sign-pi \
  --policy-name polar-plan-sign-read-runplan \
  --policy-document file:///tmp/runplan-read-policy.json --profile <admin-profile>
rm /tmp/runplan-read-policy.json

# Run this twice: one key for your dev machine, one for the Pi (a user can hold two).
aws iam create-access-key --user-name polar-plan-sign-pi --profile <admin-profile>
```

Keep each key's `AccessKeyId` / `SecretAccessKey` in a place only you can see until you've
put it in the right `env` file (Part 3 for dev, Part 5 for the Pi).

### 2.2 Note the table names and find your `RUNPLAN_UID`

The repo is public, so the table names are **not written anywhere in it**: you supply them
in the env file (Parts 3.1 and 5.2) as `PLANS_DYNAMODB_TABLE`, `SESSIONS_DYNAMODB_TABLE` and
`ACTUALS_DYNAMODB_TABLE`. Find them now:

```bash
aws dynamodb list-tables --profile runplan-dev --region eu-west-2
# Note the three tables: the plans table, the sessions table and the exercise-data table.

# Your runplan user id (the Cognito `sub`) is the partition key of your plans:
aws dynamodb scan --table-name <plans-table> --projection-expression uid \
  --max-items 1 --profile runplan-dev --region eu-west-2
```

Use those three names for `<plans-table>`, `<sessions-table>` and `<actuals-table>` in the IAM
policy in 2.1 (do 2.1's `put-user-policy` after you've noted them).

### 2.3 Firebase: a read-only service account

```bash
PROJECT=learning-application-ec6f2

gcloud iam service-accounts create polar-plan-sign-reader \
  --project="$PROJECT" \
  --display-name="polar_plan_sign (RPi LED sign) - Firestore read-only"

gcloud projects add-iam-policy-binding "$PROJECT" \
  --member="serviceAccount:polar-plan-sign-reader@${PROJECT}.iam.gserviceaccount.com" \
  --role="roles/datastore.viewer" \
  --condition=None

# Config directory for this machine, outside the repo:
mkdir -p -m 700 ~/.config/polar-plan-sign

# Key for your dev machine:
gcloud iam service-accounts keys create ~/.config/polar-plan-sign/firebase-service-account.json \
  --iam-account=polar-plan-sign-reader@${PROJECT}.iam.gserviceaccount.com

# A SEPARATE key for the Pi (you copy it there in Part 5):
gcloud iam service-accounts keys create ~/.config/polar-plan-sign/firebase-service-account-pi.json \
  --iam-account=polar-plan-sign-reader@${PROJECT}.iam.gserviceaccount.com
chmod 600 ~/.config/polar-plan-sign/*.json
```

`roles/datastore.viewer` is project-wide: Firestore has no finer IAM than that.

**Find `FIREBASE_UID`.** The top-level `users` collection is empty by design (a document
with only subcollections isn't materialised), so use a collection-group query:

```bash
uv run python -c "
import firebase_admin
from firebase_admin import credentials, firestore
app = firebase_admin.initialize_app(credentials.Certificate('$HOME/.config/polar-plan-sign/firebase-service-account.json'))
docs = list(firestore.client(app).collection_group('learning').limit(1).stream())
print(docs[0].reference.path)   # -> users/<uid>/learning/<docId>
"
```

## Part 3. Prove it works on your dev machine, then publish it (dev)

### 3.1 Test it

```bash
cp .env.example ~/.config/polar-plan-sign/env
chmod 600 ~/.config/polar-plan-sign/env
$EDITOR ~/.config/polar-plan-sign/env
# Fill in: the dev AWS key, the three DynamoDB table names (2.2), RUNPLAN_UID, FIREBASE_UID, and set
# FIREBASE_SERVICE_ACCOUNT_PATH to the absolute path of your dev key,
# i.e. /home/<you>/.config/polar-plan-sign/firebase-service-account.json

set -a; source ~/.config/polar-plan-sign/env; set +a

uv run python -m polar_plan_sign --dry-run --fixtures --once   # no credentials needed
uv run python -m polar_plan_sign --dry-run --once              # real DynamoDB + Firestore
```

The first command renders sample data. The second must render the training screen from
your active plan and a goal. Check this week's planned hours against the runplan Planner,
and that "done" matches what you've actually run since Monday. If it says **NO ACTIVE
PLAN**, no plan is active in runplan (activate one in the Planner) or the log shows why AWS
refused (`Could not fetch the training plan`). Fix that here, not on the Pi.

### 3.2 Publish the code to GitHub (once)

The repo is **public**, so it must hold code only; everyone can read every file *and* the
whole history. Real config lives in `~/.config/polar-plan-sign/`, and `.gitignore` excludes
`.env` and `secrets/` as a safety net. Before the first commit, check:

```bash
git status --short --ignored        # .env, secrets/, .venv/ must show as "!!" (ignored)
git ls-files | grep -i -E '\.env$|secret|firebase.*\.json|\.pem$|\.key$'    # must print nothing
git ls-files -z | xargs -0 grep -n -i -E 'AKIA[0-9A-Z]{16}|BEGIN (RSA |EC )?PRIVATE KEY'   # must print nothing
```

Commit with your GitHub **no-reply** address, not your real email, because commit authors are
public (`gh api user --jq '.id'` gives the number):

```bash
git config user.email "<id>+<github-user>@users.noreply.github.com"   # this repo only
gh repo create <owner>/polar-plan-sign --public --source=. --remote=origin
git add -A && git commit -m "Initial commit"
git push -u origin main
```

If a secret is ever committed to a public repo, treat it as compromised: rotate it (7.3)
first; deleting the commit afterwards does not un-leak it.

**`main` is protected** (set once after the initial push): nobody can push to it directly,
including you; force-pushes and deleting the branch are blocked; every change goes through a
pull request and is squash-merged (the only merge style enabled), and the branch is deleted
after the merge. The day-to-day flow is:

```bash
git switch -c fix/<short-desc>       # or feat/..., chore/...
# ...change, commit...
git push -u origin HEAD
gh pr create --fill                  # then merge the PR on GitHub (squash)
```

No status check is required yet, because there is no CI workflow; add the check to the
protection rule when CI exists, or the PR could never satisfy it.

## Part 4. Prepare the Pi

1. **Flash a fresh SD card** with Raspberry Pi OS Lite using Raspberry Pi Imager. In the
   Imager's settings set the hostname, your username, Wi-Fi and enable SSH. Don't reuse a
   card that has been corrupted.
2. Boot it, then check you can `ssh ${PI_USER}@${PI_HOST}` *(dev)*.
3. Install the build tools and `uv` *(pi)*:

```bash
sudo apt update && sudo apt install -y git build-essential python3-dev cython3
curl -LsSf https://astral.sh/uv/install.sh | sh
# restart the shell (or source the profile line the installer prints), then:
uv --version
```

4. Check the environment is clean *(pi)*: `env | grep -E '^(CPATH|C_INCLUDE_PATH|CPLUS_INCLUDE_PATH)='`
   must print nothing. A stray `CPATH` silently compiles against the wrong Python's headers
   (`lessons_learnt.md` #1).

## Part 5. Install the sign on the Pi

The SD card is writable until Part 6, so everything is installed now.

### 5.1 Get the code onto the Pi from GitHub

The repo is public, so the Pi clones it over HTTPS with no GitHub login and no key *(pi)*:

```bash
git clone https://github.com/axs192/polar-plan-sign.git ~/polar_plan_sign
```

Because the repo is public and anyone can read it, it must only ever hold code: all settings
and keys stay outside it (next step). Pushing is only possible from your dev machine, where
you're signed in to GitHub, so the Pi can't change the repo.

Never edit files inside `~/polar_plan_sign` on the Pi. It's a pure copy of GitHub, and
`git status` there should always be clean. Your changes are made on the dev machine, pushed,
and pulled (Part 7.2).

### 5.2 Put the configuration and credentials on the Pi

These go in `/etc/polar-plan-sign/`, **outside** the checkout, so `git pull` and a re-clone
never touch them. The directory is readable only by root and your login.

```bash
sudo install -d -m 0750 -o root -g "$USER" /etc/polar-plan-sign
```

The settings and the **Pi's own** AWS key *(pi)*. The template is in the checkout:

```bash
sudo install -m 0640 -o root -g "$USER" ~/polar_plan_sign/.env.example /etc/polar-plan-sign/env
sudoedit /etc/polar-plan-sign/env
# Set: the Pi's AWS key + secret, the three DynamoDB table names (2.2), RUNPLAN_UID, FIREBASE_UID.
# Keep PANEL_HARDWARE_MAPPING=adafruit-hat.
# FIREBASE_SERVICE_ACCOUNT_PATH stays /etc/polar-plan-sign/firebase-service-account.json
```

The Firebase key, from your dev machine *(dev)*:

```bash
scp ~/.config/polar-plan-sign/firebase-service-account-pi.json \
  ${PI_USER}@${PI_HOST}:/tmp/firebase-service-account.json
ssh -t ${PI_USER}@${PI_HOST} 'sudo install -m 0640 -o root -g "$USER" \
  /tmp/firebase-service-account.json /etc/polar-plan-sign/firebase-service-account.json \
  && rm /tmp/firebase-service-account.json'
```

AWS credentials go in the env file as plain environment variables, **not** a `~/.aws`
profile: `rgbmatrix` can drop to the `daemon` user after the panel starts, which can't read
your home directory, so a profile file would silently stop working
(`lessons_learnt.md` #3, #4).

### 5.3 Install the Python dependencies *(pi)*

```bash
cd ~/polar_plan_sign
uv sync
```

### 5.4 Build the LED matrix library *(pi)*

`rgbmatrix` isn't on PyPI: build it from source and copy it into the venv.

```bash
cd ~
git clone https://github.com/hzeller/rpi-rgb-led-matrix.git
cd rpi-rgb-led-matrix
make build-python PYTHON=$(which python3)
cp -r bindings/python/rgbmatrix ~/polar_plan_sign/.venv/lib/python3.*/site-packages/

# Check it imports with the venv's own Python:
~/polar_plan_sign/.venv/bin/python -c "from rgbmatrix import RGBMatrix; print('rgbmatrix OK')"
```

If the import fails with `undefined symbol: PyThreadState_GetUnchecked`, the library was
built for a different Python than the venv's. Rebuild with
`make build-python PYTHON=$HOME/polar_plan_sign/.venv/bin/python` (`lessons_learnt.md` #1).
A missing `Imaging.h` is harmless for this project (`lessons_learnt.md` #2).

### 5.5 Create the service *(pi)*

Run it as a systemd service as your normal user, never via `sudo uv run ...` (that is what
triggered most of the privilege problems in `lessons_learnt.md` #4). This creates the unit
for whoever you're logged in as:

```bash
sudo tee /etc/systemd/system/polar-plan-sign.service >/dev/null <<EOF
[Unit]
Description=Polar Plan Sign
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${USER}
WorkingDirectory=${HOME}/polar_plan_sign

# Give Wi-Fi a moment to be usable; network-online.target alone isn't always enough.
ExecStartPre=/bin/sleep 20
ExecStart=${HOME}/polar_plan_sign/.venv/bin/python -m polar_plan_sign

EnvironmentFile=/etc/polar-plan-sign/env
Environment=PYTHONUNBUFFERED=1
# The sign must never write to the SD card (see Part 6), so no .pyc files either.
Environment=PYTHONDONTWRITEBYTECODE=1

# 30 s so a failing start can't loop quickly.
Restart=on-failure
RestartSec=30

# rgbmatrix's GPIO timing: without these the panel visibly flickers/tears.
Nice=-10
IOSchedulingClass=realtime
IOSchedulingPriority=0
AmbientCapabilities=CAP_SYS_NICE
CapabilityBoundingSet=CAP_SYS_NICE

[Install]
WantedBy=multi-user.target
EOF
```

`EnvironmentFile=` reads the same variables the code reads on your dev machine, from outside
the checkout. The capability lines let the
unprivileged user set the realtime scheduling the panel needs. There's no
`StandardOutput=`, so output goes to the journal.

### 5.6 Start it and check *(pi)*

```bash
# Only one program can drive the panel. If the old FlightTracker sign is installed:
sudo systemctl stop flighttracker 2>/dev/null; sudo systemctl disable flighttracker 2>/dev/null

sudo systemctl daemon-reload
sudo systemctl enable --now polar-plan-sign.service

sudo systemctl status polar-plan-sign       # active (running)
journalctl -u polar-plan-sign -f            # DynamoDB/Firestore lines, no tracebacks
```

Then look at the panel: the training screen (hours done / planned for the week, bar, hours
to go) and the goal screen should rotate every 7 seconds. If it's not right, see Part 8
before going on. **Don't do Part 6 until the sign works**: it makes changes harder.

## Part 6. Make it power-loss safe: run from RAM *(pi)*

**Why.** The first sign's SD card was corrupted when it was switched off at the mains while
the card was being written. journald logs, `.pyc` files and system housekeeping can all
write at any moment, and a power cut mid-write corrupts the filesystem. This sign needs none
of those writes, so we stop all of them: logs go to RAM, then the whole root filesystem
becomes read-only with writes going to a RAM overlay.

### 6.1 Logs in RAM

```bash
sudo mkdir -p /etc/systemd/journald.conf.d
sudo tee /etc/systemd/journald.conf.d/volatile.conf >/dev/null <<'CONF'
[Journal]
Storage=volatile
RuntimeMaxUse=16M
CONF
sudo systemctl restart systemd-journald
sudo rm -rf /var/log/journal          # old persistent logs, if any
journalctl --disk-usage               # now reports usage under /run/log/journal
```

Logs are now lost whenever the Pi reboots or loses power, so read them *before* power-cycling
a misbehaving sign. The 16 MB cap stops logs using up RAM.

### 6.2 Read-only root filesystem (overlayfs)

```bash
sudo raspi-config nonint do_overlayfs 0   # root: read-only overlay, writes go to RAM
sudo raspi-config nonint do_boot_ro 0     # boot partition read-only too
sudo reboot
```

(`raspi-config nonint`: `0` = enable, `1` = disable.) After the reboot, check:

```bash
findmnt /                              # FSTYPE: overlay
mount | grep ' /boot'                  # shows ro
sudo systemctl status polar-plan-sign  # active (running): it started on its own
```

With the overlay on:

- Anything written is kept in RAM and **vanishes at reboot or power loss**: edits to
  `/etc/polar-plan-sign/`, the unit file, the code (`git pull`), and `apt` upgrades. To
  change any of that, use maintenance mode (Part 7.2).
- The clock isn't saved across reboots (`fake-hwclock` can't write), so until NTP syncs after
  boot the date can be wrong. The sign re-reads the date at every refresh, so a wrong week
  right after boot corrects itself at the next refresh, or restart it with
  `sudo systemctl restart polar-plan-sign`.

### 6.3 Test the power cut

Switch the sign off at the mains and back on several times, including during the first
minute after boot and just after a 30-minute mark (when it refreshes). Each time it should
come back by itself and show the right screens. Also try it with Wi-Fi unavailable at boot:
the training screen should say **NO ACTIVE PLAN** and fix itself at the next refresh once
the network is back.

---

## Part 7. Day-to-day

### 7.1 Everyday commands *(pi)*

| Task | Command |
|---|---|
| Is it running? | `sudo systemctl status polar-plan-sign` |
| Follow the logs | `journalctl -u polar-plan-sign -f` |
| Restart (e.g. to pick up a plan change now) | `sudo systemctl restart polar-plan-sign` |
| Stop / start | `sudo systemctl stop polar-plan-sign` / `sudo systemctl start polar-plan-sign` |
| Which mode is the Pi in? | `findmnt /` (`overlay` = read-only, protected; anything else = maintenance mode) |

**Changing the training plan needs no change on the Pi.** Activate the plan in the runplan
Planner. The sign picks it up within 30 minutes (`REFRESH_INTERVAL_SECONDS`), or restart the
service to do it now. It adds up the planned *running* sessions for each week (strength and
skipped sessions don't count; repeats and rests are expanded). When the plan runs out the
sign says **PLAN ENDED**; when none is active, **NO ACTIVE PLAN**.

### 7.2 Maintenance mode: update the code, or change config, keys or the unit file

Code changes are made on your dev machine and merged to `main` through a pull request (3.2);
nothing is ever edited on the Pi. The Pi's root filesystem is read-only, so turn the overlay
off, pull (or edit the config), turn it back on:

```bash
# 1. Overlay off (boot partition first) *(pi)*
sudo raspi-config nonint do_boot_ro 1
sudo raspi-config nonint do_overlayfs 1
sudo reboot

# 2. The card is now writable. Make the change, then restart and check *(pi)*:
#    - new code:    cd ~/polar_plan_sign && git pull --ff-only && uv sync
#                   (--ff-only fails loudly instead of merging if the checkout was edited)
#    - config/keys: sudoedit /etc/polar-plan-sign/env, or replace the Firebase key there
#    A pull never touches /etc/polar-plan-sign/, so settings and keys survive any update.
sudo systemctl restart polar-plan-sign
journalctl -u polar-plan-sign -n 50      # confirm it fetches without errors

# 3. Overlay back on *(pi)*
sudo raspi-config nonint do_overlayfs 0
sudo raspi-config nonint do_boot_ro 0
sudo reboot
```

Don't leave it in maintenance mode: until the overlay is back on, a mains-off can corrupt
the card again.

### 7.3 Rotate a key

Create the new key (AWS: `aws iam create-access-key --user-name polar-plan-sign-pi`, a user
can hold two; Firebase: the `gcloud iam service-accounts keys create` command in 2.3), put
it in the Pi using maintenance mode (7.2), check the sign works, then delete the old key
(`aws iam delete-access-key`, `gcloud iam service-accounts keys delete`).

## Part 8. Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Panel completely blank, logs clean | `PANEL_HARDWARE_MAPPING=adafruit-hat-pwm` without the solder mod | Use `adafruit-hat` (`lessons_learnt.md` #8) |
| **NO ACTIVE PLAN** | No plan active in runplan; or AWS couldn't be reached or refused access | `journalctl -u polar-plan-sign \| grep -i "fetch the training plan"`. No such line: activate a plan in the Planner. `AccessDenied`/`ClientError`: IAM policy or key in `/etc/polar-plan-sign/env` is wrong. Connection error: Wi-Fi is down, and it recovers at the next refresh. |
| **PLAN ENDED** | The active plan's last week is over | Activate the next plan in runplan |
| Training numbers look wrong | Wrong `RUNPLAN_UID`, wrong week, or non-running sessions | Hours are the active plan's *planned running* sessions Monday–Sunday; actuals are `RUNNING` exercises since Monday 00:00. Compare with the Planner. |
| Old plan still showing | Next refresh hasn't happened | `sudo systemctl restart polar-plan-sign` |
| `PermissionError` / credentials not found just after the panel starts | The privilege drop | Check you run it via the systemd unit, with env-var credentials (`lessons_learnt.md` #3, #4) |
| Service keeps restarting | Config or code error | `journalctl -u polar-plan-sign -n 100`. A missing variable shows as `KeyError`. |
| `Read-only file system` when editing | Overlay is on | Use maintenance mode (7.2): edits made now vanish at reboot anyway |
| Logs gone after a power cycle | journald is volatile, by design | Read logs before power-cycling. Not a fault. |
| `ImportError` / `undefined symbol` for `rgbmatrix` | Built for a different Python | 5.4, `lessons_learnt.md` #1 |
| SD card corrupted again | The Pi was left in maintenance mode, or a bad card | Check `findmnt /`; reflash (Part 4) and redo Parts 5–6 |

## Part 9. Rollback to the old sign *(pi)*

```bash
sudo systemctl stop polar-plan-sign
sudo systemctl disable polar-plan-sign
sudo systemctl enable --now flighttracker
```

With the overlay on this only lasts until the next reboot; use maintenance mode (7.2) to make
it permanent.

---

## Appendix: configuration reference

All configuration is environment variables, read from the `env` file outside the repo:
`/etc/polar-plan-sign/env` on the Pi (loaded by systemd), `~/.config/polar-plan-sign/env` on
your dev machine (loaded with `set -a; source ...; set +a`). `.env.example` in the repo is the
template (see also `src/polar_plan_sign/config.py`).

| Variable | Default | Purpose |
|---|---|---|
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | *(required)* | The `polar-plan-sign-pi` IAM user's key (one for dev, one for the Pi) |
| `AWS_DEFAULT_REGION` | *(required)* | `eu-west-2` |
| `PLANS_DYNAMODB_TABLE` | *(required, no default)* | Holds the pointer to the active plan |
| `SESSIONS_DYNAMODB_TABLE` | *(required, no default)* | The plan's dated sessions |
| `ACTUALS_DYNAMODB_TABLE` | *(required, no default)* | Completed exercises |
| `RUNPLAN_UID` | *(required)* | Your runplan user id (Cognito `sub`) |
| `FIREBASE_SERVICE_ACCOUNT_PATH` | *(required)* | Absolute path to the Firebase key (on the Pi `/etc/polar-plan-sign/firebase-service-account.json`) |
| `FIREBASE_UID` | *(required)* | Your Firebase Auth uid |
| `PANEL_ROWS` / `PANEL_COLS` | `32` / `64` | Matrix size |
| `PANEL_BRIGHTNESS` | `50` | 0–100 |
| `PANEL_GPIO_SLOWDOWN` | `1` | See rpi-rgb-led-matrix's docs for your Pi model |
| `PANEL_HARDWARE_MAPPING` | `adafruit-hat` | `adafruit-hat-pwm` only with the PWM solder mod |
| `REFRESH_INTERVAL_SECONDS` | `1800` | How often to re-fetch data |
| `PAGE_DURATION_SECONDS` | `7` | Seconds each screen shows |
| `LOG_LEVEL` | `INFO` | Declared but not yet applied: the process always logs at INFO (use `--log-level` to change) |
