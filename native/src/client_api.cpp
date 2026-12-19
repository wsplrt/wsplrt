#include "wotgp/c_api.h"

#include <cstring>

#ifdef _WIN32
#include <new>
#include <windows.h>

#include "wotgp/windows/xinput_backend.h"

namespace {

wotgp::windows::XInputBackend* sharedXInputBackend() {
  // One process-lifetime backend supplies both the name and every poll. This
  // avoids unloading XInput during Python/DLL shutdown and prevents the name
  // and samples from coming from different LoadLibrary instances.
  static wotgp::windows::XInputBackend* backend =
      new (std::nothrow) wotgp::windows::XInputBackend();
  return backend;
}

}  // namespace
#endif

/*
 * Process-lifetime XInput boundary used by the Python client bridge.
 *
 * The return value reports runtime/API availability, not controller presence.
 * Controller presence is WotgpRawState::connected. Every failure returns a
 * zeroed state so a client cannot accidentally reuse a previous frame.
 */
WOTGP_API int wotgp_xinput_poll(WotgpRawState* out_state) {
  if (out_state == NULL) {
    return 0;
  }
  std::memset(out_state, 0, sizeof(*out_state));
  out_state->controller_index = -1;
#ifdef _WIN32
  try {
    wotgp::windows::XInputBackend* backend = sharedXInputBackend();
    if (backend == NULL || !backend->available()) {
      return 0;
    }
    const wotgp::RawState raw = backend->poll();
    out_state->connected = raw.connected ? 1 : 0;
    out_state->controller_index = raw.controller_index;
    out_state->packet_number = raw.packet_number;
    out_state->buttons = raw.buttons;
    out_state->left_x = raw.left_x;
    out_state->left_y = raw.left_y;
    out_state->right_x = raw.right_x;
    out_state->right_y = raw.right_y;
    out_state->left_trigger = raw.left_trigger;
    out_state->right_trigger = raw.right_trigger;
    return 1;
  } catch (...) {
    std::memset(out_state, 0, sizeof(*out_state));
    out_state->controller_index = -1;
    return 0;
  }
#else
  return 0;
#endif
}

WOTGP_API const char* wotgp_xinput_library_name(void) {
#ifdef _WIN32
  try {
    wotgp::windows::XInputBackend* backend = sharedXInputBackend();
    if (backend != NULL && backend->available()) {
      return backend->libraryName();
    }
  } catch (...) {
  }
#endif
  return "unavailable";
}

WOTGP_API int wotgp_client_has_focus(void) {
#ifdef _WIN32
  const HWND foreground = GetForegroundWindow();
  DWORD process_id = 0;
  if (foreground == NULL ||
      GetWindowThreadProcessId(foreground, &process_id) == 0) {
    return 0;
  }
  return process_id == GetCurrentProcessId() ? 1 : 0;
#else
  return 1;
#endif
}
