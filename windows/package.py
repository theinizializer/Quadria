"""Generate a clean Windows ZIP from an explicit source list and a fresh runtime."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
MODULES = """
agent_runtime api_key_pool app_config audio_checks chat_store chat_view command_policy ui_language
commands_module desktop_visibility discord_runtime discord_ui email_module floating_ui
jarvis_app living_clover quadria_graphics quadria_theme appearance_ui ambient_ui jarvis_hud jarvis_memory_engine jarvis_secrets jarvis_v10 language_module
mcp_client microphone_feed persona_module pin_auth project_audit provider_context
provider_fallback satellite_client session_idle skills/skill_base speech_output speech_input speech_models speech_ui local_voice ssh_module
task_io translator_module user_registry utils_module vector_scene vision_runtime
vision_ui voice_commands voice_module voice_session voice_ui web_module web_scraper
windows_audio windows_check windows_components windows_start windows_support windows_install installation setup_ui
""".split()
FILES = [name+'.py' for name in MODULES] + [
    'assets/jarvis-icon-v2.png', 'assets/clover.png', 'assets/clover-small.png', 'assets/clover-full.png', 'assets/quadrifoglio.svg', 'requirements-windows.txt',
    'requirements-mic-windows.txt', 'requirements-vision-windows.txt',
    *[f'assets/icons/jarvis-{size}.png' for size in (16,22,24,32,48,64,128,256)]
]
PRIVATE = {'install-state.json', '.env', '.env.enc', 'users.json', 'config.json', 'services.dpapi',
           'ssh_hosts.json', 'auth.json', 'credentials.json', 'token.json'}


def source(path):
    item = ROOT / path
    if item.is_symlink() or not item.resolve().is_relative_to(ROOT):
        raise ValueError(f'Collegamento non ammesso: {path}')
    if item.suffix != '.py':
        return item.read_bytes()
    text = item.read_text(encoding='utf-8')
    compile(text, path, 'exec')
    return text.encode()


def package(runtime, launcher, dest):
    for name in ('python.exe', 'pythonw.exe', 'python312.dll', 'DLLs/_tkinter.pyd',
                 'curl/bin/curl.exe', 'Lib/site-packages/psutil/__init__.py', 'LICENSE.txt'):
        if not (runtime/name).is_file():
            raise ValueError(f'Runtime incompleto: {name}')
    if launcher.read_bytes()[:2] != b'MZ':
        raise ValueError('Launcher Windows non valido')
    with ZipFile(dest,'x', compression=ZIP_DEFLATED, compresslevel=6) as out:
        out.writestr('Quadria/LICENSE',source('LICENSE'))
        out.write(launcher,'Quadria/Quadria.exe')
        for name in ('Installa.cmd','Componenti.cmd','Diagnostica.cmd','Terminale.cmd','LEGGIMI.txt'):
            out.writestr('Quadria/'+name,source('windows/'+name))
        for name in FILES:
            out.writestr('Quadria/app/'+name,source(name))
        for item in sorted(runtime.rglob('*')):
            rel = item.relative_to(runtime)
            if item.is_symlink() or not item.resolve().is_relative_to(runtime.resolve()):
                raise ValueError(f'Collegamento nel runtime: {rel}')
            if not item.is_file() or '__pycache__' in rel.parts or item.suffix in {'.pyc','.pyo'} or item.name == '.lock':
                continue
            if (item.name.lower() in PRIVATE or item.suffix.lower() in {'.db','.sqlite3','.log','.pfx','.npz'}
                    or item.name.lower().startswith('.env.')):
                raise ValueError(f'Dati inattesi nel runtime: {rel}')
            out.write(item, 'Quadria/runtime/'+rel.as_posix())
    with ZipFile(dest) as out:
        invalid=out.testzip()
        if invalid:
            raise ValueError('File non valido nello ZIP: '+invalid)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime',type=Path,help='Runtime Windows x64 pulito e non utilizzato da utenti')
    parser.add_argument('launcher',type=Path)
    parser.add_argument('dest',type=Path)
    args=parser.parse_args()
    package(args.runtime,args.launcher,args.dest)
