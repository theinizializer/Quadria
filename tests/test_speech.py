"""Speech regressions without a microphone, network or optional neural modules."""
from hashlib import sha256
import io
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import speech_models as models
from speech_input import Recognizer, run_cli, wave_bytes
from speech_output import TTSEngine


class SpeechOptions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        mock = patch.object(models, 'data_dir', return_value=self.root)
        mock.start()
        self.addCleanup(mock.stop)
        self.stop = threading.Event()

    def test_selection_validation_and_legacy_default(self):
        with patch.dict(os.environ, {'WHISPER_MODEL': 'base'}):
            self.assertEqual(models.model_name({}), 'base')
            self.assertEqual(models.model_name({'whisper_model': 'large-v3'}), 'large-v3')
            self.assertEqual(models.model_name({'whisper_model': '../local'}), 'base')
        self.assertEqual(models.beam({'speech_beam': 999}), 1)
        self.assertEqual(models.device({'speech_device': ['gpu']}), 'auto')
        cfg = {'lang':'it', 'tts_engine':'kokoro_full', 'kokoro_voices':{'it':'im_nicola'},
               'speech_device':'cpu', 'kokoro_speed':1.2}
        self.assertEqual(models.speech_output(cfg), ('kokoro_full', 'im_nicola', 1.2, 'cpu'))
        cfg.update(lang='pt')
        self.assertEqual(models.speech_output(cfg)[1], 'pf_dora')
        cfg.update(lang='de')
        with self.assertRaises(ValueError):
            models.speech_output(cfg)
        cfg.update(tts_engine='invalid')
        with self.assertRaises(ValueError):
            models.speech_output(cfg)

    def test_download_is_atomic_and_cancellable(self):
        content = b'fixture'
        weight = models.Weight('file.bin', len(content), sha256(content).hexdigest())
        def reply(data):
            stream = io.BytesIO(data)
            stream.geturl = lambda: 'https://example.invalid/'
            return stream
        with patch.object(models, 'urlopen', return_value=reply(content)):
            self.assertEqual(weight.prepare().read_bytes(), content)
        with patch.object(models, 'urlopen', side_effect=AssertionError):
            self.assertEqual(weight.prepare(), weight.path)
        weight.path.write_bytes(b'old')
        for data in (b'invalid', b'too much', b'x'):
            with patch.object(models, 'urlopen', return_value=reply(data)), self.assertRaises(ValueError):
                weight.prepare()
            self.assertEqual(weight.path.read_bytes(), b'old')
        with patch.object(models, 'urlopen', return_value=reply(content)), self.assertRaises(InterruptedError):
            weight.prepare(self.stop, lambda *_: self.stop.set())
        self.assertEqual(list(weight.path.parent.iterdir()), [weight.path])
        self.assertEqual(weight.path.read_bytes(), b'old')

    def test_cpu_uses_selected_model_and_never_opens_vulkan(self):
        factory = Mock()
        factory.return_value.transcribe.return_value = ([], None)
        with patch('speech_input.cli_path', side_effect=AssertionError):
            engine = Recognizer({'speech_device':'cpu','whisper_model':'tiny'}, self.stop, factory, Mock())
            engine.transcribe(b'fixture', language='pt', beam_size=3)
        self.assertEqual(factory.call_args.args[0], 'tiny')
        self.assertEqual(factory.call_args.kwargs['compute_type'], 'int8')
        factory.return_value.transcribe.assert_called_once_with(b'fixture', language='pt', beam_size=3)

    def test_unavailable_gpu_uses_cpu(self):
        factory = Mock()
        notify = Mock()
        engine = Recognizer({'speech_device':'gpu', 'whisper_model':'base'}, self.stop, factory, notify)
        self.assertFalse(engine.quantized)
        self.assertIn('CPU', notify.call_args.args[0])
        self.stop.set()
        with self.assertRaises(InterruptedError):
            engine.transcribe(b'fixture')
        factory.return_value.transcribe.assert_not_called()

    def test_probe_checks_actual_device_and_passes_pcm_by_pipe(self):
        process = Mock(returncode=0)
        process.poll.return_value = 0
        audio = wave_bytes(bytes(32000))
        with patch('speech_input.subprocess.Popen') as popen:
            popen.return_value.__enter__.return_value = process
            process.communicate.return_value = (b'ciao\n', b'whisper_print_timings: total time')
            self.assertEqual(run_cli(models.WHISPER['small'], audio, 'it', 3), ('ciao','CPU · Q5'))
            process.communicate.return_value = (b'hello', b'whisper_backend_init_gpu: using Vulkan0 backend\nwhisper_print_timings:')
            self.assertEqual(run_cli(models.WHISPER['base'], audio, 'en', 1)[1], 'Vulkan0')
            self.assertEqual(process.communicate.call_args.args[0], audio)
            self.assertNotIn(audio, popen.call_args.args[0])
            self.assertNotIn('shell', popen.call_args.kwargs)
            process.returncode = 3
            with self.assertRaises(RuntimeError):
                run_cli(models.WHISPER['base'], audio, 'it', 1)

    def test_failed_local_voice_never_goes_online_or_plays(self):
        events = []
        engine = TTSEngine(mem_dir=self.root, settings=('kokoro','if_sara',1.0,'cpu'), event_fn=events.append)
        self.addCleanup(engine.shutdown)
        engine._player = 'ffplay'
        with patch.object(engine, '_run', side_effect=AssertionError) as remote:
            engine.say('Voce locale')
            engine._text_q.join()
            engine._audio_q.join()
            remote.assert_not_called()
        self.assertTrue(any(event['status']=='error' for event in events))
        self.assertFalse(engine.is_busy)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_local_provider_falls_back_to_cpu(self):
        from local_voice import LocalVoice
        voice = LocalVoice('gpu')
        voice.provider = 'Dml'
        voice.model = Mock()
        voice.model.create.side_effect = RuntimeError('GPU busy')
        with patch.object(voice, '_load', side_effect=ValueError('CPU test')) as load, self.assertRaises(ValueError):
            voice.render('ciao', 'it', 'if_sara', 1, self.root / 'out.wav')
        load.assert_called_once_with(cpu=True)
