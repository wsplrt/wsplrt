#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <limits>

#include "wotgp/c_api.h"
#include "wotgp/gamepad.h"

namespace {

int g_failures = 0;

void expectTrue(bool condition, const char* expression, int line) {
  if (!condition) {
    std::cerr << "line " << line << ": expected " << expression << '\n';
    ++g_failures;
  }
}

void expectNear(float actual, float expected, float epsilon,
                const char* expression, int line) {
  if (!std::isfinite(actual) || std::fabs(actual - expected) > epsilon) {
    std::cerr << "line " << line << ": " << expression << "; actual="
              << actual << ", expected=" << expected << '\n';
    ++g_failures;
  }
}

#define EXPECT_TRUE(expression) expectTrue((expression), #expression, __LINE__)
#define EXPECT_NEAR(actual, expected) \
  expectNear((actual), (expected), 0.0001f, #actual " ~ " #expected, __LINE__)

wotgp::RawState connectedRaw() {
  wotgp::RawState raw = {};
  raw.connected = true;
  raw.controller_index = 0;
  return raw;
}

void testDefaultsAndSanitizing() {
  const wotgp::Config defaults = wotgp::defaultConfig();
  EXPECT_NEAR(defaults.left_deadzone, 0.18f);
  EXPECT_NEAR(defaults.right_deadzone, 0.16f);
  EXPECT_NEAR(defaults.trigger_deadzone, 0.04f);
  EXPECT_NEAR(defaults.response_curve, 1.0f);
  EXPECT_TRUE(!defaults.invert_left_y);
  EXPECT_TRUE(!defaults.invert_right_y);

  wotgp::Config config = defaults;
  config.left_deadzone = std::numeric_limits<float>::quiet_NaN();
  config.right_deadzone = 2.0f;
  config.trigger_deadzone = -1.0f;
  config.response_curve = std::numeric_limits<float>::infinity();
  const wotgp::Config clean = wotgp::sanitized(config);
  EXPECT_NEAR(clean.left_deadzone, defaults.left_deadzone);
  EXPECT_NEAR(clean.right_deadzone, 0.95f);
  EXPECT_NEAR(clean.trigger_deadzone, 0.0f);
  EXPECT_NEAR(clean.response_curve, 4.0f);
}

void testCenterAndRadialDeadzone() {
  wotgp::Vec2 value = wotgp::normalizeStick(0, 0, 0.18f, 1.0f, false);
  EXPECT_NEAR(value.x, 0.0f);
  EXPECT_NEAR(value.y, 0.0f);

  // Each component is about 0.1, but their radial magnitude is only 0.141.
  value = wotgp::normalizeStick(3276, 3276, 0.18f, 1.0f, false);
  EXPECT_NEAR(value.x, 0.0f);
  EXPECT_NEAR(value.y, 0.0f);
}

void testRadialRescaleAndClamp() {
  wotgp::Vec2 value = wotgp::normalizeStick(32767, 0, 0.2f, 1.0f, false);
  EXPECT_NEAR(value.x, 1.0f);
  EXPECT_NEAR(value.y, 0.0f);

  value = wotgp::normalizeStick(16384, 0, 0.2f, 1.0f, false);
  EXPECT_NEAR(value.x, 0.375019f);

  value = wotgp::normalizeStick(32767, 32767, 0.2f, 1.0f, false);
  const float magnitude = std::sqrt(value.x * value.x + value.y * value.y);
  EXPECT_NEAR(magnitude, 1.0f);
  EXPECT_NEAR(value.x, value.y);
}

void testNegativeRangeAndInversion() {
  wotgp::Vec2 value = wotgp::normalizeStick(-32768, 0, 0.0f, 1.0f, false);
  EXPECT_NEAR(value.x, -1.0f);

  value = wotgp::normalizeStick(0, 32767, 0.0f, 1.0f, true);
  EXPECT_NEAR(value.y, -1.0f);

  value = wotgp::normalizeStick(0, -32768, 0.0f, 1.0f, true);
  EXPECT_NEAR(value.y, 1.0f);
}

void testResponseCurve() {
  const float axis = 16384.0f / 32767.0f;
  const wotgp::Vec2 linear = wotgp::normalizeStick(16384, 0, 0.0f, 1.0f, false);
  const wotgp::Vec2 squared = wotgp::normalizeStick(16384, 0, 0.0f, 2.0f, false);
  EXPECT_NEAR(linear.x, axis);
  EXPECT_NEAR(squared.x, axis * axis);
}

void testTriggers() {
  EXPECT_NEAR(wotgp::normalizeTrigger(0, 0.04f), 0.0f);
  EXPECT_NEAR(wotgp::normalizeTrigger(10, 0.04f), 0.0f);
  EXPECT_NEAR(wotgp::normalizeTrigger(255, 0.04f), 1.0f);
  EXPECT_NEAR(wotgp::normalizeTrigger(128, 0.0f), 128.0f / 255.0f);
}

void testButtonEdges() {
  wotgp::Processor processor;
  wotgp::RawState raw = connectedRaw();

  raw.buttons = WOTGP_BUTTON_A;
  wotgp::Frame frame = processor.process(raw);
  EXPECT_TRUE(frame.pressed_buttons == WOTGP_BUTTON_A);
  EXPECT_TRUE(frame.released_buttons == 0);

  frame = processor.process(raw);
  EXPECT_TRUE(frame.pressed_buttons == 0);
  EXPECT_TRUE(frame.released_buttons == 0);

  raw.buttons = WOTGP_BUTTON_A | WOTGP_BUTTON_B;
  frame = processor.process(raw);
  EXPECT_TRUE(frame.pressed_buttons == WOTGP_BUTTON_B);
  EXPECT_TRUE(frame.released_buttons == 0);

  raw.buttons = WOTGP_BUTTON_B;
  frame = processor.process(raw);
  EXPECT_TRUE(frame.pressed_buttons == 0);
  EXPECT_TRUE(frame.released_buttons == WOTGP_BUTTON_A);

  raw.buttons = 0;
  frame = processor.process(raw);
  EXPECT_TRUE(frame.released_buttons == WOTGP_BUTTON_B);
}

void testDisconnectReleasesButtons() {
  wotgp::Processor processor;
  wotgp::RawState raw = connectedRaw();
  raw.buttons = WOTGP_BUTTON_A | WOTGP_BUTTON_DPAD_UP;
  raw.left_x = 32767;
  raw.right_y = 32767;
  processor.process(raw);

  wotgp::RawState disconnected = {};
  EXPECT_TRUE(disconnected.controller_index == -1);
  wotgp::Frame frame = processor.process(disconnected);
  EXPECT_TRUE(!frame.connected);
  EXPECT_TRUE(frame.buttons == 0);
  EXPECT_TRUE(frame.released_buttons ==
              (WOTGP_BUTTON_A | WOTGP_BUTTON_DPAD_UP));
  EXPECT_NEAR(frame.left_stick.x, 0.0f);
  EXPECT_NEAR(frame.right_stick.y, 0.0f);

  frame = processor.process(disconnected);
  EXPECT_TRUE(frame.released_buttons == 0);

  raw = connectedRaw();
  frame = processor.process(raw);
  EXPECT_TRUE(frame.pressed_buttons == 0);
  raw.buttons = WOTGP_BUTTON_A;
  frame = processor.process(raw);
  EXPECT_TRUE(frame.pressed_buttons == WOTGP_BUTTON_A);
}

void testUnknownButtonsAreMasked() {
  wotgp::Processor processor;
  wotgp::RawState raw = connectedRaw();
  raw.buttons = 0xFFFFu;
  const wotgp::Frame frame = processor.process(raw);
  EXPECT_TRUE(frame.buttons == WOTGP_ALL_BUTTONS);
}

void testProcessorConfigUpdate() {
  wotgp::Processor processor;
  wotgp::Config config = wotgp::defaultConfig();
  config.left_deadzone = 5.0f;
  config.invert_right_y = true;
  processor.setConfig(config);
  EXPECT_NEAR(processor.config().left_deadzone, 0.95f);
  EXPECT_TRUE(processor.config().invert_right_y);
}

void testCApi() {
  const WotgpConfig defaults = wotgp_default_config();
  EXPECT_NEAR(defaults.left_deadzone, 0.18f);

  WotgpProcessor* processor = wotgp_processor_create(NULL);
  EXPECT_TRUE(processor != NULL);
  if (processor == NULL) {
    return;
  }

  WotgpRawState raw = {};
  raw.connected = 1;
  raw.packet_number = 42;
  raw.buttons = WOTGP_BUTTON_A;
  raw.left_x = 32767;
  raw.right_trigger = 255;
  WotgpFrame frame = {};
  EXPECT_TRUE(wotgp_processor_process(processor, &raw, &frame) == 1);
  EXPECT_TRUE(frame.connected == 1);
  EXPECT_TRUE(frame.packet_number == 42);
  EXPECT_TRUE(frame.pressed_buttons == WOTGP_BUTTON_A);
  EXPECT_NEAR(frame.left_x, 1.0f);
  EXPECT_NEAR(frame.right_trigger, 1.0f);

  EXPECT_TRUE(wotgp_processor_process(processor, &raw, &frame) == 1);
  EXPECT_TRUE(frame.pressed_buttons == 0);
  EXPECT_TRUE(wotgp_processor_process(NULL, &raw, &frame) == 0);
  EXPECT_TRUE(wotgp_processor_process(processor, NULL, &frame) == 0);
  EXPECT_TRUE(wotgp_processor_process(processor, &raw, NULL) == 0);

  wotgp_processor_reset(processor);
  wotgp_processor_destroy(processor);
  wotgp_processor_reset(NULL);
  wotgp_processor_destroy(NULL);
}

void testCApiClampsRawValues() {
  WotgpProcessor* processor = wotgp_processor_create(NULL);
  EXPECT_TRUE(processor != NULL);
  if (processor == NULL) {
    return;
  }

  WotgpRawState raw = {};
  raw.connected = 1;
  raw.left_x = 100000;
  raw.right_x = -100000;
  raw.left_trigger = 999;
  WotgpFrame frame = {};
  EXPECT_TRUE(wotgp_processor_process(processor, &raw, &frame) == 1);
  EXPECT_NEAR(frame.left_x, 1.0f);
  EXPECT_NEAR(frame.right_x, -1.0f);
  EXPECT_NEAR(frame.left_trigger, 1.0f);
  wotgp_processor_destroy(processor);
}

struct TestCase {
  const char* name;
  void (*function)();
};

}  // namespace

int main() {
  const TestCase tests[] = {
      {"defaults and sanitizing", testDefaultsAndSanitizing},
      {"center and radial deadzone", testCenterAndRadialDeadzone},
      {"radial rescale and clamp", testRadialRescaleAndClamp},
      {"negative range and inversion", testNegativeRangeAndInversion},
      {"response curve", testResponseCurve},
      {"triggers", testTriggers},
      {"button edges", testButtonEdges},
      {"disconnect releases buttons", testDisconnectReleasesButtons},
      {"unknown buttons are masked", testUnknownButtonsAreMasked},
      {"processor config update", testProcessorConfigUpdate},
      {"C API", testCApi},
      {"C API clamps raw values", testCApiClampsRawValues},
  };

  for (const TestCase& test : tests) {
    const int failures_before = g_failures;
    test.function();
    std::cout << (g_failures == failures_before ? "[PASS] " : "[FAIL] ")
              << test.name << '\n';
  }

  if (g_failures != 0) {
    std::cerr << g_failures << " assertion(s) failed.\n";
    return 1;
  }
  std::cout << "All " << sizeof(tests) / sizeof(tests[0])
            << " tests passed.\n";
  return 0;
}
