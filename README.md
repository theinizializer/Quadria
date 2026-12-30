# Quadria Desktop

**Chat, voice and desktop tools for Linux and Windows x64.** Quadria 10.10 can run a conversation through a local Ollama model or a provider you choose. Ask it to find a file, explain a project or prepare a change, then review the proposed action in the Guardian.

[Download the 21-second MP4](https://github.com/theinizializer/Quadria/raw/refs/heads/main/docs/media/quadria.mp4) · [Installation](INSTALLATION.md) · [Voice and privacy](INSTALLATION.md#voice-and-privacy) · [Previous Jarvis desktop](https://github.com/theinizializer/Quadria/tree/jarvis-v10)

[![Animated tour of the Quadria chat, voice standby and appearance controls](docs/media/preview.webp)](docs/media/home.png)

The [silent demo](docs/media/quadria.mp4) moves from a sample chat to voice mode, standby and theme selection. It uses a temporary account, scripted messages and a simulated microphone level. [View the full-size home screen](docs/media/home.png).

## Quick start

### Linux

Start with Git, Python 3.11 or later with Tk, SQLite and `venv`, and a graphical session. For the animated interface, see the [desktop dependencies](INSTALLATION.md#linux-desktop).

```sh
git clone https://github.com/theinizializer/Quadria.git
cd Quadria
./install.sh --dry-run
./install.sh
./avvia_jarvis.sh
```

Create your administrator account in the installer, then sign in. You can also launch **Quadria** from the application menu or run `quadria` if `~/.local/bin` is on your path. For the interface shown above, use `./install.sh --desktop-effects` at the installation step.

### Windows x64

Use [the Windows source instructions](INSTALLATION.md#windows-x64) with Python 3.12 and Tk. If you already have a complete portable build, extract it, run **Installa.cmd** once and open **Quadria.exe**. GitHub’s source ZIP contains the project files. The portable build also includes the runtime and launcher.

### Your first conversation

1. Type `tools` to see available tools or `info pc` to inspect this computer. Both work before you connect a language model.
2. Open **Settings → Models and services**. With Ollama running, choose **Load models** and select a model that supports tools. For Groq, Cerebras, NVIDIA or OpenAI, enter a key for your chosen provider.
3. Choose **Response language**, run **Test chat** and click **Save changes**. The interface starts in English and the initial response language is Italian. You can change them independently.
4. Try *“Find README files in my Documents folder and summarize the most recent one.”* Check the file path and the provider before sharing file contents. When the Guardian requests approval, inspect the action before allowing it.

![A sample project conversation with a searchable archive and the compact activity indicator](docs/media/chat.png)

## Voice and appearance

| Listening | Standby |
| --- | --- |
| ![The clover surrounded by the microphone level indicator](docs/media/listening.png) | ![The leaves separate around a moon while Quadria waits for the wake phrase](docs/media/standby.png) |

**Voice mode** uses a speaker profile and reduced permissions. Say **“Hey Quadria”** to wake the assistant. The microphone stays active in standby. Leave voice mode to stop listening. See [voice setup](INSTALLATION.md#voice-and-privacy) for Whisper, Kokoro and online speech options.

**Settings → Appearance** offers six themes, eight color controls and independent designs for chat and voice. Preview listening and standby without enabling a microphone. Motion can be reduced or turned off.

![Appearance settings showing the Cyberpunk theme and live voice preview](docs/media/appearance.png)

## Everyday controls

| Action | Shortcut |
| --- | --- |
| Start a conversation | `Ctrl+N` |
| Search conversations | `Ctrl+F` |
| Send a message | `Enter` |
| Insert a line break | `Shift+Enter` |
| Lock the session | `Ctrl+Shift+L` |

## What leaves your computer

Conversation history is stored locally. A remote model receives the conversation context and tool results used for the request. When enabled, automatic fallback can retry an online request with another configured provider. For local chat, select an Ollama server on your own machine. Web tools, remote MCP services, online speech, mail, Discord and vision providers have their own network access.

## Coming from Jarvis

Quadria is the current application on `main`. If you cloned Jarvis over HTTPS, run `git remote set-url origin https://github.com/theinizializer/Quadria.git` inside your existing checkout. The `jarvis` launcher alias and your existing profile directories still work. Run the new installer once to validate an existing administrator. Keep a private backup of your configuration and data before upgrading.

- [Jarvis desktop before Quadria](https://github.com/theinizializer/Quadria/tree/jarvis-v10)
- [Jarvis v9](https://github.com/theinizializer/Quadria/tree/old-v9)
- [Change history](CHANGELOG.md) and [contributing guide](CONTRIBUTING.md)

## License

Quadria is distributed under the [MIT License](LICENSE). External models, services and third-party packages retain their own terms.
