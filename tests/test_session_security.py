"""Offline session, permission and native UI regression tests for JARVIS."""
import math
import os
import sys
from pathlib import Path
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app_config
from agent_runtime import local_path
from command_policy import classify, diagnostic_argv
from commands_module import ApprovalRequest
from jarvis_v10 import Jarvis
from mcp_client import MCPClient
from task_io import TaskCancelled
from user_registry import UserRegistry


class IsolatedSession(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        env = patch.dict(os.environ, {'XDG_DATA_HOME': tmp.name, 'XDG_CONFIG_HOME': tmp.name, 'LOCALAPPDATA': tmp.name,
                                     'XDG_CURRENT_DESKTOP': '', 'XDG_SESSION_TYPE': 'wayland'})
        env.start()
        self.addCleanup(env.stop)
        # Prevent fallback to the installation's .env even with custom Settings.
        config_root = patch.object(app_config, 'ROOT', self.directory)
        config_root.start()
        self.addCleanup(config_root.stop)
        from installation import AccountSetup, owner_record
        AccountSetup(directory=self.directory,
                     prompt=lambda: owner_record('Alice', 'alpha-fixture', 'alpha-fixture')).complete()
        registry = UserRegistry(self.directory / 'users.json')
        registry.create_secondary('Bruno', 'beta-fixture')
        settings = app_config.Settings(self.directory)
        settings.values.update(motion='off', ollama_autostart=False)
        self.host = Jarvis(settings=settings)
        self.addCleanup(self.host._shutdown)
        no_network = patch.object(self.host, '_chat_completion', side_effect=AssertionError('unexpected model call'))
        no_network.start()
        self.addCleanup(no_network.stop)

    def login(self, admin=True):
        self.assertTrue(self.host.authenticate('alpha-fixture' if admin else 'beta-fixture'))


class SessionSecurity(IsolatedSession):
    def test_wake_pronunciations_and_portuguese_commands(self):
        from voice_commands import VoiceDialogue, validate_wake_word, speech_language
        dialog = VoiceDialogue('Coração')
        for phrase in ('Hey Quadri', 'Ehi kwadri', 'Olá, Quádria', 'Oi coadri', 'Oi Quadri',
                       'E i quadri', 'Ei, Jarvis', 'Hey Quad Ria', 'Coração', 'coracao', 'Olá coração'):
            self.assertEqual(dialog.route('Vai dormir!')['action'], 'sleep')
            for sentence in ('Descrivi i quadri', 'Quadri in vendita', 'O meu coração bate depressa',
                             'E i quadri sono belli', 'Olá, tudo bem?', 'Hey, quanto tempo!'):
                self.assertEqual(dialog.route(sentence)['action'], 'ignored')
            self.assertEqual(dialog.route(phrase + ', Que horas são?'), {'action':'wake', 'text':'Que horas são?'})
            self.assertEqual(dialog.route('Como está?')['action'], 'command')
        self.assertEqual(speech_language({'lang':'pt','ui_language':'en'}), 'pt')
        self.assertEqual(speech_language({'lang':'en','voice_language':'pt'}), 'pt')
        self.assertEqual(validate_wake_word('  Lua  azul '), 'Lua azul')
        self.assertEqual(VoiceDialogue('Lua azul').route('Oi, Lua Azul!')['action'], 'wake')
        self.assertEqual(VoiceDialogue('').route('Lua azul')['action'], 'command')
        for invalid in ('!!!', 'hey', 'Olá', 'vai dormir', 'un due tre quattro cinque sei'):
            with self.assertRaises(ValueError):
                validate_wake_word(invalid)

    def test_portuguese_recognition_follows_speaker_verification(self):
        from voice_session import VoiceSession
        self.login()
        host = self.host
        host._cfg.update(lang='it', ui_language='en', voice_language='pt', extra_wake_word='Coração')
        host.voice_sleeping = True
        session = VoiceSession.__new__(VoiceSession)
        session.host, session.user, session.lang = host, host.session_user, 'pt'
        session.speaker, session.input = Mock(), Mock()
        session.speaker.match_profile.return_value = (False, .1)
        self.assertEqual(session.listen(), '')
        session.input._transcribe.assert_not_called()
        session.speaker.match_profile.return_value = (True, .85)
        session.input._transcribe.return_value = 'Coração, que horas são?'
        self.assertEqual(session.listen(), 'Coração, que horas são?')
        args, kwargs = session.input._transcribe.call_args
        self.assertEqual(args[2], 'pt')
        self.assertEqual(kwargs['hotwords'].split(', ')[0], 'Coração')
        self.assertIn('Rispondi in Italiano', host._sys_prompt())
        host._cfg['lang'] = 'pt'
        self.assertIn('Rispondi in Português', host._sys_prompt())
        host.voice_sleeping = False
        session.listen()
        self.assertEqual(session.input._transcribe.call_args.kwargs['hotwords'], '')
        host._cfg['voice_language'] = 'it'
        with self.assertRaises(PermissionError):
            session.listen()

    def test_quadria_and_legacy_voice_names(self):
        from voice_commands import VoiceDialogue, is_wake_word, strip_wake_word
        dialog = VoiceDialogue()
        for word in ('Quadria', 'Jarvis', 'Quàdria'):
            self.assertTrue(is_wake_word(word))
            self.assertEqual(dialog.route(word + ', dormi')['action'], 'sleep')
            self.assertEqual(dialog.route('Descrivi i quadri')['action'], 'ignored')
            self.assertEqual(dialog.route('Ehi ' + word + ', prova'), {'action':'wake', 'text':'prova'})
        self.assertEqual(strip_wake_word('Quadria, prova'), 'prova')
        dialog.route('Dormi')
        self.assertEqual(dialog.route('Hey Quadria, che ore sono?'), {'action':'wake', 'text':'che ore sono?'})
        self.assertEqual(dialog.route('E domani?')['action'], 'command')

    def test_dial_smoothing_and_static_modes(self):
        from quadria_graphics import Dial, cairo
        if cairo is None:
            self.skipTest('Optional desktop renderer')
        theme = ['Blu ionico', None, 55, '#0B0E16']
        dial = Dial()
        dial.draw(1, 'voice', 'listening', 0, theme)
        dial.draw(1.016, 'voice', 'listening', 1, theme)
        gain = dial.gain
        self.assertTrue(0 < gain < 1)
        dial.draw(1.032, 'voice', 'listening', 1, theme)
        self.assertGreater(dial.gain, gain)
        dial.draw(1.048, 'voice', 'listening', 0, theme, 'off')
        self.assertFalse(dial.draw(1.064, 'voice', 'listening', .7, theme, 'off'))
        self.assertTrue(dial.draw(1.080, 'text', 'approval', 0, theme, 'off'))

    def test_clover_moves_its_own_leaves_and_resumes_after_resize(self):
        from living_clover import draw
        from quadria_graphics import Dial, cairo
        from quadria_theme import theme_for
        if cairo is None:
            self.skipTest('Optional desktop renderer')
        theme = theme_for({})
        self.assertEqual((theme[4]['symbol'], theme[4]['voice_symbol']), ('light', 'clover'))
        def image(phase, split):
            surface = cairo.ImageSurface(cairo.FORMAT_A8, 200, 200)
            ctx = cairo.Context(surface)
            ctx.translate(100, 100)
            draw(ctx, 110, (1,1,1), (1,1,1), phase, 0, split)
            surface.flush()
            return bytes(surface.get_data())
        whole = image(0, 0)
        # The tips sway below the flower and withdraw when the four leaves open.
        self.assertTrue(any(whole[180*200:]))
        self.assertNotEqual(whole[180*200:], image(1, 0)[180*200:])
        apart = image(0, 1)
        self.assertFalse(any(apart[188*200:]))
        self.assertTrue(all(not any(apart[y*200+90:y*200+110]) for y in range(90,110)))
        self.assertEqual(whole, image(0, 0))
        first = Dial(157)
        with patch.object(first, '_unfold', side_effect=AssertionError('Dial must stay whole')):
            for i in range(22):
                first.draw(i/60, 'voice', 'sleeping', 0, theme)
            self.assertTrue(first.has_clover)
            second = Dial(320)
            second.resume(first)
            self.assertEqual((second.phase, second.separation), (first.phase, first.separation))
            second.draw(22/60, 'voice', 'listening', .5, theme)
            self.assertTrue(0 < second.separation < first.separation)
        first.draw(1, 'text', 'idle', 0, theme, 'off')
        self.assertFalse(first.has_clover)

    def test_quadria_standby_unfolds_and_can_reverse(self):
        from quadria_graphics import Dial, cairo
        from quadria_theme import theme_for
        if cairo is None:
            self.skipTest('Optional desktop renderer')
        theme = theme_for({'hud_theme':'Gotico', 'voice_center':'empty'})
        for transparent in (False, True):
            dial = Dial(157, transparent=transparent)
            for n in range(20):
                dial.draw(n/60, 'voice', 'sleeping', 0, theme)
            half = dial.separation
            self.assertTrue(0 < half < 1)
            dial.draw(20/60, 'voice', 'idle', 0, theme)
            self.assertTrue(0 < dial.separation < half)
            for n in range(21, 86):
                dial.draw(n/60, 'voice', 'sleeping', 0, theme)
            self.assertEqual(dial.separation, 1)
            for n in range(86, 148):
                dial.draw(n/60, 'voice', 'listening', .7, theme)
            self.assertEqual(dial.separation, 0)
            dial.draw(3, 'voice', 'sleeping', 0, theme, 'off')
            self.assertEqual(dial.separation, 1)
            dial.draw(3.1, 'voice', 'idle', 0, theme, 'reduced')
            self.assertEqual(dial.separation, 0)

    def test_suspend_keeps_owner_and_invalidates_approval(self):
        h = self.host
        self.login()
        h.record_chat_message('Tu', 'testo locale')
        previous = h._chat_id
        cancel = h.prepare_operation()
        h.lock_session()
        self.assertTrue(cancel.is_set())
        self.assertFalse(h.authenticate('beta-fixture'))
        self.assertEqual(h.available_tools(), [])
        with self.assertRaises(PermissionError):
            h.conversations()
        self.login()
        self.assertEqual(h._chat_id, previous)
        self.assertEqual(h._transcript[-1]['text'], 'testo locale')
        self.assertIsNot(h._agent_cancel, cancel)

    def test_logout_clears_session_and_undo_but_preserves_archive(self):
        h = self.host
        self.login()
        h.record_chat_message('Tu', 'Una chat')
        chat = h._chat_id
        h.new_conversation()
        h.record_chat_message('Tu', 'Seconda chat')
        h.delete_conversation(h._chat_id)
        h._cwd, h._translator = '/tmp', object()
        h.logout()
        h.events.put({'type': 'tool_activity', 'detail': 'precedente'})
        self.login(admin=False)
        self.assertEqual(h._cwd, str(Path.home()))
        self.assertIsNone(h._translator)
        self.assertIsNone(h._deleted_chat_backup)
        self.assertEqual(h._history, [])
        self.assertEqual(h.conversations(), [])
        self.assertEqual(h.events.get_nowait(), 'chats_changed')
        self.assertTrue(h.events.empty())
        with self.assertRaises(KeyError):
            h.open_conversation(chat)
        h.logout()
        self.login()
        self.assertEqual(h.open_conversation(chat)[0]['text'], 'Una chat')

    def test_shared_memory_is_admin_only_in_both_entry_points(self):
        h = self.host
        self.login()
        h.process('ricorda prova privata')
        self.assertIn('prova privata', h.process('memoria'))
        h.logout()
        self.login(admin=False)
        for text in ['memoria', 'ricorda altro', 'lingua fr', 'cd ~']:
            with self.subTest(text=text):
                self.assertIn('riservata', h.process(text))
        for method in (h.show_memory, h.forget_all, lambda: h.memorize('altro')):
            with self.assertRaises(PermissionError):
                method()
        self.assertEqual(h._cfg['lang'], 'it')

    def test_voice_grant_is_scoped(self):
        self.login()
        h = self.host
        h.voice_mode = True
        self.assertIn('riservata', h.process('memoria'))
        with h.voice_admin_operation('alpha-fixture'):
            self.assertEqual(h.execution_role, 'admin')
            h.memorize('solo durante la conferma')
        self.assertEqual(h.execution_role, 'secondary')
        with self.assertRaises(PermissionError):
            h.show_memory()

    def test_memory_database_private_on_creation_and_reopen(self):
        self.login()
        engine = self.host._ensure_memory()
        if os.name == 'nt':
            self.assertTrue(engine._db_path.is_relative_to(self.directory / 'JARVIS' / 'Data'))
            return
        self.assertEqual(engine._db_path.stat().st_mode & 0o777, 0o600)
        engine._db.close()
        engine._db_path.chmod(0o644)
        self.host._memory = None
        self.assertEqual(self.host._ensure_memory()._db_path.stat().st_mode & 0o777, 0o600)

    def test_local_mcp_receives_only_selected_variables(self):
        server = """
import sys, os, json
for line in sys.stdin:
    request = json.loads(line)
    if 'id' not in request:
        continue
    result = {'protocolVersion': '2024-11-05'}
    if request['method'] == 'tools/list':
        ok = ('CUSTOM_TEST_KEY' not in os.environ and 'GROQ_API_KEY' not in os.environ
              and os.environ.get('MCP_EXAMPLE') == 'selected' and 'PATH' in os.environ)
        result = {'tools': [{'name': 'ok' if ok else 'unexpected'}]}
    print(json.dumps({'jsonrpc':'2.0', 'id':request['id'], 'result':result}), flush=True)
"""
        client = MCPClient({'command': sys.executable, 'args': ['-I', '-c', server],
                            'env': {'MCP_EXAMPLE': 'selected'}}, timeout=3)
        self.addCleanup(client.close)
        with patch.dict(os.environ, {'CUSTOM_TEST_KEY': 'fake', 'GROQ_API_KEY': 'fake'}):
            self.assertEqual(client.connect(), [{'name': 'ok'}])

    def test_unknown_roles_denied(self):
        for role in ('locked', None, 'unknown', ''):
            self.assertEqual(classify('pwd', role), 'deny')

    def test_diagnostics_use_fixed_executable_and_minimal_environment(self):
        self.login(admin=False)
        if os.name == 'nt':
            from windows_support import system_dir
            self.assertEqual(diagnostic_argv('whoami'), [str(system_dir()/'whoami.exe')])
            for text in ['whoami /all', 'ver & echo x', 'whoami.exe', 'type x', 'ls', 'date', 'whoami\nver']:
                self.assertIsNone(diagnostic_argv(text))
                self.assertEqual(classify(text,'secondary'), 'deny')
            with patch('task_io.run_command', return_value=SimpleNamespace(stdout='test',returncode=0)) as run:
                self.assertEqual(self.host.process('run whoami'), 'test')
                self.assertFalse(run.call_args.kwargs['shell'])
                self.assertEqual(set(run.call_args.kwargs['env']), {'SYSTEMROOT','WINDIR','PATH'})
            return
        self.assertEqual(diagnostic_argv('/bin/ls -la'), ['/usr/bin/ls', '-la'])
        for text in ['cat appunti.txt', 'ls cartella', 'uname -a extra', '/custom/ls', '']:
            self.assertIsNone(diagnostic_argv(text))
            self.assertEqual(classify(text, 'secondary'), 'deny')
        with patch('task_io.run_command', return_value=SimpleNamespace(stdout='test', returncode=0)) as run:
            self.assertEqual(self.host.process('run uname -r'), 'test')
            self.assertEqual(run.call_args.args[0], ['/usr/bin/uname', '-r'])
            self.assertFalse(run.call_args.kwargs['shell'])
            self.assertEqual(set(run.call_args.kwargs['env']), {'LANG', 'PATH'})
            self.assertIn('bloccato', self.host._execute('cat appunti.txt', confirmed=True))
            self.assertEqual(run.call_count, 1)

    def test_local_command_requires_approval_and_removes_service_variables(self):
        self.login()
        h = self.host
        h.settings.secrets['CUSTOM_TEST_KEY'] = 'fake'
        with patch.dict(os.environ, {'CUSTOM_TEST_KEY': 'fake', 'GROQ_API_KEY': 'fake'}), \
                patch('task_io.run_command', return_value=SimpleNamespace(stdout='ok', returncode=0)) as run:
            self.assertIsInstance(h.process('run cat appunti.txt'), ApprovalRequest)
            run.assert_not_called()
            self.assertEqual(h._execute('cat appunti.txt', confirmed=True), 'ok')
            for key in ('GROQ_API_KEY', 'CUSTOM_TEST_KEY'):
                self.assertNotIn(key, run.call_args.kwargs['env'])

    def test_remote_requires_admin_and_confirmation(self):
        self.login(admin=False)
        h = self.host
        h._ssh = Mock()
        self.assertIn('riservato', h._execute_remote('example', 'pwd', confirmed=True))
        h.logout()
        self.login()
        self.assertIsInstance(h._execute_remote('example', 'pwd'), ApprovalRequest)
        h._ssh.connect.assert_not_called()

    def test_file_paths_only_expand_home(self):
        with patch.dict(os.environ, {'CUSTOM_TEST_KEY': 'fake-value'}):
            self.assertEqual(local_path('${HOME}/dati'), Path.home() / 'dati')
            self.assertEqual(local_path('$HOME/dati'), Path.home() / 'dati')
            self.assertEqual(local_path('$CUSTOM_TEST_KEY'), Path.home() / '$CUSTOM_TEST_KEY')

    def test_agent_approval_is_typed_and_expires_on_lock(self):
        h = self.host
        self.login()
        h._chat_completion.side_effect = None
        h._chat_completion.return_value = {'tool_calls': [
            {'id': 'example', 'function': {'name': 'execute_terminal_command',
                                           'arguments': {'command': 'cat appunti.txt'}}}]}
        with patch.object(h, '_sys_prompt', return_value='offline'), \
                patch.object(h, 'available_tools', return_value=[]), patch('task_io.run_command') as run:
            old_agent = h._agent_runtime()
            request = old_agent.start('Test')
            self.assertIsInstance(request, ApprovalRequest)
            self.assertTrue(h.tool_approval_pending)
            h.lock_session()
            self.login()
            self.assertFalse(h.tool_approval_pending)
            self.assertIn('Nessuna operazione', h.resume_pending_tool(True))
            with self.assertRaises(TaskCancelled):
                old_agent.resume(True)
            run.assert_not_called()

    def test_confirmed_agent_action_resumes_exactly_once(self):
        h = self.host
        self.login()
        h._chat_completion.side_effect = [
            {'tool_calls': [{'id': 'example', 'function': {'name': 'execute_terminal_command',
                            'arguments': {'command': 'cat appunti.txt'}}}]},
            {'content': 'Operazione terminata.'},
        ]
        result = SimpleNamespace(stdout='testo', stderr='', returncode=0)
        with patch.object(h, '_sys_prompt', return_value='offline'), \
                patch.object(h, 'available_tools', return_value=[]), \
                patch('task_io.run_command', return_value=result) as run:
            request = h._agent_runtime().start('Test')
            self.assertIsInstance(request, ApprovalRequest)
            run.assert_not_called()
            self.assertEqual(h.resume_pending_tool(True), 'Operazione terminata.')
            self.assertFalse(h.tool_approval_pending)
            h.resume_pending_tool(True)
            run.assert_called_once()

    def test_late_answer_after_logout_cannot_restore_history(self):
        self.login()
        h = self.host
        def finish_after_logout(*args):
            h.logout()
            return {'content': 'Risposta tardiva'}
        h._chat_completion.side_effect = finish_after_logout
        with patch.object(h, '_sys_prompt', return_value='offline'), \
                patch.object(h, 'available_tools', return_value=[]), \
                patch.object(h, '_process', side_effect=h._ollama_respond):
            self.assertIn('cambio di sessione', h.process('Test'))
        self.assertEqual(h._history, [])
        self.assertEqual(h.role, 'locked')


@unittest.skipUnless(os.name == 'nt' or os.environ.get('DISPLAY'), 'Tk requires a display')
class SessionWindow(IsolatedSession):
    def test_voice_preview_and_gpu_test_do_not_disable_each_other(self):
        app = self.app
        app.show('Voce')
        app.root.update()
        panel = app.speech_panel
        panel.engine.set('gTTS · Google')
        with patch.object(app, 'submit', side_effect=lambda work, done: done(work())), \
                patch('speech_ui.cli_path') as path, patch('speech_input.probe_gpu', return_value='Vulkan0'), \
                patch.object(self.host, '_speak') as preview:
            path.return_value.is_file.return_value = True
            panel._gpu_label()
            panel.gpu_button.invoke()
            self.assertTrue(panel.preview_button.instate(['!disabled']))
            self.assertTrue(panel.speed.widget.instate(['disabled']))
            panel.preview_button.invoke()
            preview.assert_called_once()
            self.assertTrue(panel.gpu_button.instate(['!disabled']))
            self.assertEqual(panel.gpu_info.get(), 'Vulkan0')

    def test_voice_settings_keep_models_and_stop_old_engines(self):
        from tkinter import ttk
        app = self.app
        app.show('Voce')
        app.root.update()
        panel = app.speech_panel
        panel.model.widget.current(0)
        panel.model.widget.event_generate('<<ComboboxSelected>>')
        panel.device.set('CPU')
        panel.beams.set('Bilanciata')
        panel.speaker.set('Nicola · IT')
        panel.speed.set('1.2×')
        panel.engine.set('Kokoro · INT8')
        app.show('Aspetto')
        app.show('Voce')
        self.assertEqual(panel.values()['kokoro_voices']['it'], 'im_nicola')
        self.assertEqual(panel.values()['whisper_model'], 'tiny')
        self.assertTrue(panel.gpu_button.instate(['disabled']))
        panel.engine.set('gTTS · Google')
        self.assertTrue(panel.speed.widget.instate(['disabled']))
        old_input = self.host._voice_input = Mock()
        old_tts = self.host._tts_engine = Mock()
        save = next(w for w in app.content.winfo_children() if isinstance(w, ttk.Button) and w.cget('text')==app.tr('Salva voce'))
        with patch.object(app, 'submit', side_effect=lambda work,done:done(work())):
            save.invoke()
        old_input.stop.assert_called_once()
        old_tts.shutdown.assert_called_once()
        saved = app_config.Settings(self.directory).values
        self.assertEqual((saved['speech_device'], saved['whisper_model'], saved['speech_beam']), ('cpu', 'tiny', 3))
        self.assertEqual(saved['kokoro_speed'], 1.2)
        self.assertEqual(saved['kokoro_voices']['it'], 'im_nicola')
        self.assertEqual(saved['tts_engine'], 'gtts')
        self.host.logout()
        with self.assertRaises(PermissionError):
            self.host.save_voice({'speech_device':'gpu'})

    def test_interface_switch_keeps_drafts_and_saves_voice_separately(self):
        from tkinter import ttk
        app = self.app
        self.assertEqual(app.tr.lang, 'en')
        app.show('Voce')
        app.root.update()
        panel = app.content
        box = next(w for w in panel.winfo_children() if isinstance(w, ttk.Combobox))
        entry = next(w for w in panel.winfo_children() if type(w) is ttk.Entry)
        entry.insert(0, 'Coração')
        box.set('Português')
        box.event_generate('<<ComboboxSelected>>')
        for language, caption in (('Português','Voz'), ('Italiano','Voce'), ('English','Voice'), ('Português','Voz')):
            app.language_box.set(language)
            app.language_box.event_generate('<<ComboboxSelected>>')
            app.root.update()
            self.assertEqual(app.nav['Voce'].cget('text'), caption)
            self.assertEqual(box.get(), 'Português')
            self.assertEqual(entry.get(), 'Coração')
            self.assertIs(app.content, panel)
        save = next(w for w in panel.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Guardar voz')
        with patch.object(app,'submit',side_effect=lambda work,done: done(work())):
            save.invoke()
        saved = app_config.Settings(self.directory).values
        self.assertEqual((saved['ui_language'], saved['voice_language'], saved['lang']), ('pt','pt','it'))
        self.assertEqual(saved['extra_wake_word'], 'Coração')
        with patch.object(app,'_voice_listen_next'), patch.object(app,'send') as send:
            app._enter_voice()
            app._handle_voice_text('Vai dormir')
            self.assertTrue(self.host.voice_sleeping)
            app._handle_voice_text('Coracao, Que horas são?')
            self.assertFalse(self.host.voice_sleeping)
            send.assert_called_once_with('Que horas são?')
            app._leave_voice()
        self.host._chat_completion.assert_not_called()

    def test_scrolling_preserves_provider_and_cancels_when_hidden(self):
        from tkinter import ttk
        app = self.app
        app.show('Servizi')
        app.root.update()
        canvas = app._settings_canvas
        controls = [app.content]
        while controls:
            combo = controls.pop()
            if isinstance(combo,ttk.Combobox):
                break
            controls.extend(combo.winfo_children())
        initial = combo.get()
        combo.event_generate('<MouseWheel>', delta=-120)
        app.root.update()
        self.assertEqual(combo.get(), initial)
        self.assertIsNone(canvas.scroll.timer)
        self.assertAlmostEqual(canvas.canvasy(0),96,delta=2)
        self.host._cfg['motion']='full'
        event=SimpleNamespace(num=5, widget=app.content)
        app._scroll_settings(event)
        token=canvas.scroll.timer
        self.assertIsNotNone(token)
        app._scroll_settings(event)
        self.assertEqual(canvas.scroll.timer, token)
        app._scroll_settings(SimpleNamespace(num=4, widget=app.content))
        self.assertAlmostEqual(canvas.scroll.target,0,delta=2)
        app.show('Voce')
        app.root.update()
        self.assertIsNone(canvas.scroll.timer)
        self.assertEqual(app._settings_canvas.yview()[0],0)

    def setUp(self):
        super().setUp()
        from jarvis_app import JarvisApp
        self.app = JarvisApp(self.host)
        self.addCleanup(self.app.close)
        self.app.root.geometry('850x620')
        self.app.root.update()
        self.unlock()

    def unlock(self, admin=True):
        self.app.pin_value.set('alpha-fixture' if admin else 'beta-fixture')
        self.app._unlock()
        self.app.root.update()

    def core_event(self, event, point):
        x, y = point
        self.app.core_canvas.event_generate(event, x=round(x), y=round(y))
        self.app.root.update()

    def click_core(self, point):
        self.core_event('<ButtonPress-1>', point)
        self.core_event('<ButtonRelease-1>', point)

    def shortcut_center(self, key):
        x1, y1, x2, y2 = self.app.hud.action_boxes[key]
        return (x1 + x2) / 2, (y1 + y2) / 2

    def test_ring_and_module_list_open_the_same_pages_without_sending(self):
        app = self.app
        app.root.geometry('1240x820')
        app.root.update()
        app.entry.insert('1.0', 'Bozza da conservare')
        hud = app.hud
        self.assertTrue(hud.labels_on)
        for key, degrees, page in [('modello', 156, 'Servizi'), ('strumenti', 220, 'Comandi'),
                                   ('guardiano', 333, 'Sicurezza')]:
            with self.subTest(key=key):
                angle = math.radians(degrees)
                point = (hud.cx + hud.radius * 1.15 * math.cos(angle),
                         hud.cy - hud.radius * 1.15 * math.sin(angle))
                self.core_event('<Motion>', point)
                self.assertEqual(hud.highlighted, key)
                self.assertEqual(str(app.core_canvas.cget('cursor')), 'hand2')
                self.click_core(point)
                self.assertEqual(app.page, page)
                app.show('Conversazione')
                app.root.update()
                self.click_core(self.shortcut_center(key))
                self.assertEqual(app.page, page)
                app.show('Conversazione')
                app.root.update()
        self.assertEqual(app.entry.get(), 'Bozza da conservare')
        self.assertEqual(self.host._transcript, [])
        self.host._chat_completion.assert_not_called()

    def test_compact_shortcuts_and_cancelled_click(self):
        app = self.app
        app._toggle_archive()
        app.root.update()
        self.assertFalse(app.hud.labels_on)
        self.assertIsNone(app.hud.action_at(app.hud.cx, app.hud.cy))
        self.core_event('<ButtonPress-1>', self.shortcut_center('modello'))
        self.core_event('<ButtonRelease-1>', self.shortcut_center('guardiano'))
        self.assertEqual(app.page, 'Conversazione')
        self.click_core(self.shortcut_center('strumenti'))
        self.assertEqual(app.page, 'Comandi')

    def test_core_keyboard_and_secondary_permissions(self):
        app = self.app
        app.core_canvas.focus_force()
        app.root.update()
        app.core_canvas.event_generate('<Right>')
        self.assertEqual(app.hud.highlighted, 'strumenti')
        app.core_canvas.event_generate('<Return>')
        app.root.update()
        self.assertEqual(app.page, 'Comandi')
        app._logout_session()
        self.unlock(admin=False)
        for key in ('modello', 'strumenti', 'guardiano'):
            self.click_core(self.shortcut_center(key))
            self.assertEqual(app.page, 'Conversazione')
            self.assertIn('amministratore', app.status.get())

    def test_guardian_opens_pending_details_without_approving(self):
        app = self.app
        app.root.geometry('1240x820')
        app.root.update()
        agent = self.host._agent_runtime()
        agent.state = {'pending': ('call', {}), 'messages': []}
        self.addCleanup(setattr, agent, 'state', None)
        app._answer(ApprovalRequest('__AGENT_CONFIRM__{"tool":"test","cwd":"~/","arguments":{}}'))
        app._fit_instruments()
        app.root.update()
        with patch.object(app, '_decide_tool') as decision:
            self.click_core(self.shortcut_center('modello'))
            self.assertEqual(app.page, 'Conversazione')
            self.click_core(self.shortcut_center('guardiano'))
            self.assertEqual(app.root.focus_get(), app.approval_details)
            self.assertTrue(self.host.tool_approval_pending)
            decision.assert_not_called()

    def test_core_remains_passive_during_voice_and_restores_afterwards(self):
        app = self.app
        point = self.shortcut_center('modello')
        app._enter_voice()
        app.root.update()
        self.assertIsNone(app.hud.action_at(*point))
        self.click_core(point)
        self.assertEqual(app.page, 'Conversazione')
        app._leave_voice()
        app.root.update()
        self.assertEqual(app.hud.geometry[1], app.core_canvas.winfo_height())
        self.assertLess(app.hud.geometry[1], 200)
        self.click_core(self.shortcut_center('modello'))
        self.assertEqual(app.page, 'Servizi')

    def test_logout_clears_draft_activity_search_and_pending_approval(self):
        app = self.app
        app.entry.insert('1.0', 'bozza')
        app.chat_search.set('ricerca')
        app.activity_entries.append('privato')
        app._answer(ApprovalRequest('__AGENT_CONFIRM__{"tool":"test","cwd":"~/","arguments":{"path":"privato"}}'))
        app.entry.configure(state='disabled')
        app._logout_session()
        self.unlock(admin=False)
        self.assertEqual(app.entry.get(), '')
        self.assertEqual(app.chat_search.get(), '')
        self.assertEqual(app.activity_entries, [])
        self.assertFalse(app.approval_frame.winfo_ismapped())
        self.assertEqual(app.approval_details.get('1.0', 'end-1c'), '')
        self.assertTrue(app.composer.winfo_ismapped())
        self.assertTrue(app.toolbar_nav['Servizi'].instate(['disabled']))

    def test_only_local_approval_objects_open_a_dialog(self):
        app = self.app
        with patch('jarvis_app.messagebox.askyesno', return_value=False) as dialog:
            for prefix in ('__NEEDS_CONFIRM__', '__REMOTE_CONFIRM__', '__AGENT_CONFIRM__',
                           '__MCP_CONFIRM__', '__VOICE_CONFIRM__'):
                app._answer(prefix + 'testo')
            dialog.assert_not_called()
            self.assertIn('__MCP_CONFIRM__testo', app.transcript.get())
            app._answer(self.host.process('run cat appunti.txt'))
            dialog.assert_called_once()

    def test_modal_response_after_lock_is_discarded(self):
        app = self.app
        def lock(*args, **kwargs):
            app._suspend_text_session()
            return True
        with patch('jarvis_app.messagebox.askyesno', side_effect=lock), patch.object(app, 'submit') as submit:
            app._answer(self.host.process('run cat appunti.txt'))
            submit.assert_not_called()
        self.assertEqual(self.host.role, 'locked')

    def test_manual_lock_and_idle_keep_same_account_draft(self):
        app = self.app
        app.entry.insert('1.0', 'bozza della sessione')
        app.lock_button.invoke()
        self.assertEqual(self.host.role, 'locked')
        self.assertFalse(app.toolbar.winfo_ismapped())
        self.unlock()
        self.assertEqual(app.entry.get(), 'bozza della sessione')
        app._check_session_idle(time.monotonic() + 150)
        self.assertEqual(self.host.role, 'locked')
        self.unlock()
        self.assertTrue(app.composer.winfo_ismapped())
        self.assertEqual(app.entry.get(), 'bozza della sessione')
        self.assertFalse((app_config.data_dir() / 'desktop.log').exists())

    def test_archive_and_short_conversation_fit_at_minimum_size(self):
        app = self.app
        app._toggle_archive()
        app.append('Tu', 'Che ore sono?')
        app.append('JARVIS', 'Sono le dieci.')
        app.root.update()
        button = app.toolbar_nav['Conversazione']
        self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
        self.assertEqual(app.transcript.yview(), (0.0, 1.0))

    def test_small_welcome_fits_without_scrolling(self):
        app = self.app
        app._fit_instruments()
        app.root.update()
        box = app.transcript.bbox('render')
        self.assertGreaterEqual(box[1], 0)
        self.assertLessEqual(box[3], app.transcript.winfo_height())
        self.assertEqual(app.transcript.yview(), (0.0, 1.0))

    def test_settings_keep_drafts_and_scroll_until_session_lock(self):
        app = self.app
        app.show('Servizi')
        app.root.update()
        services = app.content
        canvas = app._settings_canvas
        canvas.yview_moveto(.42)
        app.root.update()
        before = canvas.yview()
        self.assertGreater(before[0], 0)
        app.show('Comandi')
        app.root.update()
        commands = app.content
        field = next(w for w in commands.winfo_children() if w.winfo_class() == 'TEntry')
        field.insert(0, 'bozza senza invio')
        with patch.object(app, '_build_page', wraps=app._build_page) as build:
            for name in ('Servizi', 'Servizi', 'Comandi', 'Conversazione', 'Servizi'):
                app.show(name)
                app.root.update()
            build.assert_not_called()
        self.assertIs(app.content, services)
        self.assertIs(app._settings_canvas, canvas)
        self.assertAlmostEqual(canvas.yview()[0], before[0], places=2)
        self.assertEqual(field.get(), 'bozza senza invio')
        app._refresh_page('Comandi')
        self.assertFalse(commands.winfo_exists())
        self.assertIs(app.content, services)
        app._suspend_text_session(manual=True)
        app.root.update()
        self.assertFalse(services.winfo_exists())
        self.assertEqual(app._settings_pages, {})
        self.unlock()
        app.show('Comandi')
        app.root.update()
        self.assertIsNot(app.content, commands)
        self.host._chat_completion.assert_not_called()

    def test_palette_preview_is_local_and_custom_colors_persist(self):
        from quadria_theme import PRESETS, theme_for
        app = self.app
        app.show('Aspetto')
        app.root.update()
        editor = app.appearance
        for name, palette in PRESETS.items():
            editor.select(name)
            self.assertEqual(editor.colors, palette)
            self.assertEqual(len(editor.colors), 8)
        editor.select('Vittoriano')
        editor.focus_color('left')
        editor.hex.set('#FF0033')
        editor.enter_hex()
        editor.focus_color('right')
        editor.hex.set('3A00CE')
        editor.enter_hex()
        editor.center.set('Vuoto')
        self.assertEqual(editor.voice_center.get(), 'Quadrifoglio')
        editor.voice_center.set('Scintilla')
        editor.scenario('Voce')
        editor.scenario('Standby')
        app.root.update()
        self.assertFalse(self.host.voice_mode)
        self.assertNotEqual(app.bg, editor.colors['background'])
        updates = editor.updates()
        self.host.settings.save(updates=updates)
        config = app_config.Settings(self.directory).values
        self.assertEqual(config['ui_palette']['left'], '#FF0033')
        self.assertEqual(config['ui_palette']['right'], '#3A00CE')
        self.assertEqual(theme_for(config)[4]['symbol'], 'empty')
        self.assertEqual(theme_for(config)[4]['voice_symbol'], 'light')
        self.assertEqual(PRESETS['Vittoriano']['left'], '#75E4B8')
        app._apply_hud_theme()
        self.assertEqual(app.bg, PRESETS['Vittoriano']['background'])
        self.assertEqual(app.hud.colors, ('#FF0033', '#3A00CE'))
        app.show('Conversazione')
        app.root.update()
        self.assertIsNone(editor.animation)
        self.assertFalse((app_config.data_dir() / 'desktop.log').exists())

    def test_equal_palette_colors_can_be_separated_again(self):
        app = self.app
        app.show('Aspetto')
        editor = app.appearance
        editor.select('Gotico')
        for key in ('background', 'panel', 'sidebar'):
            editor.colors[key] = '#141414'
        self.host.settings.save(updates=editor.updates())
        app._apply_hud_theme()
        editor.select('Medievale')
        self.host.settings.save(updates=editor.updates())
        app._apply_hud_theme()
        self.assertEqual(str(app.sidebar.cget('bg')), editor.colors['sidebar'])
        self.assertEqual(str(app.entry.cget('bg')), editor.colors['panel'])
        self.assertEqual(str(app.root.cget('bg')), editor.colors['background'])

    def test_sidebar_search_and_history_survive_resizing(self):
        app = self.app
        app.root.geometry('1240x820')
        app.root.update()
        self.assertTrue(app.sidebar.winfo_ismapped())
        self.assertEqual(app.core_canvas.winfo_width(), app.chat_frame.winfo_width())
        app.entry.insert('1.0', 'Bozza')
        app.root.update()
        self.assertFalse(app.composer_hint.winfo_ismapped())
        app.append('Tu', 'Come si organizza un progetto con un titolo molto lungo?')
        app.append('JARVIS', 'Una cartella per il codice e una per i test.')
        chat_id = self.host._chat_id
        app.root.update()
        self.assertLess(app.core_canvas.winfo_height(), 100)
        app._new_chat()
        app.root.update()
        self.assertTrue(app.composer_hint.winfo_ismapped())
        app.root.geometry('850x620')
        app.root.update()
        self.assertFalse(app.sidebar.winfo_ismapped())
        app._open_chat_search(None)
        app.chat_search.set('cartella')
        app._refresh_chats()
        app.root.update()
        self.assertEqual(app.chat_ids, [chat_id])
        self.assertTrue(app.chat_list.item(chat_id, 'text').endswith('…'))
        app.chat_list.selection_set(chat_id)
        app.root.update()
        self.assertIn('Una cartella', app.transcript.get())
        self.assertEqual(app._selected_chat_id(), chat_id)
        app._pin_chat()
        app.root.update()
        self.assertTrue(app._chat_records[chat_id]['pinned'])
        self.host._chat_completion.assert_not_called()

    def test_compact_settings_and_telemetry_after_theme_change(self):
        app = self.app
        for size in ('850x620', '1240x820', '850x620'):
            app.root.geometry(size)
            app.show('Aspetto')
            app.root.update()
            for name, button in app.nav.items():
                self.assertTrue(button.winfo_ismapped(), name)
                self.assertGreaterEqual(button.winfo_height(), button.winfo_reqheight(), name)
        self.host._cfg.update(hud_theme='Ambra', ui_background='#101218')
        app._apply_hud_theme()
        app.show('Conversazione')
        app.root.geometry('1240x820')
        app.root.update()
        app._update_host_readout(time.monotonic()+3)
        self.assertTrue(app.hud.labels_on)
        self.assertIn('RAM', app.host_readout.get())
        self.assertFalse((app_config.data_dir() / 'desktop.log').exists())

    def test_action_targets_remain_visible_next_to_the_composer(self):
        app = self.app
        for size in ('850x620', '1080x730', '1240x820', '1450x950'):
            app.root.geometry(size)
            app.root.update()
            for key in ('modello', 'strumenti', 'guardiano'):
                x, y = self.shortcut_center(key)
                hit = app.root.winfo_containing(app.core_canvas.winfo_rootx()+round(x),
                                               app.core_canvas.winfo_rooty()+round(y))
                self.assertEqual(hit, app.core_canvas, (size, key))
            self.assertLessEqual(app.composer.winfo_x()+app.composer.winfo_width(), app.chat_frame.winfo_width())
        self.assertFalse((app_config.data_dir() / 'desktop.log').exists())


if __name__ == '__main__':
    unittest.main()
