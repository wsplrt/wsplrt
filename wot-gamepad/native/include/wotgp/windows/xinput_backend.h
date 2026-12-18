#ifndef WOTGP_WINDOWS_XINPUT_BACKEND_H_
#define WOTGP_WINDOWS_XINPUT_BACKEND_H_

#include <memory>

#include "wotgp/gamepad.h"

namespace wotgp {
namespace windows {

// Read-only XInput backend. It does not inject DLLs, emulate devices, or send
// keyboard/mouse input. The diagnostic executable is the only current user.
class XInputBackend {
 public:
  XInputBackend();
  ~XInputBackend();

  XInputBackend(const XInputBackend&) = delete;
  XInputBackend& operator=(const XInputBackend&) = delete;

  bool available() const;
  const char* libraryName() const;
  RawState poll();

 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};

}  // namespace windows
}  // namespace wotgp

#endif  // WOTGP_WINDOWS_XINPUT_BACKEND_H_
