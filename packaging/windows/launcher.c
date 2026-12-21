/* The interpreter and entry point must stay with this launcher. No shell or PATH lookup. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <strsafe.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE prev, PWSTR args, int show) {
    (void)instance; (void)prev; (void)args; (void)show;
    static WCHAR dir[32768], exe[32768], command[32768];
    STARTUPINFOW start = {.cb = sizeof(start)};
    PROCESS_INFORMATION child = {0};
    DWORD result = 70;
    int argc = 0;
    LPWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv) return 70;
    BOOL test = argc == 2 && !wcscmp(argv[1], L"--self-test");
    BOOL demo = argc == 2 && !wcscmp(argv[1], L"--demo");
    LocalFree(argv);
    if (argc != 1 && !test && !demo) return 64;

    HANDLE active = CreateMutexW(NULL, FALSE, L"Local\\JarvisDesktop.Package");
    if (!active) return 70;
    HANDLE changing = OpenMutexW(SYNCHRONIZE, FALSE, L"Local\\JarvisDesktop.Install");
    if (changing) {
        CloseHandle(changing);
        result = 73;
        goto done;
    }
    DWORD len = GetModuleFileNameW(NULL, dir, ARRAYSIZE(dir));
    if (!len || len >= ARRAYSIZE(dir)) goto done;
    WCHAR *slash = wcsrchr(dir, L'\\');
    if (!slash) goto done;
    *slash = 0;
    if (FAILED(StringCchPrintfW(exe, ARRAYSIZE(exe), L"%ls\\runtime\\pythonw.exe", dir))
        || FAILED(StringCchPrintfW(command, ARRAYSIZE(command),
            L"\"%ls\" -I -B -X utf8 \"%ls\\app\\entry.py\"%ls",
            exe, dir, test ? L" --self-test" : demo ? L" --demo" : L""))) goto done;
    if (!CreateProcessW(exe, command, NULL, NULL, FALSE, 0, NULL, dir, &start, &child)) goto done;
    CloseHandle(child.hThread);
    if (WaitForSingleObject(child.hProcess, INFINITE) == WAIT_OBJECT_0)
        GetExitCodeProcess(child.hProcess, &result);
    CloseHandle(child.hProcess);
done:
    CloseHandle(active);
    if (!test && result != 0 && result != 1)
        MessageBoxW(NULL, result == 73 ? L"Finish setup before starting Jarvis." :
            L"Jarvis could not start. Keep the app and runtime folders next to Jarvis.exe.",
            L"Jarvis", MB_OK | MB_ICONERROR);
    return (int)result;
}
