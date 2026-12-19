#include "wotgp/c_api.h"

#include <algorithm>
#include <cstdint>
#include <new>

#include "wotgp/gamepad.h"

struct WotgpProcessor {
  explicit WotgpProcessor(const wotgp::Config& config) : impl(config) {}
  wotgp::Processor impl;
};

namespace {

wotgp::Config toCppConfig(const WotgpConfig& config) {
  wotgp::Config result;
  result.left_deadzone = config.left_deadzone;
  result.right_deadzone = config.right_deadzone;
  result.trigger_deadzone = config.trigger_deadzone;
  result.response_curve = config.response_curve;
  result.invert_left_y = config.invert_left_y != 0;
  result.invert_right_y = config.invert_right_y != 0;
  return result;
}

WotgpConfig toCConfig(const wotgp::Config& config) {
  WotgpConfig result;
  result.left_deadzone = config.left_deadzone;
  result.right_deadzone = config.right_deadzone;
  result.trigger_deadzone = config.trigger_deadzone;
  result.response_curve = config.response_curve;
  result.invert_left_y = config.invert_left_y ? 1 : 0;
  result.invert_right_y = config.invert_right_y ? 1 : 0;
  return result;
}

std::int16_t toInt16(std::int32_t value) {
  return static_cast<std::int16_t>(std::max(-32768, std::min(32767, value)));
}

std::uint8_t toUint8(std::uint32_t value) {
  return static_cast<std::uint8_t>(std::min(255u, value));
}

}  // namespace

WOTGP_API uint32_t wotgp_abi_version(void) { return WOTGP_ABI_VERSION; }

WOTGP_API WotgpConfig wotgp_default_config(void) {
  return toCConfig(wotgp::defaultConfig());
}

WOTGP_API WotgpProcessor* wotgp_processor_create(const WotgpConfig* config) {
  const wotgp::Config cpp_config = config != NULL
      ? toCppConfig(*config)
      : wotgp::defaultConfig();
  return new (std::nothrow) WotgpProcessor(cpp_config);
}

WOTGP_API void wotgp_processor_destroy(WotgpProcessor* processor) {
  delete processor;
}

WOTGP_API void wotgp_processor_reset(WotgpProcessor* processor) {
  if (processor != NULL) {
    processor->impl.reset();
  }
}

WOTGP_API int wotgp_processor_set_config(WotgpProcessor* processor,
                               const WotgpConfig* config) {
  if (processor == NULL || config == NULL) {
    return 0;
  }
  processor->impl.setConfig(toCppConfig(*config));
  return 1;
}

WOTGP_API int wotgp_processor_process(WotgpProcessor* processor,
                            const WotgpRawState* raw,
                            WotgpFrame* out_frame) {
  if (processor == NULL || raw == NULL || out_frame == NULL) {
    return 0;
  }

  wotgp::RawState cpp_raw = {};
  cpp_raw.connected = raw->connected != 0;
  cpp_raw.controller_index = raw->controller_index;
  cpp_raw.packet_number = raw->packet_number;
  cpp_raw.buttons = static_cast<std::uint16_t>(raw->buttons & 0xFFFFu);
  cpp_raw.left_x = toInt16(raw->left_x);
  cpp_raw.left_y = toInt16(raw->left_y);
  cpp_raw.right_x = toInt16(raw->right_x);
  cpp_raw.right_y = toInt16(raw->right_y);
  cpp_raw.left_trigger = toUint8(raw->left_trigger);
  cpp_raw.right_trigger = toUint8(raw->right_trigger);

  const wotgp::Frame cpp_frame = processor->impl.process(cpp_raw);
  out_frame->connected = cpp_frame.connected ? 1 : 0;
  out_frame->packet_number = cpp_frame.packet_number;
  out_frame->buttons = cpp_frame.buttons;
  out_frame->pressed_buttons = cpp_frame.pressed_buttons;
  out_frame->released_buttons = cpp_frame.released_buttons;
  out_frame->left_x = cpp_frame.left_stick.x;
  out_frame->left_y = cpp_frame.left_stick.y;
  out_frame->right_x = cpp_frame.right_stick.x;
  out_frame->right_y = cpp_frame.right_stick.y;
  out_frame->left_trigger = cpp_frame.left_trigger;
  out_frame->right_trigger = cpp_frame.right_trigger;
  return 1;
}
