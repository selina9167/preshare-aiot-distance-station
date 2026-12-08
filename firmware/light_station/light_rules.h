/*
 * light_rules.h — 照度狀態規則（純 C，無 Arduino 相依）
 *
 * 同一份檔案同時給 Ameba 韌體和主機端測試編譯（tests/c/light_rules_check.c），
 * Python 端 station/light_rules.py 以相同常數實作，並由單元測試比對兩邊輸出。
 *
 * 規則（Part 1 報告暫定門檻，未經影像品質實驗校準）：
 *   DARK   : lux < 200
 *   OK     : 200 <= lux <= 2000   （兩端點都算 OK，對應測試 H06）
 *   BRIGHT : lux > 2000
 *   ERROR  : 讀不到有效數值；不輸出 lux、不沿用舊值
 *
 * 為避免在門檻附近閃爍，狀態改變需要連續 LIGHT_DEBOUNCE_COUNT 筆相同判定；
 * 門檻本身不偏移（不用遲滯帶），所以 200 / 2000 仍判為 OK。
 * ERROR 立即生效；從 ERROR 恢復後第一筆有效讀值立即生效（H07）。
 */
#ifndef PRESHARE_LIGHT_RULES_H
#define PRESHARE_LIGHT_RULES_H

#ifdef __cplusplus
extern "C" {
#endif

#define LIGHT_DARK_BELOW_LUX    200.0f
#define LIGHT_BRIGHT_ABOVE_LUX  2000.0f
#define LIGHT_DEBOUNCE_COUNT    3

/* BH1750 H-Resolution mode：lux = raw / 1.2（Datasheet 典型值） */
#define BH1750_LUX_PER_COUNT_DIV 1.2f

typedef enum {
  LIGHT_DARK = 0,
  LIGHT_OK = 1,
  LIGHT_BRIGHT = 2,
  LIGHT_ERROR = 3
} LightState;

static inline const char *light_state_name(LightState s) {
  switch (s) {
    case LIGHT_DARK:   return "DARK";
    case LIGHT_OK:     return "OK";
    case LIGHT_BRIGHT: return "BRIGHT";
    default:           return "ERROR";
  }
}

static inline float bh1750_raw_to_lux(unsigned int raw) {
  return (float)raw / BH1750_LUX_PER_COUNT_DIV;
}

/* 單筆判定，不含去抖動 */
static inline LightState light_classify(float lux) {
  if (lux < LIGHT_DARK_BELOW_LUX) return LIGHT_DARK;
  if (lux > LIGHT_BRIGHT_ABOVE_LUX) return LIGHT_BRIGHT;
  return LIGHT_OK;
}

typedef struct {
  LightState stable;     /* 對外顯示的狀態 */
  LightState candidate;  /* 正在累計的新狀態 */
  int count;             /* candidate 已連續出現次數 */
  int initialized;       /* 0 = 尚未有任何讀值 */
} LightDebouncer;

static inline void light_debouncer_init(LightDebouncer *d) {
  d->stable = LIGHT_ERROR;
  d->candidate = LIGHT_ERROR;
  d->count = 0;
  d->initialized = 0;
}

/* 有效讀值：回傳更新後的穩定狀態 */
static inline LightState light_debouncer_update(LightDebouncer *d, float lux) {
  LightState now = light_classify(lux);
  if (!d->initialized || d->stable == LIGHT_ERROR) {
    /* 開機第一筆或錯誤恢復後第一筆：立即採用 */
    d->stable = now;
    d->candidate = now;
    d->count = 0;
    d->initialized = 1;
    return d->stable;
  }
  if (now == d->stable) {
    d->candidate = now;
    d->count = 0;
    return d->stable;
  }
  if (now == d->candidate) {
    d->count++;
  } else {
    d->candidate = now;
    d->count = 1;
  }
  if (d->count >= LIGHT_DEBOUNCE_COUNT) {
    d->stable = now;
    d->count = 0;
  }
  return d->stable;
}

/* 讀取失敗：立即進入 ERROR */
static inline LightState light_debouncer_error(LightDebouncer *d) {
  d->stable = LIGHT_ERROR;
  d->candidate = LIGHT_ERROR;
  d->count = 0;
  d->initialized = 1;
  return d->stable;
}

#ifdef __cplusplus
}
#endif

#endif /* PRESHARE_LIGHT_RULES_H */
