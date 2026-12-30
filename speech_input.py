"""Local Whisper selection and a cancellable stdin/stdout bridge to whisper.cpp."""
import io
import os
import re
import subprocess
import time
import wave
from types import SimpleNamespace

from speech_models import WHISPER, check_cancel, cli_path, model_name, device


def wave_bytes(pcm):
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as wav:
        wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        wav.writeframes(pcm)
    return stream.getvalue()


def run_cli(weight, wav, language, beams, hints='', cancel=None, *, cpu=False):
    check_cancel(cancel)
    args = [str(cli_path()), '-m', str(weight.path), '-t', str(min(4, os.cpu_count() or 1)),
            '-l', language, '-bs', str(beams), '-bo', str(beams), '-nt', '-otxt', '-f', '-']
    if cpu:
        args.append('-ng')
    if hints:
        args.extend(['--prompt', hints])
    # Pass audio in memory only. Do not retain the transcript or print subprocess output.
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
        deadline = time.monotonic() + 120
        try:
            while True:
                check_cancel(cancel)
                try:
                    output, diagnostics = process.communicate(wav, timeout=.25)
                    break
                except subprocess.TimeoutExpired:
                    wav = None
                    if time.monotonic() >= deadline:
                        raise
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
    check_cancel(cancel)
    if process.returncode or b'whisper_print_timings:' not in diagnostics:
        raise RuntimeError('Whisper Vulkan non disponibile.')
    match = re.search(rb'whisper_backend_init_gpu: using (Vulkan\d+) backend', diagnostics)
    hardware = 'CPU · Q5'
    if match and not cpu:
        hardware = match[1].decode()
        card = re.search(rb'ggml_vulkan: \d+ = ([^|\r\n]+)', diagnostics)
        if card:
            hardware += ' · ' + card[1].decode('utf-8', 'replace').split(' (')[0].strip()
    return ' '.join(output.decode('utf-8', 'replace').split()), hardware


def probe_gpu(name, cancel, progress):
    if not cli_path().is_file():
        raise FileNotFoundError('whisper-cli')
    weight = WHISPER[name]
    weight.prepare(cancel, progress)
    # A short silence verifies model loading, shader dispatch and the actual backend.
    start = time.monotonic()
    _, hardware = run_cli(weight, wave_bytes(bytes(32000)), 'en', 1, cancel=cancel)
    return f'{hardware} · {time.monotonic() - start:.2f} s'


class Recognizer:
    def __init__(self, cfg, cancel, cpu_factory, notify):
        self.name = model_name(cfg)
        self.weight = WHISPER[self.name]
        self.mode = device(cfg)
        self.cancel = cancel
        self.factory = cpu_factory
        self.notify = notify
        self.hardware = ''
        self.cpu = None
        self.quantized = False
        self.force_cpu = False
        if self.mode != 'cpu' and cli_path().is_file():
            self.quantized = self.weight.verify(cancel)
        if not self.quantized:
            self._cpu_model()

    def _report(self, hardware):
        if self.hardware != hardware:
            self.hardware = hardware
            self.notify(f'Whisper · {self.name} · {hardware}')

    def _cpu_model(self):
        check_cancel(self.cancel)
        if self.cpu is None:
            self.cpu = self.factory(self.name, device='cpu', compute_type='int8',
                                    cpu_threads=min(4, os.cpu_count() or 1), num_workers=1)
        self._report('CPU · int8')
        return self.cpu

    def transcribe(self, audio, language=None, beam_size=1, hotwords='', **options):
        check_cancel(self.cancel)
        # Preserve faster-whisper language detection and file-like input for translation/Discord.
        if self.quantized and language and hasattr(audio, 'ndim'):
            from faster_whisper.vad import get_speech_timestamps
            import numpy as np
            signal = audio
            if options.get('vad_filter'):
                spans = get_speech_timestamps(signal, **options.get('vad_parameters', {}))
                if not spans:
                    return [], None
                signal = np.concatenate([signal[s['start']:s['end']] for s in spans])
            wav = wave_bytes((np.clip(signal, -1, 1) * 32767).astype('<i2').tobytes())
            for cpu in ([True] if self.force_cpu else [False, True]):
                try:
                    text, hardware = run_cli(self.weight, wav, language, beam_size, hotwords, self.cancel, cpu=cpu)
                except InterruptedError:
                    raise
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    if cpu:
                        self.quantized = False
                    continue
                self.force_cpu = hardware.startswith('CPU')
                self._report(hardware)
                return [SimpleNamespace(text=text)], None
        model = self._cpu_model()
        if hotwords:
            from inspect import signature
            if 'hotwords' in signature(model.transcribe).parameters:
                options['hotwords'] = hotwords
        return model.transcribe(audio, language=language, beam_size=beam_size, **options)
