"""Allowlisted speech models. Loading settings never imports a neural runtime."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import os
import tempfile
from urllib.request import Request, urlopen

from app_config import data_dir, WINDOWS

KOKORO_URL = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/'
WHISPER_URL = 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/'


@dataclass(frozen=True)
class Weight:
    name: str
    size: int
    digest: str
    origin: str = WHISPER_URL

    @property
    def path(self):
        return data_dir() / 'speech' / self.name

    def present(self):
        try:
            return self.path.is_file() and self.path.stat().st_size == self.size
        except OSError:
            return False

    def verify(self, cancel=None):
        if not self.present():
            return False
        digest = sha256()
        with self.path.open('rb') as file:
            while block := file.read(1024 * 1024):
                check_cancel(cancel)
                digest.update(block)
        return digest.hexdigest() == self.digest

    def prepare(self, cancel=None, progress=None):
        check_cancel(cancel)
        if self.verify(cancel):
            return self.path
        path = self.path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        request = Request(self.origin + self.name, headers={'User-Agent': 'Quadria-Desktop'})
        with urlopen(request, timeout=30) as reply:
            if not reply.geturl().startswith('https://'):
                raise ValueError('Download non sicuro.')
            tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
            try:
                written = 0
                digest = sha256()
                with tmp:
                    while True:
                        check_cancel(cancel)
                        block = reply.read(256 * 1024)
                        if not block:
                            break
                        written += len(block)
                        if written > self.size:
                            raise ValueError('Dimensione del modello errata.')
                        digest.update(block)
                        tmp.write(block)
                        if progress:
                            progress(self.name, written, self.size)
                check_cancel(cancel)
                if written != self.size or digest.hexdigest() != self.digest:
                    raise ValueError('Modello incompleto o danneggiato.')
                os.replace(tmp.name, path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
        return path


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise InterruptedError('Operazione annullata.')


WHISPER = {
    'tiny': Weight('ggml-tiny-q5_1.bin', 32152673, '818710568da3ca15689e31a743197b520007872ff9576237bda97bd1b469c3d7'),
    'base': Weight('ggml-base-q5_1.bin', 59707625, '422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898'),
    'small': Weight('ggml-small-q5_1.bin', 190085487, 'ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb'),
    'medium': Weight('ggml-medium-q5_0.bin', 539212467, '19fea4b380c3a618ec4723c3eef2eb785ffba0d0538cf43f8f235e7b3b34220f'),
    'large-v3-turbo': Weight('ggml-large-v3-turbo-q5_0.bin', 574041195, '394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2'),
    'large-v3': Weight('ggml-large-v3-q5_0.bin', 1081140203, 'd75795ecff3f83b5faa89d1900604ad8c780abd5739fae406de19f23ecd98ad1'),
}
KOKORO = (
    Weight('kokoro-v1.0.int8.onnx', 92361271, '6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb', KOKORO_URL),
    Weight('voices-v1.0.bin', 28214398, 'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d', KOKORO_URL),
)
PACKS = {
    'kokoro': KOKORO,
    'kokoro_full': (Weight('kokoro-v1.0.onnx', 325532387,
                           '7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5', KOKORO_URL),
                    KOKORO[1]),
}
# Each language has its own preferred speaker. Never send unsupported languages online.
VOICES = {
    'it': ('if_sara', 'im_nicola'),
    'pt': ('pf_dora', 'pm_alex', 'pm_santa'),
    'en': ('af_heart', 'am_michael', 'bf_emma', 'bm_george', 'af_bella', 'am_adam',
           'af_sarah', 'am_echo', 'bf_alice', 'bm_daniel'),
    'es': ('ef_dora', 'em_alex', 'em_santa'),
    'fr': ('ff_siwis',),
}
SPEEDS = (0.8, 0.9, 1.0, 1.1, 1.2)


def choice(value, options, default):
    return value if isinstance(value, str) and value in options else default


def model_name(cfg):
    default = 'small' if WINDOWS else 'medium'
    env = os.environ.get('WHISPER_MODEL', '').strip()
    if env == 'turbo':
        env = 'large-v3-turbo'
    return choice(cfg.get('whisper_model'), WHISPER, choice(env, WHISPER, default))


def device(cfg):
    return choice(cfg.get('speech_device'), ('auto', 'cpu', 'gpu'), 'auto')


def beam(cfg):
    value = cfg.get('speech_beam')
    return value if type(value) is int and value in (1, 3, 5) else 1


def voice_for(cfg, lang):
    voices = VOICES.get(lang)
    if not voices:
        raise ValueError('Kokoro non supporta la lingua delle risposte.')
    saved = cfg.get('kokoro_voices')
    return choice(saved.get(lang) if isinstance(saved, dict) else None, voices, voices[0])


def default_engine():
    # Keep a local selection local, even if a model needs repair.
    for name, pack in PACKS.items():
        if pack[0].path.exists():
            return name
    return 'gtts'


def speech_output(cfg):
    engine = cfg.get('tts_engine')
    if engine is None:
        engine = default_engine()
    if engine == 'gtts':
        return 'gtts', '', 1.0, 'cpu'
    if not isinstance(engine, str) or engine not in PACKS:
        raise ValueError('Motore vocale sconosciuto.')
    speed = cfg.get('kokoro_speed')
    return engine, voice_for(cfg, cfg['lang']), float(speed if speed in SPEEDS else 1.0), device(cfg)


def cli_path():
    root = Path(__file__).resolve().parent
    if WINDOWS:
        return root.parent / 'runtime' / 'whisper-cli.exe'
    return root / 'bin' / 'whisper-cli'
