"""Cross-build the portable x64 release on Linux in a fresh temporary directory."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.request import urlretrieve
from zipfile import ZipFile

from package import ROOT, package

PYTHON = 'cpython-3.12.16-windows-x86_64-none'
CURL_URL = 'https://curl.se/windows/dl-8.24.0_4/curl-8.24.0_4-win64-mingw.zip'
CURL_SHA256 = '0dde57adcdb805c3eb0a1200d944527c19c16bddc84c5465ce3efdad7b4e4064'


def add_curl(work, runtime):
    bundle = work/'curl.zip'
    urlretrieve(CURL_URL, bundle)
    if hashlib.sha256(bundle.read_bytes()).hexdigest() != CURL_SHA256:
        raise ValueError('Checksum curl non valido')
    with ZipFile(bundle) as archive:
        for info in archive.infolist():
            rel = Path(*Path(info.filename).parts[1:])
            if (rel.as_posix() in ('bin/curl.exe','BUILD-MANIFEST.txt','COPYING.txt','README.txt') or
                    rel.name.lower().startswith(('license','copying','authors','copyright'))):
                target = runtime/'curl'/rel
                if not target.resolve().is_relative_to((runtime/'curl').resolve()):
                    raise ValueError('Percorso archivio non valido')
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(archive.read(info))


def build(sdk, output, whisper_cli=None):
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(prefix='jarvis-win-') as tmp:
        work = Path(tmp)
        runtime = work/'runtime'
        exe = work/'Quadria.exe'
        subprocess.run(['bash',ROOT/'windows/build_launcher.sh',exe,sdk],check=True)
        subprocess.run(['uv','python','install',PYTHON,'--no-bin','--install-dir',work/'python'],check=True)
        shutil.copytree(work/'python'/PYTHON,runtime,ignore=shutil.ignore_patterns('python','__pycache__'))
        subprocess.run(['uv','pip','install','--python-version','3.12','--python-platform','x86_64-pc-windows-msvc',
                        '--only-binary',':all:','--target',work/'deps','-r',ROOT/'requirements-windows.txt'],check=True)
        shutil.copytree(work/'deps',runtime/'Lib/site-packages',dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('bin','__pycache__'))
        add_curl(work, runtime)
        if whisper_cli:
            shutil.copyfile(whisper_cli, runtime/'whisper-cli.exe')
            shutil.copyfile(ROOT/'bin/whisper-LICENSE.txt', runtime/'whisper-LICENSE.txt')
        package(runtime,exe,work/'Quadria.zip')
        with (work/'Quadria.zip').open('rb') as src, output.open('xb') as dest:
            shutil.copyfileobj(src,dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--sdk',type=Path,default=Path('/usr/x86_64-w64-mingw32'))
    parser.add_argument('--whisper-cli',type=Path,help='Standalone x64 whisper.cpp Vulkan executable')
    args = parser.parse_args()
    build(args.sdk, args.output, args.whisper_cli)
