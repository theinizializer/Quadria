"""First-run and upgrade regressions. Real accounts and services are never read."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import app_config
from installation import (AccountSetup, InvalidInstallation, RECEIPT, SetupCancelled,
                          SetupRequired, installed_users, owner_record)
from jarvis_v10 import Jarvis
from user_registry import UserRegistry


class Installation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, {'XDG_CONFIG_HOME': temp.name, 'XDG_DATA_HOME': temp.name,
                                      'LOCALAPPDATA': temp.name})
        env.start()
        self.addCleanup(env.stop)
        for mod in (app_config, __import__('jarvis_v10')):
            root = patch.object(mod, 'ROOT', self.root)
            root.start()
            self.addCleanup(root.stop)
        self.directory = app_config.config_dir()
        self.users = self.directory / 'users.json'
        self.receipt = self.directory / RECEIPT

    def prepare(self, password='first-password'):
        return AccountSetup(prompt=lambda: owner_record('  First owner  ', password, password))

    def host(self):
        host = Jarvis(settings=app_config.Settings(self.directory))
        self.addCleanup(host._shutdown)
        return host

    def test_no_first_run_access_or_service_loading(self):
        with patch('jarvis_v10.Settings', side_effect=AssertionError('early settings')):
            with self.assertRaises(SetupRequired):
                Jarvis(discord=True)
        with self.assertRaises(SetupRequired):
            self.host()
        with patch('sys.argv', ['quadria', '--text', '--discord']), patch('sys.stderr'):
            from jarvis_v10 import main
            with self.assertRaises(SystemExit) as result:
                main()
            self.assertEqual(result.exception.code, 1)
        with patch('sys.argv', ['quadria']), patch('setup_ui.announce_blocked') as alert:
            main()
            alert.assert_called_once()
        self.assertFalse(self.users.exists())

    def test_mismatch_and_cancel_leave_no_account(self):
        for name, first, second in [('  ', 'abcdef', 'abcdef'), ('A', '12345', '12345'),
                                    ('A', '      ', '      '), ('A', 'secret1', 'secret2')]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                AccountSetup(prompt=lambda: owner_record(name, first, second))
        with self.assertRaises(SetupCancelled):
            AccountSetup(prompt=lambda: None)
        self.assertFalse(self.users.exists())
        self.assertFalse(self.receipt.exists())

    def test_owner_is_published_last_and_must_login(self):
        setup = self.prepare()
        self.assertFalse(self.users.exists())
        with self.assertRaises(SetupRequired):
            self.host()
        setup.complete()
        self.assertTrue(self.receipt.exists())
        self.assertNotIn('first-password', self.users.read_text() + self.receipt.read_text())
        if os.name != 'nt':
            for path in (self.users, self.receipt):
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        host = self.host()
        self.assertEqual(host.role, 'locked')
        self.assertEqual(host.available_tools(), [])
        self.assertFalse(host.authenticate('wrong-password'))
        self.assertTrue(host.authenticate('first-password'))
        self.assertEqual(host.role, 'admin')
        self.assertEqual(host.registry.display_of(host.session_user), 'First owner')
        host.logout()
        self.receipt.unlink()
        self.assertFalse(host.authenticate('first-password'))
        self.assertEqual(host.role, 'locked')
        with self.assertRaises(SetupRequired):
            self.host()

    def test_failure_publishing_completion_cannot_open_app(self):
        def write(path, data):
            if path.name == RECEIPT:
                with self.assertRaises(SetupRequired):
                    self.host()
                raise OSError('disk')
            app_config.atomic_write(path, data)
        with patch('installation.atomic_write', side_effect=write), self.assertRaises(OSError):
            self.prepare().complete()
        self.assertFalse(self.receipt.exists())
        self.assertFalse(self.users.exists())
        self.prepare('second-password').complete()
        self.assertTrue(self.host().authenticate('second-password'))

    def test_two_installers_cannot_replace_the_first_owner(self):
        one, two = self.prepare(), self.prepare('second-password')
        one.complete()
        with self.assertRaises(InvalidInstallation):
            two.complete()
        host = self.host()
        self.assertFalse(host.authenticate('second-password'))
        self.assertTrue(host.authenticate('first-password'))

    def test_valid_existing_admin_and_guests_are_preserved(self):
        old = UserRegistry(self.users)
        self.assertTrue(old.init_admin('Alice', 'old-admin')[0])
        old.create_secondary('Bob', 'old-guest')
        original = self.users.read_bytes()
        with self.assertRaises(SetupRequired):
            self.host()
        for _ in range(2):
            AccountSetup(prompt=lambda: self.fail('unexpected reset')).complete()
        self.assertEqual(self.users.read_bytes(), original)
        host = self.host()
        self.assertTrue(host.authenticate('old-guest'))
        self.assertEqual(host.role, 'secondary')
        host.logout()
        self.assertTrue(host.authenticate('old-admin'))
        self.assertTrue(host.registry.change_pin(host.session_user, 'old-admin', 'changed-password')[0])
        self.assertTrue(self.host().authenticate('changed-password'))

    def test_only_installer_migrates_a_legacy_registry(self):
        legacy = self.root / 'users.json'
        UserRegistry(legacy).init_admin('Alice', 'previous-admin')
        with self.assertRaises(SetupRequired):
            Jarvis()
        self.assertFalse(self.users.exists())
        AccountSetup(legacy=legacy).complete()
        self.assertTrue(self.host().authenticate('previous-admin'))
        self.users.unlink()
        with self.assertRaises(InvalidInstallation):
            AccountSetup(legacy=legacy, prompt=lambda: self.fail('unexpected registration'))
        with self.assertRaises(SetupRequired):
            self.host()

    def test_missing_corrupt_or_duplicate_admin_fails_closed(self):
        self.prepare().complete()
        original = json.loads(self.users.read_text())
        owner = next(iter(original.values()))
        for value in ('{', '{}', json.dumps({'a':owner, 'b':owner}),
                      json.dumps({'a':dict(owner,role='secondary')}),
                      json.dumps({'a':dict(owner,pin_hash='bad')})):
            self.users.write_text(value)
            with self.assertRaises(InvalidInstallation):
                self.host()
            with self.assertRaises(InvalidInstallation):
                AccountSetup(prompt=lambda: self.fail('unexpected reset'))
        self.users.write_text(json.dumps(original))
        for value in ('{', '{}', '{"version":1,"state":"complete","admin":"other"}'):
            self.receipt.write_text(value)
            with self.assertRaises(InvalidInstallation):
                self.host()

    def test_installation_in_progress_never_starts(self):
        self.prepare().complete()
        (self.root / '.install-lock').mkdir()
        with self.assertRaises(SetupRequired):
            self.host()

    @unittest.skipUnless(os.name == 'nt' or os.environ.get('DISPLAY'), 'GUI')
    def test_setup_form_masks_both_entries_and_retries(self):
        import tkinter as tk
        from setup_ui import SetupForm
        root = tk.Tk()
        try:
            form = SetupForm(root)
            form.picker.current(1)
            form.translate()
            for item, value in zip(form.inputs, ['Alba', 'secret-one', 'secret-two']):
                item.insert(0, value)
            self.assertTrue(all(entry.cget('show') for entry in form.inputs[1:]))
            form.submit()
            self.assertIsNone(form.record)
            self.assertIn('coincidono', form.error.cget('text'))
            self.assertFalse(form.inputs[2].get())
            form.inputs[2].insert(0, 'secret-one')
            form.submit()
            self.assertTrue(form.record)
            self.assertNotIn('secret-one', str(form.record))
        finally:
            try: root.destroy()
            except tk.TclError: pass

    @unittest.skipIf(os.name == 'nt', 'Linux installer')
    def test_dry_run_cancel_rollback_and_success(self):
        import installer
        dest = self.root / 'desktop'
        with patch('installer.prompt_owner', side_effect=SetupCancelled) as prompt:
            installer.install_project(destination=dest, dry_run=True)
            prompt.assert_not_called()
            self.assertFalse(dest.exists())
            with self.assertRaises(SetupCancelled):
                installer.install_project(destination=dest)
        self.assertFalse(self.users.exists())
        self.assertFalse((dest / '.install-lock').exists())
        with patch('installer.prompt_owner', return_value=owner_record('Alba', 'setup-01', 'setup-01')):
            with patch('installer.install_desktop', side_effect=OSError('desktop')), self.assertRaises(OSError):
                installer.install_project(destination=dest)
            self.assertFalse(self.receipt.exists())
            self.assertFalse(self.users.exists())
            installer.install_project(destination=dest, desktop=False)
        self.assertTrue(installed_users(self.directory).verify_admin('setup-01'))
        previous = self.users.read_bytes()
        with patch('installer.prompt_owner', side_effect=AssertionError('unexpected prompt')):
            installer.install_project(mode='reinstall', destination=dest, desktop=False)
        self.assertEqual(self.users.read_bytes(), previous)
