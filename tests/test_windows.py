"""Integration tests using a Windows interpreter and throwaway data only."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave

from app_config import Settings, config_dir, data_dir, curl_executable
from agent_runtime import guarded_path, read_text, local_path
from jarvis_v10 import Jarvis
from task_io import run_command, TaskCancelled


@unittest.skipUnless(os.name == 'nt', 'Tests for Windows x64')
class WindowsDesktop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='JARVIS prova è ', dir=Path.home())
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, {'LOCALAPPDATA':str(self.root/'AppData'/'Local'),
                                     'USERPROFILE':str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        from installation import AccountSetup, owner_record
        AccountSetup(prompt=lambda: owner_record('Test', 'sample-1', 'sample-1')).complete()
        self.host = Jarvis(settings=Settings(config_dir()))
        self.assertTrue(self.host.authenticate('sample-1'))
        self.addCleanup(self.host._shutdown)
        self.host._cfg.update(ollama_autostart=False, auto_fallback=False)

    def test_settings_and_service_key_round_trip(self):
        s = self.host.settings
        s.save(updates={'lang':'it'})
        s.save_secrets({'JARVIS_TEST_VALUE':'esempio è privato'})
        self.assertNotIn('esempio',s.secret_path.read_text('ascii'))
        os.environ.pop('JARVIS_TEST_VALUE')
        self.assertEqual(Settings(config_dir()).secret('JARVIS_TEST_VALUE'),'esempio è privato')
        self.assertFalse((s.directory/'.env').exists())
        self.assertIn('Windows',self.host._sys_prompt())
        self.assertIn('Windows',self.host.process('info pc'))
        self.assertNotEqual(data_dir(), config_dir())

    def test_structured_tools_file_identity_and_backup(self):
        def invoke(name, **args):
            return self.host._agent_runtime()._tool(name,args,True)
        path = self.root / 'Spazi e accenti' / 'più.txt'
        self.assertEqual(local_path(r'%USERPROFILE%\Spazi e accenti\più.txt'), path)
        created = invoke('write_text_file',path=str(path),content='caffè\nnuova riga')
        self.assertTrue(created['verified'])
        with self.assertRaises(FileExistsError):
            invoke('write_text_file',path=str(path),content='altra versione')
        updated = invoke('write_text_file',path=str(path),content='nuovo',overwrite=True,expected_sha256=created['sha256'])
        self.assertEqual(read_text(updated['backup_path'])['content'],'caffè\nnuova riga')
        dest = self.root / 'copia.txt'
        self.assertTrue(invoke('copy_file',source=str(path),destination=str(dest))['verified'])
        self.assertEqual(dest.read_bytes(),b'nuovo')
        for item in ['UsErS.JsOn','.ENV','file:stream','CON','APPDATA/a','../fuori','C:relativo',r'\\server\share\x']:
            with self.subTest(path=item), self.assertRaises((PermissionError,ValueError)):
                guarded_path(item)

    def test_command_timeout_and_cancel(self):
        result = self.host._execute('echo comando-confermato',confirmed=True)
        self.assertEqual(result,'comando-confermato')
        self.assertTrue(self.host.process('run ver'))
        command=[sys.executable,'-I','-c','import time; time.sleep(20)']
        with self.assertRaises(subprocess.TimeoutExpired):
            run_command(command,timeout=.3,cancel_event=threading.Event())
        cancel=threading.Event()
        child=self.root/'child.txt'
        code="import time,pathlib,sys;time.sleep(1.4);pathlib.Path(sys.argv[1]).touch()"
        script="import subprocess,sys,time;subprocess.Popen([sys.executable,'-I','-c',*sys.argv[1:]]);time.sleep(20)"
        timer=threading.Timer(.7,cancel.set)
        timer.start()
        with self.assertRaises(TaskCancelled):
            run_command([sys.executable,'-I','-c',script,code,str(child)],timeout=6,cancel_event=cancel)
        timer.join()
        time.sleep(1.6)
        self.assertFalse(child.exists())

    def test_ollama_and_web_over_loopback(self):
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        calls=[]
        class Local(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def reply(self, body):
                data=json.dumps(body,ensure_ascii=False).encode()
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            def do_GET(self):
                self.reply({'models':[{'name':'prova'}]} if self.path=='/api/tags' else {'test':'caffè'})
            def do_POST(self):
                request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                if self.path=='/api/show':
                    self.reply({'capabilities':['tools']})
                elif self.path=='/api/chat':
                    calls.append(request)
                    self.reply({'message':{'role':'assistant','content':'Risposta di prova.'}})
                else:
                    self.send_error(404)
        server=ThreadingHTTPServer(('127.0.0.1',0),Local)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        base=f'http://127.0.0.1:{server.server_port}'
        self.host._cfg.update(ollama_host=base,model='prova')
        self.assertEqual(self.host.process('Fai una prova di conversazione'),'Risposta di prova.')
        self.assertEqual(calls[0]['model'],'prova')
        self.assertIn('cmd.exe',json.dumps(calls[0]['tools']))
        self.assertTrue(curl_executable())
        response = self.host.curl_fetch(base+'/test')
        self.assertEqual(response['http_status'],200,response)
        self.assertIn('caffè',str(response))

    def test_windows_audio_decode_without_sound_device(self):
        from windows_audio import decode
        path = self.root / 'silenzio.wav'
        with wave.open(str(path),'wb') as stream:
            stream.setparams((1,2,24000,0,'NONE',''))
            stream.writeframes(bytes(4800))
        with wave.open(io.BytesIO(decode(path)),'rb') as decoded:
            self.assertEqual(decoded.getframerate(),24000)
            self.assertEqual(decoded.getnchannels(),1)

    def test_floating_hud(self):
        import tkinter as tk
        from windows_support import WindowsSatellite,foreground_info
        root = tk.Tk()
        self.addCleanup(root.destroy)
        sat = WindowsSatellite(root, self.host._cfg)
        self.addCleanup(sat.close)
        for mode in ('text','voice'):
            sat.update(visible=True,mode=mode,state='idle',level=0,theme=['Blu ionico',None,55,'#050911'])
            root.update()
            self.assertTrue(sat.visible)
        self.assertIn(foreground_info()[0],(True,False,None))
        sat.update(visible=False,mode='text',state='idle',level=0,theme=[])
        self.assertFalse(sat.visible)
