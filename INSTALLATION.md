# Installing Quadria 10.10

Choose [Linux](#linux-desktop) or [Windows x64](#windows-x64). The initial account belongs to the current operating system user. You can try the interface and built-in commands before connecting an AI service.

## Linux desktop

Use Python 3.11 or newer, Tk, SQLite, Git and a graphical session. Install curl for web tools. The base install creates a private virtual environment in the checkout. Optional packages need pip and an internet connection.

**On Debian or Ubuntu** you can install the base tools and Cairo build dependencies with

```sh
sudo apt install git curl python3 python3-venv python3-tk python3-dev build-essential pkg-config libcairo2-dev
```

**On Arch or CachyOS** install the corresponding packages with

```sh
sudo pacman -S --needed git curl python tk base-devel cairo pkgconf
```

Clone into a permanent directory owned by your account. The application shortcut points to that directory.

```sh
git clone https://github.com/theinizializer/Jarvis.git Quadria
cd Quadria
./install.sh --dry-run
./install.sh --desktop-effects
./avvia_jarvis.sh
```

Run the application installer as your usual user. The dry run checks the file list and compiles the Python sources in memory. It does not create an account. During setup, enter an administrator name and a password of at least six characters, then repeat the password. Choose a long, unique password. After setup, sign in with that password.

| Installation choice | What it does |
| --- | --- |
| `./install.sh` | Installs the basic Tk interface, terminal mode and launchers. |
| `./install.sh --desktop-effects` | Adds Cairo rendering, desktop integration and Discord dependencies. |
| `./install.sh --voice` | Adds speech recognition and synthesis, plus desktop dependencies. |
| `./install.sh --vision` | Adds Playwright and its Chromium browser, plus desktop dependencies. |
| `./install.sh --terminal` | Prompts for the owner in the terminal with hidden password input. |
| `./install.sh --no-desktop` | Skips menu entries and command shortcuts. |

Combine the features you want in **one invocation**, for example `./install.sh --voice --vision`. Each install creates a fresh environment. Repeat the options you want to keep when upgrading. Once installed, `./avvia_jarvis.sh --text` opens the command interface.

## Windows x64

### From the repository

Use Python 3.12 x64 with Tk and the Python launcher. Open PowerShell in a writable folder. These commands create a virtual environment and use its interpreter directly.

```powershell
git clone https://github.com/theinizializer/Jarvis.git Quadria
Set-Location Quadria
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-windows.txt
.\.venv\Scripts\python.exe -I -B -X utf8 windows_install.py --source
.\.venv\Scripts\python.exe -I -B -X utf8 windows_start.py
```

For later launches, repeat only the last command inside the checkout. The source install uses Windows’ system curl for web tools when available. Run `.\.venv\Scripts\python.exe -I -B -X utf8 windows_check.py` for local diagnostics.

### From a portable build

Keep `Quadria.exe`, `app` and `runtime` together. Extract the full archive before running **Installa.cmd**. After creating or confirming the administrator, open **Quadria.exe**. The launcher is unsigned. **Diagnostica.cmd** checks basic components and **Terminale.cmd** opens text mode.

Close the portable app and use **Componenti.cmd** to add the microphone and speaker verification (option 1), Chromium and camera support (option 2), or Kokoro (option 3). The microphone stack may download several gigabytes.

To produce a portable ZIP on Linux, use [windows/build.py](windows/build.py) with Clang, LLD, llvm-rc, a MinGW-w64 SDK and uv. The script downloads the runtime and dependencies. Pass an output path that does not exist.

```sh
python3 windows/build.py Quadria-Windows-x64.zip --sdk /usr/x86_64-w64-mingw32
```

## Model setup

1. Open **Settings → Models and services**. The interface language selector at the top of Settings offers English, Italian and Portuguese. Set **Response language** separately.
2. For local chat, start Ollama and install a tool-capable model. Confirm the endpoint, normally `http://127.0.0.1:11434`, then click **Load models**. Ollama and model weights are separate downloads.
3. For an online model, choose OpenAI, NVIDIA, Groq or Cerebras and enter a personal API key. Check **Automatic fallback** before using sensitive data. Disable it if you want to restrict requests to the selected service.
4. Choose **Test chat**, then **Save changes**. Check **Tools** in the chat window to see which integrations are available. Configure only trusted local MCP programs. They run under your operating system account.

## Voice and privacy

Open **Settings → Voice** as the administrator. Select a microphone, choose a recognition language and enroll a voice profile for that language. The response language can differ. The profile helps recognize the speaker. Administrative actions still require credentials.

- **Recognition** uses faster-whisper on the CPU. Start with Tiny or Base. GPU mode requires a separate Vulkan-enabled whisper.cpp executable at `bin/whisper-cli` on Linux or `runtime/whisper-cli.exe` in the portable Windows build. The source checkout contains no executable or model weights.
- **Speech output** can use local Kokoro after downloading its models. The INT8 variant is smaller. Selecting gTTS sends the text to Google, including sample phrases.
- **Standby** keeps the microphone active for the wake phrase. Say “Hey Quadria” or use **Wake up**. Choose **Back to text** to leave voice mode.
- **Vision** sends images to the configured vision provider when you request analysis. Review the selected provider before using the camera or screen tools.

## Upgrading and recovering data

Close the app and back up your configuration and data privately. An existing Jarvis administrator and guest accounts are retained when the new installer can validate them. Existing filenames and directories are shared with Jarvis. Do not run both versions against the same profile at once.

| Platform | Configuration | Data |
| --- | --- | --- |
| Linux | `~/.config/jarvis` | `~/.local/share/jarvis-data` |
| Windows | `%LOCALAPPDATA%\JARVIS\Config` | `%LOCALAPPDATA%\JARVIS\Data` |

Linux respects `XDG_CONFIG_HOME` and `XDG_DATA_HOME`. Linux service keys can be stored in a private plaintext `.env` file. Windows stores service credentials using DPAPI. Keep account files, keys, voice profiles and conversation databases out of Git and support requests.

| Symptom | What to check |
| --- | --- |
| Setup is incomplete | Run the installer for the current OS user. If account records are inconsistent, restore `users.json` and `install-state.json` from the same backup. |
| The Linux menu command is missing | Run `./avvia_jarvis.sh` in the installed directory and check that `~/.local/bin` is on your path. |
| The model list is empty | Confirm Ollama is running, a model is installed and the host address is correct. |
| Voice or animation is unavailable | Check that the last installation included the desired options and that audio playback is available. Linux can use `ffplay`. |
| A Linux update was interrupted | Review the install error. After the installer has stopped, use `./reinstall.sh` with the required options to restore the saved source snapshot when available. |
