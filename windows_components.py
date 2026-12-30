"""Install explicitly selected Windows extras into the bundled interpreter only."""
from pathlib import Path
import subprocess
import sys


def run(*arguments):
    subprocess.run([sys.executable, '-I', '-X', 'utf8', *arguments], check=True)


def install(*arguments):
    run('-m', 'pip', '--isolated', '--disable-pip-version-check', 'install',
        '--only-binary=:all:', '--no-user', *arguments)


def main():
    directory = Path(__file__).resolve().parent
    if sys.platform != 'win32' or Path(sys.prefix).resolve() != directory.parent / 'runtime':
        raise RuntimeError('Usa Componenti.cmd nella cartella estratta di Quadria.')
    print('Chiudi Quadria prima di continuare. Questi download richiedono Internet.')
    print('1  Microfono, riconoscimento vocale e profilo della voce (diversi GB)')
    print('2  Browser Chromium e telecamera')
    print('3  Kokoro per la voce locale, anche senza microfono')
    print('0  Esci senza installare nulla')
    selection = input('Scelta > ').strip()
    if selection == '1':
        install('-r', str(directory / 'requirements-mic-windows.txt'))
        # webrtcvad-wheels supplies the same import without requiring a C compiler.
        install('--no-deps', 'Resemblyzer==0.1.4')
        run('-c', 'import torch, webrtcvad, sounddevice, soundfile, faster_whisper, resemblyzer')
        print('Microfono installato. Al primo ascolto Quadria scarica il modello Whisper.')
    elif selection == '2':
        install('-r', str(directory / 'requirements-vision-windows.txt'))
        run('-m', 'playwright', 'install', 'chromium')
        run('-c', 'import cv2, playwright.sync_api')
        print('Browser e telecamera installati.')
    elif selection == '3':
        install('kokoro-onnx==0.7.0', 'onnxruntime>=1.32,<2')
        run('-c', 'from kokoro_onnx import Kokoro')
        print('Kokoro installato. In Impostazioni > Voce seleziona Kokoro e premi Scarica e ascolta.')
    else:
        print('Nessuna modifica.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f'Installazione non riuscita. Controlla rete, spazio sul disco e messaggio precedente.\n{error}')
        sys.exit(1)
