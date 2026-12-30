"""Offline speech synthesis, lazily initialized on the synthesis thread."""
import os
import wave

from speech_models import PACKS, VOICES

LANGUAGES = {'it': 'it', 'pt': 'pt-br', 'fr': 'fr-fr', 'es': 'es', 'en': 'en-us'}
SAMPLES = {
    'it': 'Ciao, sono Quadria. Come ti sembra la mia voce?',
    'en': 'Hi, I’m Quadria. How do you like my voice?',
    'pt': 'Olá, eu sou a Quadria. O que você acha da minha voz?',
    'es': 'Hola, soy Quadria. ¿Qué te parece mi voz?',
    'fr': 'Bonjour, je suis Quadria. Que penses-tu de ma voix ?',
    'de': 'Hallo, ich bin Quadria. Wie klingt meine Stimme?',
    'nl': 'Hallo, ik ben Quadria. Hoe klinkt mijn stem?',
    'bg': 'Здравей, аз съм Куадрия. Как ти звучи гласът ми?',
    'ru': 'Привет, я Квадрия. Как тебе мой голос?',
    'lb': 'Moien, ech si Quadria. Wéi kléngt meng Stëmm?',
}


class LocalVoice:
    def __init__(self, mode, backend='kokoro'):
        self.pack = PACKS[backend]
        self.mode = mode
        self.model = None
        self.provider = ''

    def _load(self, cpu=False):
        from kokoro_onnx import Kokoro
        import onnxruntime as rt
        options = rt.SessionOptions()
        options.intra_op_num_threads = min(4, os.cpu_count() or 1)
        options.inter_op_num_threads = 1
        providers = ['CPUExecutionProvider']
        if not cpu and self.mode != 'cpu':
            for name in ('CUDAExecutionProvider', 'DmlExecutionProvider', 'ROCMExecutionProvider'):
                if name in rt.get_available_providers():
                    providers.insert(0, name)
                    if name == 'DmlExecutionProvider':
                        options.enable_mem_pattern = False
                        options.execution_mode = rt.ExecutionMode.ORT_SEQUENTIAL
                    break
        session = rt.InferenceSession(str(self.pack[0].path), sess_options=options, providers=providers)
        self.model = Kokoro.from_session(session, str(self.pack[1].path))
        self.provider = session.get_providers()[0].removesuffix('ExecutionProvider')

    def render(self, text, lang, speaker, speed, path):
        if speaker not in VOICES.get(lang, ()):
            raise ValueError('Kokoro non supporta la lingua delle risposte.')
        if self.model is None and not all(w.verify() for w in self.pack):
            raise RuntimeError('Scarica di nuovo Kokoro nelle impostazioni Voce.')
        dialect = 'en-gb' if speaker.startswith('b') else LANGUAGES[lang]
        try:
            if self.model is None:
                self._load()
            samples, rate = self.model.create(text, voice=speaker, speed=speed, lang=dialect)
        except Exception:
            if self.provider == 'CPU' or self.mode == 'cpu':
                raise
            self._load(cpu=True)
            samples, rate = self.model.create(text, voice=speaker, speed=speed, lang=dialect)
        import numpy as np
        if not len(samples) or not np.isfinite(samples).all():
            raise ValueError('Sintesi vocale non disponibile.')
        with wave.open(str(path), 'wb') as output:
            output.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
            output.writeframes((np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes())
        return self.provider
