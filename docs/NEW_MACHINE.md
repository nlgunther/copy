# Installing copy (copyindate) on a new machine

The machine needs git and uv. uv installs Python itself, so Python doesn't
need to be installed first.

## 1. Install git and uv

In PowerShell:

```
winget install --id Git.Git -e
winget install --id astral-sh.uv -e
```

Without winget, install uv with
`powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
Open a new terminal afterwards, so that `git` and `uv` are on the PATH.
Check with `git --version` and `uv --version`.

## 2. Get the code

Use the same folder as on the other machines:

```
cd C:\Users\nlgun\personal\nlgcode
git clone https://github.com/nlgunther/copy.git
cd copy
```

## 3. Install and test

```
uv sync --extra test
uv run --extra test pytest tests -q
```

`uv sync` downloads a suitable Python (3.10 or later), creates `.venv` in the
project folder, and installs `copyindate` and `sync-agent` in editable mode.
The tests should all pass.

## 4. Check the settings

`copyindate.yml` at the project root holds the standard settings. Check two
lines against the new machine:

- `local_root: 'C:\Users\nlgun'`: the local home folder;
- `drive_root: 'D:\'`: the USB drive's letter, or `null` to search for the
  drive with a `PortFiles` folder.

## 5. First run

Plug in the drive, then do a dry run. Nothing is written without `--apply`.

```
uv run copyindate
```

The first line names the settings file and the run log. If the target folders
don't exist yet on this machine (or on a new drive), `-fs` creates them; see
the README.

## Optional: `copyindate` from any folder

```
uv tool install --editable .
```

Then `copyindate` works without `uv run` from any terminal. Because the install
is editable, it keeps using this folder's code and `copyindate.yml`, so a
`git pull` updates it. Without this step, run commands from the project folder
with `uv run`.

## Updating later

```
cd C:\Users\nlgun\personal\nlgcode\copy
git pull
uv sync --extra test
```
