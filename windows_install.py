"""Create the Windows account for a portable package or an explicit source checkout."""
from pathlib import Path
import sys


def main():
    directory = Path(__file__).resolve().parent
    sys.path.insert(0, str(directory))
    from tkinter import messagebox
    from installation import AccountSetup, SetupCancelled, SetupRequired
    from setup_ui import TEXT, language, prompt_owner, announce_blocked
    try:
        # Do not publish a completed installation for a partially extracted archive.
        required = [directory / 'jarvis_v10.py', directory / 'jarvis_app.py',
                    directory / 'assets/icons/jarvis-48.png']
        if sys.argv[1:] == ['--source']:
            required.extend([directory / 'windows/build.py', directory / 'requirements-windows.txt'])
        else:
            required.extend([directory.parent / 'Quadria.exe', directory.parent / 'runtime/pythonw.exe'])
        if not all(item.is_file() for item in required):
            raise FileNotFoundError('Incomplete installation. Check the source checkout or extract the entire portable ZIP.')
        import jarvis_v10, jarvis_app  # verify core imports without creating a session
        setup = AccountSetup(prompt=prompt_owner)
        setup.complete()
    except SetupCancelled:
        return 1
    except SetupRequired as exc:
        announce_blocked(exc)
        return 1
    except Exception as exc:
        messagebox.showerror('Quadria', 'Installation failed. / Installazione non completata.\n' + str(exc))
        return 1
    messagebox.showinfo('Quadria', TEXT['done'][language()])
    return 0


if __name__ == '__main__':
    sys.exit(main())
