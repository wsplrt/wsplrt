#include <windows.h>

#include <atomic>
#include <cstdint>
#include <iomanip>
#include <iostream>

#include "wotgp/gamepad.h"
#include "wotgp/windows/xinput_backend.h"

namespace {

std::atomic<bool> g_running(true);

BOOL WINAPI onConsoleControl(DWORD control_type) {
  switch (control_type) {
    case CTRL_C_EVENT:
    case CTRL_BREAK_EVENT:
    case CTRL_CLOSE_EVENT:
    case CTRL_SHUTDOWN_EVENT:
      g_running.store(false);
      return TRUE;
    default:
      return FALSE;
  }
}

void printTransition(const char* label, std::uint16_t mask) {
  if (mask == 0) {
    return;
  }
  struct ButtonName {
    std::uint16_t bit;
    const char* name;
  };
  const ButtonName names[] = {
      {WOTGP_BUTTON_DPAD_UP, "DPAD_UP"},
      {WOTGP_BUTTON_DPAD_DOWN, "DPAD_DOWN"},
      {WOTGP_BUTTON_DPAD_LEFT, "DPAD_LEFT"},
      {WOTGP_BUTTON_DPAD_RIGHT, "DPAD_RIGHT"},
      {WOTGP_BUTTON_START, "START"},
      {WOTGP_BUTTON_BACK, "BACK"},
      {WOTGP_BUTTON_LEFT_THUMB, "LEFT_THUMB"},
      {WOTGP_BUTTON_RIGHT_THUMB, "RIGHT_THUMB"},
      {WOTGP_BUTTON_LEFT_SHOULDER, "LEFT_SHOULDER"},
      {WOTGP_BUTTON_RIGHT_SHOULDER, "RIGHT_SHOULDER"},
      {WOTGP_BUTTON_A, "A"},
      {WOTGP_BUTTON_B, "B"},
      {WOTGP_BUTTON_X, "X"},
      {WOTGP_BUTTON_Y, "Y"},
  };

  std::cout << label;
  for (const ButtonName& button : names) {
    if ((mask & button.bit) != 0) {
      std::cout << ' ' << button.name;
    }
  }
  std::cout << '\n';
}

}  // namespace

int main() {
  SetConsoleCtrlHandler(onConsoleControl, TRUE);

  wotgp::windows::XInputBackend backend;
  if (!backend.available()) {
    std::cerr << "XInput library was not found. Install the Xbox controller "
                 "driver and run this program on Windows.\n";
    return 2;
  }

  std::cout << "Read-only XInput diagnostic using " << backend.libraryName()
            << ". No input is sent to any game. Press Ctrl+C to stop.\n";

  wotgp::Processor processor;
  bool was_connected = false;
  while (g_running.load()) {
    const wotgp::Frame frame = processor.process(backend.poll());
    if (frame.connected) {
      if (!was_connected) {
        std::cout << "Controller connected.\n";
      }
      std::cout << "packet=" << frame.packet_number
                << " buttons=0x" << std::hex << frame.buttons << std::dec
                << std::setprecision(3) << std::fixed
                << " L=(" << frame.left_stick.x << ',' << frame.left_stick.y
                << ") R=(" << frame.right_stick.x << ','
                << frame.right_stick.y << ") LT=" << frame.left_trigger
                << " RT=" << frame.right_trigger << '\n';
      printTransition("Pressed:", frame.pressed_buttons);
      printTransition("Released:", frame.released_buttons);
    } else if (was_connected) {
      std::cout << "Controller disconnected; all buttons released.\n";
      printTransition("Released:", frame.released_buttons);
    } else {
      std::cout << "No XInput controller detected. Connect an Xbox controller "
                   "and press any button.\n";
    }
    was_connected = frame.connected;
    Sleep(250);
  }

  std::cout << "Stopped.\n";
  return 0;
}
