"""Voice controls. Keep the audio packages out of the Tk event loop."""
from importlib.util import find_spec
import queue
import tkinter as tk
from tkinter import ttk

from ambient_ui import FONT, MUTED
from app_config import WINDOWS
from speech_models import (PACKS, WHISPER, SPEEDS, VOICES, device, model_name, beam,
                           voice_for, cli_path, speech_output, default_engine)

MODELS = {'tiny': 'Tiny', 'base': 'Base', 'small': 'Small', 'medium': 'Medium',
          'large-v3-turbo': 'Large v3 Turbo', 'large-v3': 'Large v3'}
DEVICES = {'auto': 'Automatico', 'cpu': 'CPU', 'gpu': 'GPU · Vulkan'}
BEAMS = {1: 'Rapida', 3: 'Bilanciata', 5: 'Accurata'}
BACKENDS = {'kokoro': 'Kokoro · INT8', 'kokoro_full': 'Kokoro · FP32', 'gtts': 'gTTS · Google'}
RATES = {value: f'{value:.1f}×' for value in SPEEDS}
ACCENTS = {'p': 'BR', 'a': 'US', 'b': 'UK', 'i': 'IT', 'f': 'FR', 'e': 'ES'}


class SpeechPanel:
    def __init__(self, app):
        self.app, self.host = app, app.jarvis
        self.content = app.content
        self.progress = queue.SimpleQueue()
        self.pending = False
        cfg = self.host._cfg
        self.asr = app._settings_section('Riconoscimento',
            'Tiny e Base richiedono meno risorse. Auto usa la GPU se il modello è pronto, altrimenti usa la CPU.')
        self.model = self._choice(self.asr, 0, 'Modello Whisper', MODELS, model_name(cfg))
        self.device = self._choice(self.asr, 1, 'Accelerazione', DEVICES, device(cfg))
        self.beams = self._choice(self.asr, 2, 'Ricerca delle parole', BEAMS, beam(cfg))
        self.gpu_button, self.gpu_info = self._action(self.asr, self._gpu)
        self.model.trace_add('write', self._gpu_label)
        self.device.trace_add('write', self._gpu_label)
        self._gpu_label()
        self.tts = app._settings_section('Voce delle risposte',
            'Kokoro funziona in locale. INT8 occupa 121 MB e FP32 354 MB. gTTS invia il testo a Google.')
        engine = cfg.get('tts_engine')
        if engine is None:
            engine = default_engine()
        self.engine = self._choice(self.tts, 0, 'Sintesi', BACKENDS, engine if isinstance(engine, str) and engine in BACKENDS else 'kokoro')
        self.speaker = tk.StringVar()
        self.speaker_box = self._field(self.tts, 1, 'Timbro', self.speaker)
        speed = cfg.get('kokoro_speed')
        self.speed = self._choice(self.tts, 2, 'Velocità', RATES, speed if speed in SPEEDS else 1.0)
        self.preview_button, self.tts_info = self._action(self.tts, self._preview)
        self.engine.trace_add('write', self._voice_label)
        self.lang = None
        self.refresh_language()

    def _field(self, parent, index, label, var):
        parent.columnconfigure(index, weight=1, uniform='column')
        box, widget = self.app._settings_field(parent, label, var, options=())
        box.grid(row=0, column=index, sticky='sew', padx=(0 if not index else 10, 0))
        return widget

    def _choice(self, parent, index, label, names, current):
        # Interface.choices keeps the internal variable independent of the localized captions.
        var = tk.StringVar(value=names[current])
        widget = self._field(parent, index, label, '')
        self.app.tr.choices(widget, var, names.values())
        var.widget = widget
        var.key = lambda: next(key for key, name in names.items() if name == var.get())
        return var

    def _action(self, parent, callback):
        row = tk.Frame(parent, bg=self.app.panel)
        row.grid(row=1, column=0, columnspan=3, sticky='ew', pady=(16, 0))
        button = ttk.Button(row, command=callback)
        button.pack(side='left', padx=(0, 14))
        message = self.app.tr.var()
        label = tk.Label(row, textvariable=message, anchor='w', justify='left', font=(FONT, 10),
                         bg=self.app.panel, fg=MUTED, wraplength=320)
        label.pack(side='left', fill='x', expand=True)
        label.bind('<Configure>', lambda e: label.configure(wraplength=max(140, e.width)))
        return button, message

    def _caption(self, button, text):
        button._ui_message = text
        button.configure(text=self.app.tr(text))

    def refresh_language(self):
        lang = self.host._cfg['lang']
        if self.lang == lang:
            return
        self.lang = lang
        self.voices = {v: v[3:].capitalize() + ' · ' + ACCENTS[v[0]] for v in VOICES.get(lang, ())}
        self.speaker_box.configure(values=tuple(self.voices.values()))
        self.speaker.set(self.voices[voice_for(self.host._cfg, lang)] if self.voices else '—')
        self._voice_label()

    def _voice_label(self, *_):
        pack = PACKS.get(self.engine.key(), ())
        local = bool(pack)
        missing = sum(w.size for w in pack if not w.present())
        ready = not missing
        self.speaker_box.configure(state='readonly' if local and self.voices else 'disabled')
        self.speed.widget.configure(state='readonly' if local and self.voices else 'disabled')
        self._caption(self.preview_button, 'Scarica e ascolta' if local and not ready else 'Ascolta esempio')
        self.preview_button.state(['!disabled'])
        if local and not self.voices:
            self.tts_info.set('Kokoro non supporta la lingua delle risposte.')
            self.preview_button.state(['disabled'])
        elif local and not find_spec('kokoro_onnx'):
            self.tts_info.set('Installa Kokoro con Componenti.cmd → 3.' if WINDOWS else 'Installa i componenti vocali con --voice.')
            self.preview_button.state(['disabled'])
        elif local:
            self.tts_info.set('La voce segue la lingua delle risposte.' if ready else f'Kokoro · {round(missing / 1e6)} MB')
        else:
            self.tts_info.set('L’esempio usa una frase predefinita online.')

    def _gpu_label(self, *_):
        weight = WHISPER[self.model.key()]
        installed = weight.present()
        self._caption(self.gpu_button, 'Prova GPU' if installed or self.device.key() == 'cpu' else 'Scarica e prova GPU')
        self.gpu_button.state(['!disabled'])
        if self.device.key() == 'cpu':
            self.gpu_button.state(['disabled'])
            self.gpu_info.set('La CPU usa faster-whisper. Il primo utilizzo può richiedere un download.')
        elif not cli_path().is_file():
            self.gpu_button.state(['disabled'])
            self.gpu_info.set('Vulkan non installato. CPU disponibile.')
        elif installed:
            self.gpu_info.set('Modello pronto. Il test non usa il microfono.')
        else:
            self.gpu_info.set(f'Whisper · Q5 · {round(weight.size / 1e6)} MB')

    def values(self):
        saved = self.host._cfg.get('kokoro_voices')
        speakers = dict(saved) if isinstance(saved, dict) else {}
        if self.voices:
            speakers[self.lang] = next(v for v, label in self.voices.items() if self.speaker.get() == label)
        return dict(whisper_model=self.model.key(), speech_device=self.device.key(), speech_beam=self.beams.key(),
                    tts_engine=self.engine.key(), kokoro_voices=speakers, kokoro_speed=self.speed.key())

    def validate(self, values):
        if self.pending:
            raise ValueError('Attendi la fine della prova.')
        if values['speech_device'] == 'gpu' and not (cli_path().is_file() and WHISPER[values['whisper_model']].present()):
            raise ValueError('Prima scarica e prova il modello per la GPU.')
        if values['tts_engine'] in PACKS and (values['tts_engine'] != self.host._cfg['tts_engine'] or values.get('tts')):
            speech_output({**values, 'lang': self.lang})
            if not find_spec('kokoro_onnx') or not all(w.present() for w in PACKS[values['tts_engine']]):
                raise ValueError('Prima installa Kokoro e ascolta un esempio.')

    def _start(self, target, job):
        if self.pending or self.app.busy:
            return
        self.pending = True
        cancel = self.host.prepare_operation()
        buttons = (self.gpu_button, self.preview_button)
        controls = [v.widget for v in (self.model, self.device, self.beams, self.engine, self.speed)] + [self.speaker_box]
        disabled = [widget for widget in [*buttons, *controls] if widget.instate(['disabled'])]
        for widget in [*buttons, *controls]:
            widget.state(['disabled'])
        self._caption(target, 'Annulla')
        target.configure(command=cancel.set)
        target.state(['!disabled'])
        message = self.gpu_info if target == self.gpu_button else self.tts_info
        message.set('Preparazione in corso…')
        def progress(name, size, total):
            self.progress.put(f'{name} · {int(100 * size / total)}%')
        def poll():
            if not self.content.winfo_exists():
                return
            last = None
            while not self.progress.empty():
                last = self.progress.get()
            if self.pending:
                if last:
                    message.set(last)
                self.content.after(150, poll)
        poll()
        def work():
            try:
                self.host.require_admin()
                return job(cancel, progress)
            except InterruptedError:
                return 'Operazione annullata.'
            except Exception:
                return ('Test GPU non riuscito. Puoi usare la CPU.' if target == self.gpu_button
                        else 'Sintesi non riuscita. Controlla i componenti vocali e la connessione per il download.')
        def done(result):
            self.pending = False
            if not self.content.winfo_exists():
                return
            for widget in [*buttons, *controls]:
                widget.state(['!disabled'])
            for widget in disabled:
                widget.state(['disabled'])
            self.gpu_button.configure(command=self._gpu)
            self.preview_button.configure(command=self._preview)
            if target == self.gpu_button:
                self._gpu_label()
            else:
                self._voice_label()
            if result:
                message.set(result)
        self.app.submit(work, done)

    def _gpu(self):
        from speech_input import probe_gpu
        name = self.model.key()
        self._start(self.gpu_button, lambda cancel, progress: probe_gpu(name, cancel, progress))

    def _preview(self):
        from local_voice import SAMPLES
        from speech_models import check_cancel
        cfg = {**self.values(), 'lang': self.lang}
        def listen(cancel, progress):
            for weight in PACKS.get(cfg['tts_engine'], ()):
                weight.prepare(cancel, progress)
            check_cancel(cancel)
            self.host.require_admin()
            if self.host._tts_engine:
                self.host._tts_engine.stop()
            self.host._speak(SAMPLES[cfg['lang']], cfg)
        self._start(self.preview_button, listen)
