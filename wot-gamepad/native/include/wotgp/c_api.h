#ifndef WOTGP_C_API_H_
#define WOTGP_C_API_H_

#include <stdint.h>

#include "wotgp/buttons.h"

#if defined(_WIN32) && defined(WOTGP_BUILD_DLL)
#define WOTGP_API __declspec(dllexport)
#elif defined(_WIN32) && defined(WOTGP_USE_DLL)
#define WOTGP_API __declspec(dllimport)
#else
#define WOTGP_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Stable C boundary for a future client bridge.
 *
 * All fields are 32-bit to avoid compiler-specific structure padding. This
 * header does not load a DLL into a game and does not emulate input devices.
 */
typedef struct WotgpConfig {
  float left_deadzone;
  float right_deadzone;
  float trigger_deadzone;
  float response_curve;
  int32_t invert_left_y;
  int32_t invert_right_y;
} WotgpConfig;

typedef struct WotgpRawState {
  int32_t connected;
  uint32_t packet_number;
  uint32_t buttons;
  int32_t left_x;
  int32_t left_y;
  int32_t right_x;
  int32_t right_y;
  uint32_t left_trigger;
  uint32_t right_trigger;
} WotgpRawState;

typedef struct WotgpFrame {
  int32_t connected;
  uint32_t packet_number;
  uint32_t buttons;
  uint32_t pressed_buttons;
  uint32_t released_buttons;
  float left_x;
  float left_y;
  float right_x;
  float right_y;
  float left_trigger;
  float right_trigger;
} WotgpFrame;

typedef struct WotgpProcessor WotgpProcessor;

WOTGP_API WotgpConfig wotgp_default_config(void);

/* A null config selects defaults. Returns null on allocation failure. */
WOTGP_API WotgpProcessor* wotgp_processor_create(const WotgpConfig* config);
WOTGP_API void wotgp_processor_destroy(WotgpProcessor* processor);
WOTGP_API void wotgp_processor_reset(WotgpProcessor* processor);

/* Returns 1 on success and 0 when any required argument is null. */
WOTGP_API int wotgp_processor_process(WotgpProcessor* processor,
                                      const WotgpRawState* raw,
                                      WotgpFrame* out_frame);

#ifdef __cplusplus
}  /* extern "C" */
#endif

#endif  /* WOTGP_C_API_H_ */
