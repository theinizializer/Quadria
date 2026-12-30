#!/usr/bin/env bash
# Build the Windows x64 entry point with Clang, LLD and MinGW headers/libs.
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
dest="$(realpath -m "$1")"
sdk="$(realpath "$2")"
stage="$(mktemp -d)"
cd "$stage"
python3 - "$src/../assets/icons" <<'PY'
from pathlib import Path
import struct,sys
# ICO can hold the existing PNG icon variants without converting them.
icons=[(s,(Path(sys.argv[1])/f'jarvis-{s}.png').read_bytes()) for s in (16,24,32,48,64,128,256)]
offset = 6 + len(icons)*16
with open('jarvis.ico','wb') as f:
    f.write(struct.pack('<HHH',0,1,len(icons)))
    for size, data in icons:
        f.write(struct.pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(data),offset))
        offset+=len(data)
    for _,data in icons:
        f.write(data)
PY
llvm-rc /fo launcher.res "$src/launcher.rc"
clang --target=x86_64-w64-windows-gnu -isystem "$sdk/include" -Os -ffreestanding -c "$src/launcher.c" -o launcher.obj
lld-link /nologo /machine:x64 /nodefaultlib /subsystem:windows /entry:launch /timestamp:0 "/out:$dest" launcher.obj launcher.res "$sdk/lib/libkernel32.a" "$sdk/lib/libuser32.a"
cd "$src"
unlink "$stage/launcher.obj"
unlink "$stage/launcher.res"
unlink "$stage/jarvis.ico"
rmdir "$stage"
