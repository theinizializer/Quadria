"""Per-OS-user installation. Only the installer may publish the completion record."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path

from app_config import atomic_write, config_dir
from user_registry import UserRegistry

RECEIPT = 'install-state.json'


class SetupRequired(RuntimeError):
    """No login, application settings or services until setup has succeeded."""


class InvalidInstallation(SetupRequired):
    """Existing identity files must be recovered, never silently replaced."""


class SetupCancelled(RuntimeError):
    pass


def _receipt(owner):
    return {'version': 1, 'state': 'complete', 'admin': owner}


def _registry(path):
    if path.is_symlink() or not path.is_file():
        raise InvalidInstallation('Registro utenti mancante o non valido.')
    try:
        users = UserRegistry(path)
        users.require_single_admin()
        return users
    except (OSError, ValueError) as exc:
        raise InvalidInstallation('Registro utenti non valido. Ripristina la copia originale.') from exc


def installed_users(directory):
    """Fail closed, even with a valid user file left by an interrupted setup."""
    directory = Path(directory)
    receipt = directory / RECEIPT
    if not os.path.lexists(receipt):
        raise SetupRequired('Installazione incompleta.')
    if receipt.is_symlink() or not receipt.is_file():
        raise InvalidInstallation('Conferma di installazione non valida.')
    try:
        saved = json.loads(receipt.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise InvalidInstallation('Conferma di installazione illeggibile.') from exc
    users = _registry(directory / 'users.json')
    if saved != _receipt(users.admin_key):
        raise InvalidInstallation('Installazione e registro utenti non corrispondono.')
    return users


def owner_record(name, password, confirmation):
    """Only the hashed credential leaves the installer's input step."""
    if not name.strip():
        raise ValueError('name')
    if len(password) < 6 or not password.strip():
        raise ValueError('short')
    if password != confirmation:
        raise ValueError('mismatch')
    return UserRegistry.admin_record(name.strip(), password)


@contextmanager
def _publishing(directory):
    """Serialize only the short commit, even for simultaneous installs to different folders."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    guard = directory / '.setup-lock'
    try:
        guard.mkdir(mode=0o700)
    except FileExistsError:
        raise SetupRequired('Configurazione già in corso. Riprova al termine.') from None
    try:
        yield
    finally:
        guard.rmdir()


class AccountSetup:
    """Prepare before replacing files, publish only after the other install steps."""

    def __init__(self, *, directory=None, legacy=None, prompt=None):
        self.directory = Path(directory) if directory is not None else config_dir()
        self.path = self.directory / 'users.json'
        self.receipt = self.directory / RECEIPT
        self.pending = None
        if os.path.lexists(self.receipt):
            self.owner = installed_users(self.directory).admin_key
        elif os.path.lexists(self.path):
            # Existing v10 installation. Do not rewrite users, roles or credentials.
            self.owner = _registry(self.path).admin_key
        elif legacy is not None and os.path.lexists(legacy):
            # Only the previous installation at the destination, never a downloaded source.
            old = _registry(legacy)
            self.owner = old.admin_key
            self.pending = legacy.read_text(encoding='utf-8')
        else:
            if prompt is None:
                raise SetupRequired('Crea un amministratore con il programma di installazione.')
            record = prompt()
            if not record:
                raise SetupCancelled('Configurazione annullata.')
            self.owner = next(iter(record))
            self.pending = json.dumps(record, ensure_ascii=False, indent=2)

    def complete(self):
        with _publishing(self.directory):
            if os.path.lexists(self.receipt):
                users = installed_users(self.directory)
                if self.pending is not None or users.admin_key != self.owner:
                    raise InvalidInstallation('La configurazione è cambiata. Riesegui l’installer.')
                return
            if self.pending is not None:
                if os.path.lexists(self.path):
                    raise InvalidInstallation('Registro utenti già presente. Riesegui l’installer.')
                atomic_write(self.path, self.pending)
            try:
                if _registry(self.path).admin_key != self.owner:
                    raise InvalidInstallation('Amministratore cambiato durante l’installazione.')
                atomic_write(self.receipt, json.dumps(_receipt(self.owner)) + '\n')
            except BaseException:
                # A failed first install must not leave the attempted password in effect.
                if (self.pending is not None and not os.path.lexists(self.receipt)
                        and self.path.read_text(encoding='utf-8') == self.pending):
                    self.path.unlink()
                raise
