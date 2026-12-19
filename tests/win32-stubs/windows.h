#ifndef WOTGP_TEST_WINDOWS_H_
#define WOTGP_TEST_WINDOWS_H_

// Compile-only declarations for Linux -fsyntax-only. Never used in a DLL.
#include <cstdint>

#define WINAPI
#define MAX_PATH 260

typedef std::uint32_t DWORD;
typedef int BOOL;
typedef unsigned int UINT;
typedef void* HMODULE;
typedef void* HWND;
typedef void (*FARPROC)();

extern "C" {
UINT GetSystemDirectoryW(wchar_t* buffer, UINT size);
HMODULE LoadLibraryW(const wchar_t* path);
FARPROC GetProcAddress(HMODULE module, const char* name);
BOOL FreeLibrary(HMODULE module);
HWND GetForegroundWindow();
DWORD GetWindowThreadProcessId(HWND window, DWORD* process_id);
DWORD GetCurrentProcessId();
}

#endif
