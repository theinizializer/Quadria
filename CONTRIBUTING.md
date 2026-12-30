# Contributing to Quadria

Describe the problem, your operating system and Python version, the steps you took and what you expected. For voice or vision issues, include the selected engine and device type. Use a temporary profile when recording screenshots or a video. Remove credentials, account names, chat contents and private paths from reports.

## Test a change

Create a branch from `main` and use a clean checkout. On Linux, check the installer and run the test suite from the repository root.

```sh
./install.sh --dry-run
python3 -B -m unittest discover -s tests -v
```

The Tk tests need a display. For a virtual session, use `xvfb-run -a python3 -B -m unittest discover -s tests`. Discord tests require the optional dependencies in `requirements-discord.txt`. Windows integration tests run with a Windows interpreter. Two hardware workshop tests require a separately provisioned KyGlove firmware baseline. Do not commit the firmware, any local configuration, model weights, runtime directories or account files.

## Submit a pull request

Explain the user-visible change, include the commands you tested and note any platform you could not verify. Keep installation instructions current when changing dependencies. Target `main` for Quadria. The older Jarvis branches are historical snapshots.
