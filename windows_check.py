"""Offline startup check for an extracted Quadria for Windows package."""
from pathlib import Path
import os
import importlib.util
import sys
import tempfile
import traceback


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    print('Quadria | Controllo locale senza accesso a servizi, microfono o telecamera')
    print('Python', sys.version.split()[0], 'x64' if sys.maxsize > 2**32 else 'x86')
    import tkinter as tk
    from app_config import Settings, curl_executable, windows_root
    from jarvis_v10 import Jarvis
    from windows_support import load_services, protect_services
    import cairo, psutil, PIL, gtts, miniaudio
    root = tk.Tk()
    root.withdraw()
    root.update()
    print('OK  Interfaccia Tk', root.tk.call('info', 'patchlevel'))
    root.destroy()
    if not curl_executable():
        raise FileNotFoundError('Manca curl.exe. Estrai nuovamente lo ZIP completo.')
    print('OK  Componenti per grafica, rete e sintesi vocale')
    base = windows_root()
    base.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=base) as scratch:
        # Keep the check independent of saved accounts, model keys and history.
        os.environ['LOCALAPPDATA'] = scratch
        profile = Settings(Path(scratch) / 'config')
        profile.save()
        test = Path(scratch) / 'test.dpapi'
        test.write_text(protect_services({'demo': 'prova'}), encoding='ascii')
        if load_services(test) != {'demo': 'prova'}:
            raise RuntimeError('Problema con la protezione dati di Windows.')
        from installation import AccountSetup, owner_record
        import secrets
        password = secrets.token_urlsafe(24)
        AccountSetup(directory=profile.directory,
                     prompt=lambda: owner_record('Test', password, password)).complete()
        host = Jarvis(settings=profile)
        try:
            if not host.authenticate(password):
                raise RuntimeError('Verifica accesso temporaneo non riuscita.')
            host.memorize('Prova locale')
            if 'Prova locale' not in host.show_memory():
                raise RuntimeError('Problema con la memoria SQLite.')
            print('OK  Scrittura, protezione delle chiavi e memoria SQLite')
        finally:
            host._shutdown()
    for module, name in [('faster_whisper','Microfono'), ('kokoro_onnx','Kokoro'), ('playwright','Browser'), ('cv2','Telecamera')]:
        print('Opzionale |', name, 'presente' if importlib.util.find_spec(module) else 'installabile con Componenti.cmd')
    print('Controlli di base superati. Esegui Installa.cmd prima del primo accesso.')
    print('Per la chat IA configura Ollama con un modello locale o inserisci la tua chiave API.')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        traceback.print_exc()
        print('Controllo non riuscito. Verifica di aver estratto tutto il pacchetto in una cartella scrivibile.')
        sys.exit(1)
