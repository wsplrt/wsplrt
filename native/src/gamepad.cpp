#include "wotgp/gamepad.h"

#include <algorithm>
#include <cmath>

namespace wotgp {
namespace {

const float kDefaultLeftDeadzone = 0.18f;
const float kDefaultRightDeadzone = 0.16f;
const float kDefaultTriggerDeadzone = 0.04f;
const float kDefaultResponseCurve = 1.0f;
const std::uint16_t kAllButtons =
    static_cast<std::uint16_t>(WOTGP_ALL_BUTTONS);

float numberOr(float value, float fallback) {
  // NaN has no meaningful clamp direction; infinities clamp to the range end.
  return std::isnan(value) ? fallback : value;
}

float cleanDeadzone(float value, float fallback) {
  return std::max(0.0f, std::min(0.95f, numberOr(value, fallback)));
}

float cleanCurve(float value) {
  return std::max(0.25f, std::min(4.0f,
      numberOr(value, kDefaultResponseCurve)));
}

float normalizeAxis(std::int16_t value) {
  // Use the full negative range without overflowing on -32768.
  if (value < 0) {
    return static_cast<float>(value) / 32768.0f;
  }
  return static_cast<float>(value) / 32767.0f;
}

}  // namespace

Config defaultConfig() {
  Config config;
  config.left_deadzone = kDefaultLeftDeadzone;
  config.right_deadzone = kDefaultRightDeadzone;
  config.trigger_deadzone = kDefaultTriggerDeadzone;
  config.response_curve = kDefaultResponseCurve;
  config.invert_left_y = false;
  config.invert_right_y = false;
  return config;
}

Config sanitized(Config config) {
  const Config defaults = defaultConfig();
  config.left_deadzone = cleanDeadzone(config.left_deadzone,
                                       defaults.left_deadzone);
  config.right_deadzone = cleanDeadzone(config.right_deadzone,
                                        defaults.right_deadzone);
  config.trigger_deadzone = cleanDeadzone(config.trigger_deadzone,
                                          defaults.trigger_deadzone);
  config.response_curve = cleanCurve(config.response_curve);
  return config;
}

Vec2 normalizeStick(std::int16_t x, std::int16_t y, float deadzone,
                    float response_curve, bool invert_y) {
  Vec2 normalized = {normalizeAxis(x), normalizeAxis(y)};
  if (invert_y) {
    normalized.y = -normalized.y;
  }

  const float magnitude = std::sqrt(normalized.x * normalized.x +
                                    normalized.y * normalized.y);
  const float zone = cleanDeadzone(deadzone, kDefaultLeftDeadzone);
  if (!std::isfinite(magnitude) || magnitude <= zone || magnitude == 0.0f) {
    Vec2 zero = {0.0f, 0.0f};
    return zero;
  }

  // Radial deadzone preserves the stick direction and avoids a square edge.
  const float clamped_magnitude = std::min(1.0f, magnitude);
  const float scaled = std::max(0.0f, std::min(1.0f,
      (clamped_magnitude - zone) / (1.0f - zone)));
  const float shaped = std::pow(scaled, cleanCurve(response_curve));
  const float scale = shaped / magnitude;
  Vec2 result = {normalized.x * scale, normalized.y * scale};
  return result;
}

float normalizeTrigger(std::uint8_t value, float deadzone) {
  const float normalized = static_cast<float>(value) / 255.0f;
  const float zone = cleanDeadzone(deadzone, kDefaultTriggerDeadzone);
  if (normalized <= zone) {
    return 0.0f;
  }
  return std::max(0.0f, std::min(1.0f,
      (normalized - zone) / (1.0f - zone)));
}

Processor::Processor(Config config)
    : config_(sanitized(config)),
      previous_buttons_(0),
      was_connected_(false) {}

void Processor::setConfig(Config config) {
  config_ = sanitized(config);
}

Frame Processor::process(const RawState& raw) {
  Frame frame = {};
  frame.connected = raw.connected;
  frame.packet_number = raw.packet_number;

  if (!raw.connected) {
    // Release everything on disconnect so a client cannot keep a stuck key.
    frame.released_buttons = was_connected_ ? previous_buttons_ : 0;
    previous_buttons_ = 0;
    was_connected_ = false;
    return frame;
  }

  const std::uint16_t buttons =
      static_cast<std::uint16_t>(raw.buttons & kAllButtons);
  frame.buttons = buttons;
  frame.pressed_buttons = static_cast<std::uint16_t>(
      buttons & static_cast<std::uint16_t>(~previous_buttons_));
  frame.released_buttons = static_cast<std::uint16_t>(
      previous_buttons_ & static_cast<std::uint16_t>(~buttons));

  frame.left_stick = normalizeStick(raw.left_x, raw.left_y,
      config_.left_deadzone, config_.response_curve, config_.invert_left_y);
  frame.right_stick = normalizeStick(raw.right_x, raw.right_y,
      config_.right_deadzone, config_.response_curve, config_.invert_right_y);
  frame.left_trigger = normalizeTrigger(raw.left_trigger,
                                        config_.trigger_deadzone);
  frame.right_trigger = normalizeTrigger(raw.right_trigger,
                                         config_.trigger_deadzone);

  previous_buttons_ = buttons;
  was_connected_ = true;
  return frame;
}

void Processor::reset() {
  previous_buttons_ = 0;
  was_connected_ = false;
}

}  // namespace wotgp
