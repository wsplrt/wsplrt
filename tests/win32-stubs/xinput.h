#ifndef WOTGP_TEST_XINPUT_H_
#define WOTGP_TEST_XINPUT_H_

// Compile-only XInput layout used by the backend syntax check.
#include <windows.h>

#define XUSER_MAX_COUNT 4
#define ERROR_SUCCESS 0

typedef struct WOTGP_TEST_XINPUT_GAMEPAD {
  std::uint16_t wButtons;
  std::uint8_t bLeftTrigger;
  std::uint8_t bRightTrigger;
  std::int16_t sThumbLX;
  std::int16_t sThumbLY;
  std::int16_t sThumbRX;
  std::int16_t sThumbRY;
} WOTGP_TEST_XINPUT_GAMEPAD;

typedef struct WOTGP_TEST_XINPUT_STATE {
  DWORD dwPacketNumber;
  WOTGP_TEST_XINPUT_GAMEPAD Gamepad;
} XINPUT_STATE;

#endif
