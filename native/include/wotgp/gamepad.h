#ifndef WOTGP_GAMEPAD_H_
#define WOTGP_GAMEPAD_H_

#include <cstdint>

#include "wotgp/buttons.h"

namespace wotgp {

struct Vec2 {
  float x;
  float y;
};

struct Config {
  float left_deadzone;
  float right_deadzone;
  float trigger_deadzone;
  float response_curve;
  bool invert_left_y;
  bool invert_right_y;
};

Config defaultConfig();
Config sanitized(Config config);

// Raw values use the XInput ranges. This struct is platform-independent so the
// normalization and transition logic can be tested without Windows.
struct RawState {
  bool connected;
  std::uint32_t packet_number;
  std::uint16_t buttons;
  std::int16_t left_x;
  std::int16_t left_y;
  std::int16_t right_x;
  std::int16_t right_y;
  std::uint8_t left_trigger;
  std::uint8_t right_trigger;
  int controller_index = -1;
};

struct Frame {
  bool connected;
  std::uint32_t packet_number;
  std::uint16_t buttons;
  std::uint16_t pressed_buttons;
  std::uint16_t released_buttons;
  Vec2 left_stick;
  Vec2 right_stick;
  float left_trigger;
  float right_trigger;
};

// Stick Y follows XInput: up is positive. A client adapter must convert this
// to its own coordinate system and apply frame-time/sensitivity scaling.
Vec2 normalizeStick(std::int16_t x, std::int16_t y, float deadzone,
                    float response_curve, bool invert_y);
float normalizeTrigger(std::uint8_t value, float deadzone);

class Processor {
 public:
  explicit Processor(Config config = defaultConfig());

  void setConfig(Config config);
  const Config& config() const { return config_; }

  Frame process(const RawState& raw);
  void reset();

 private:
  Config config_;
  std::uint16_t previous_buttons_;
  bool was_connected_;
};

}  // namespace wotgp

#endif  // WOTGP_GAMEPAD_H_
