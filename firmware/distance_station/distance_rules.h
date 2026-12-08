/*
 * distance_rules.h — 拍攝距離狀態規則（純 C，無 Arduino 相依）
 *
 * NEAR : cm <  DIST_NEAR_BELOW_CM   人臉離鏡頭太近（臉部超出畫面、變形）
 * OK   : 介於兩者之間（含端點）      適合拍攝
 * FAR  : cm >  DIST_FAR_ABOVE_CM    太遠（臉太小，偵測與妝容轉移效果差）
 * ERROR: 量不到回波／訊號異常，不輸出距離、不沿用舊值
 *
 * 門檻為暫定值，未經影像品質實驗校準。去抖動與 light_rules.h 相同：連續 3 筆才換狀態。
 */
#ifndef PRESHARE_DISTANCE_RULES_H
#define PRESHARE_DISTANCE_RULES_H

#ifdef __cplusplus
extern "C" {
#endif

#define DIST_NEAR_BELOW_CM   30.0f
#define DIST_FAR_ABOVE_CM    100.0f
#define DIST_DEBOUNCE_COUNT  3

/* HC-SR04：距離(cm) = 回波高電位時間(us) / 58（聲速約 343 m/s，來回） */
#define HCSR04_US_PER_CM     58.0f
#define HCSR04_MAX_CM        400.0f

typedef enum { DIST_NEAR = 0, DIST_OK = 1, DIST_FAR = 2, DIST_ERROR = 3 } DistState;

static inline const char *dist_state_name(DistState s) {
  switch (s) {
    case DIST_NEAR: return "NEAR";
    case DIST_OK:   return "OK";
    case DIST_FAR:  return "FAR";
    default:        return "ERROR";
  }
}

static inline float hcsr04_us_to_cm(unsigned long us) { return (float)us / HCSR04_US_PER_CM; }

static inline DistState dist_classify(float cm) {
  if (cm < DIST_NEAR_BELOW_CM) return DIST_NEAR;
  if (cm > DIST_FAR_ABOVE_CM) return DIST_FAR;
  return DIST_OK;
}

typedef struct { DistState stable, candidate; int count, initialized; } DistDebouncer;

static inline void dist_debouncer_init(DistDebouncer *d) {
  d->stable = d->candidate = DIST_ERROR; d->count = 0; d->initialized = 0;
}

static inline DistState dist_debouncer_update(DistDebouncer *d, float cm) {
  DistState now = dist_classify(cm);
  if (!d->initialized || d->stable == DIST_ERROR) {
    d->stable = d->candidate = now; d->count = 0; d->initialized = 1; return now;
  }
  if (now == d->stable) { d->candidate = now; d->count = 0; return d->stable; }
  if (now == d->candidate) d->count++; else { d->candidate = now; d->count = 1; }
  if (d->count >= DIST_DEBOUNCE_COUNT) { d->stable = now; d->count = 0; }
  return d->stable;
}

static inline DistState dist_debouncer_error(DistDebouncer *d) {
  d->stable = d->candidate = DIST_ERROR; d->count = 0; d->initialized = 1; return DIST_ERROR;
}

#ifdef __cplusplus
}
#endif
#endif
