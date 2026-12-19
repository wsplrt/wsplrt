#include "wotgp/windows/xinput_backend.h"

#include <windows.h>
#include <xinput.h>

#include <cstddef>
#include <string>

namespace wotgp {
namespace windows {

struct XInputBackend::Impl {
  using GetStateFunction = DWORD(WINAPI*)(DWORD, XINPUT_STATE*);

  Impl() : library(NULL), get_state(NULL) {
    wchar_t system_directory[MAX_PATH];
    const UINT directory_length = GetSystemDirectoryW(
        system_directory, MAX_PATH);
    if (directory_length == 0 || directory_length >= MAX_PATH) {
      return;
    }

    const wchar_t* candidates[] = {
        L"xinput1_4.dll", L"xinput1_3.dll", L"xinput9_1_0.dll"};
    const char* narrow_names[] = {
        "xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"};
    for (std::size_t index = 0; index < 3; ++index) {
      // Absolute System32 path avoids loading a lookalike DLL from the CWD.
      const std::wstring full_path = std::wstring(system_directory) +
          L"\\" + candidates[index];
      library = LoadLibraryW(full_path.c_str());
      if (library == NULL) {
        continue;
      }
      get_state = reinterpret_cast<GetStateFunction>(
          GetProcAddress(library, "XInputGetState"));
      if (get_state != NULL) {
        library_name = narrow_names[index];
        return;
      }
      FreeLibrary(library);
      library = NULL;
    }
  }

  ~Impl() {
    if (library != NULL) {
      FreeLibrary(library);
    }
  }

  HMODULE library;
  GetStateFunction get_state;
  std::string library_name;
};

XInputBackend::XInputBackend() : impl_(new Impl()) {}
XInputBackend::~XInputBackend() = default;

bool XInputBackend::available() const {
  return impl_->get_state != NULL;
}

const char* XInputBackend::libraryName() const {
  return impl_->library_name.c_str();
}

RawState XInputBackend::poll() {
  RawState raw = {};
  if (!available()) {
    return raw;
  }

  for (DWORD index = 0; index < XUSER_MAX_COUNT; ++index) {
    XINPUT_STATE state = {};
    if (impl_->get_state(index, &state) != ERROR_SUCCESS) {
      continue;
    }

    raw.connected = true;
    raw.controller_index = static_cast<int>(index);
    raw.packet_number = state.dwPacketNumber;
    raw.buttons = state.Gamepad.wButtons;
    raw.left_x = state.Gamepad.sThumbLX;
    raw.left_y = state.Gamepad.sThumbLY;
    raw.right_x = state.Gamepad.sThumbRX;
    raw.right_y = state.Gamepad.sThumbRY;
    raw.left_trigger = state.Gamepad.bLeftTrigger;
    raw.right_trigger = state.Gamepad.bRightTrigger;
    return raw;
  }
  return raw;
}

}  // namespace windows
}  // namespace wotgp
