/* 印出 C 版規則對一串輸入的判定，供 Python 測試比對兩邊一致。
 * 輸入（stdin）：每行一個 lux 值，或 "E" 代表讀取錯誤。
 * 輸出：每行「單筆判定 去抖動後狀態」。 */
#include <stdio.h>
#include <stdlib.h>
#include "../../firmware/light_station/light_rules.h"

int main(void) {
  LightDebouncer d;
  char line[64];
  light_debouncer_init(&d);
  while (fgets(line, sizeof line, stdin)) {
    if (line[0] == 'E') {
      printf("ERROR %s\n", light_state_name(light_debouncer_error(&d)));
    } else {
      float lux = (float)atof(line);
      printf("%s %s\n", light_state_name(light_classify(lux)), light_state_name(light_debouncer_update(&d, lux)));
    }
  }
  return 0;
}
