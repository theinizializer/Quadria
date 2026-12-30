"""Install a test account in the caller's temporary settings directory."""
from installation import AccountSetup, owner_record
from jarvis_v10 import Jarvis


def desktop(*, settings, password="ABC234", login=True):
    AccountSetup(directory=settings.directory,
                 prompt=lambda: owner_record("Admin", password, password)).complete()
    host = Jarvis(settings=settings)
    if login and not host.authenticate(password):
        raise AssertionError("Test owner login failed")
    return host
