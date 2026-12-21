#pragma once

#if defined(__EMSCRIPTEN__)
#include <emscripten/emscripten.h>
#define WASM_EXPORT EMSCRIPTEN_KEEPALIVE
#else
#define WASM_EXPORT
#endif

extern "C" {
WASM_EXPORT const char *wasm_init_session(const char *config_json, const char *algo_str, int seed);
WASM_EXPORT const char *wasm_step_session(int iterations, int compute_exploitability);
WASM_EXPORT const char *wasm_export_strategy();
WASM_EXPORT void wasm_free_session();
}
