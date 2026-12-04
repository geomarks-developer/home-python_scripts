# Streamlit Keeper

Scheduled Playwright checks for these public Streamlit apps:

- https://pyetftrends.streamlit.app
- https://pytickertrends.streamlit.app
- https://pystockchoice.streamlit.app
- https://pybooktracker.streamlit.app
- https://pyetfchoice.streamlit.app
- https://pymarketscope.streamlit.app

## Local test

### Windows PowerShell

```text
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
python wake_apps.py
```

### macOS / Linux

```text
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
python wake_apps.py
```

## GitHub Actions

The workflow in `.github/workflows/keep-awake.yml` runs on its cron schedule and can also be started manually from the repository's Actions tab using `workflow_dispatch`.

The workflow updates `.last-run` after a run and commits that heartbeat back to the repository.

## Adding another app

Add its public URL to the `APPS` list in `wake_apps.py`, commit, and push.
