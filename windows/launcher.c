/* Native x64 launcher. Start only the interpreter from this extracted folder. */
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#include <windows.h>
static WCHAR root[32768], python[32768];
static WCHAR args[] = L"\"runtime\\pythonw.exe\" -I -B -X utf8 \"app\\windows_start.py\"";
static STARTUPINFOW startup;
static PROCESS_INFORMATION child;

void WINAPI launch(void) {
    DWORD n = GetModuleFileNameW(NULL, root, 32768);
    if (!n || n >= 32700) goto fail;
    while (n && root[n-1] != L'\\') --n;
    if (!n) goto fail;
    root[n] = 0;
    lstrcpyW(python, root);
    lstrcatW(python, L"runtime\\pythonw.exe");
    startup.cb = sizeof(startup);
    if (!CreateProcessW(python, args, NULL, NULL, FALSE, 0, NULL, root, &startup, &child))
        goto fail;
    CloseHandle(child.hThread);
    WaitForSingleObject(child.hProcess, INFINITE);
    DWORD code;
    GetExitCodeProcess(child.hProcess, &code);
    CloseHandle(child.hProcess);
    if (!code) ExitProcess(0);
fail:
    MessageBoxW(NULL, L"Avvio non riuscito. Estrai tutto lo ZIP in una cartella locale e riprova.\nPer vedere i dettagli apri Diagnostica.cmd.", L"Quadria", MB_OK | MB_ICONERROR);
    ExitProcess(1);
}
