/*
 * PreShare 拍攝距離感測站 — AMB82 MINI (Ameba Pro Mini) + HC-SR04 超音波測距
 * 物聯網概論與應用 AIoT 期末實作 第十二組
 *
 * 介面：GPIO 數位輸出（Trig 10 µs 脈衝）＋ GPIO 數位輸入（Echo 脈衝寬度）
 * 每 READ_INTERVAL_MS 量 3 次取中位數，判定 NEAR / OK / FAR / ERROR。
 * 提示：板上綠燈 = OK；板上藍燈恆亮 = 太近或太遠；藍燈閃爍 = 量測錯誤。
 * Serial（115200）每筆一行 JSON，狀態改變時另印 # 開頭提示。
 *
 * Serial 指令（行尾 Newline）：
 *   inject <cm>  軟體注入距離（只用於邊界測試，標記 src=inject）
 *   inject off   回到感測器
 *   status       顯示設定
 *
 * 接線（同 1126 課堂範例）：VCC→VDD33、GND→GND、Trig→GPIO 2、Echo→GPIO 1。
 * ⚠ 電壓：AMB82 MINI GPIO 為 3.3 V。HC-SR04 接 3.3V 供電時 Echo 可直接接。
 *   若改接 5V 供電，Echo 必須經分壓（例如 1 kΩ 串聯、2 kΩ 接地）再進 GPIO。
 */

/* ===== 設定 ===== */
#define PIN_TRIG          2      /* 數位輸出 → HC-SR04 Trig（與 1126 課堂範例相同，實測可用） */
#define PIN_ECHO          1      /* 數位輸入 ← HC-SR04 Echo（3.3V 供電時直接接） */
#define READ_INTERVAL_MS  500
#define SAMPLES           3
#define SAMPLE_GAP_MS     60     /* 兩次量測間隔，避免前一次的回音干擾 */
#define ECHO_PULSE_TIMEOUT_US 60000UL   /* 前方沒東西時 HC-SR04 仍會給約 38 ms 的長脈衝；完全沒脈衝才算故障 */
#define ERROR_BLINK_MS    250
#define SERIAL_BAUD       115200

/* 板上 LED：AMB82 MINI 有 LED_G（綠）與 LED_B（藍）；若 SDK 沒定義則用 LED_BUILTIN */
#ifdef LED_G
#define PIN_LED_OK   LED_G
#else
#define PIN_LED_OK   LED_BUILTIN
#endif
#ifdef LED_B
#define PIN_LED_WARN LED_B
#else
#define PIN_LED_WARN LED_BUILTIN
#endif

#include "distance_rules.h"

DistDebouncer deb;
unsigned long lastReadMs = 0, seq = 0;
DistState lastPrinted = DIST_ERROR;
bool printedAny = false;
bool injectOn = false;
float injectCm = 0;
char cmdBuf[32];
uint8_t cmdLen = 0;

/* 量一次：成功回傳 true 與 cm；失敗時 err 為原因 */
static bool pingOnce(float *cm, const char **err) {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(4);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  /* 與課堂範例相同使用 pulseIn；逾時回傳 0 代表沒有回波 */
  unsigned long width = pulseIn(PIN_ECHO, HIGH, ECHO_PULSE_TIMEOUT_US);
  if (width == 0) { *err = "no_echo"; return false; }
  float d = hcsr04_us_to_cm(width);
  if (d < 2.0f) { *err = "out_of_range"; return false; }
  /* 超過量程（前方 4 m 內沒有東西）：感測器正常，只是太遠 → 以 400 cm 計，判為 FAR */
  if (d > HCSR04_MAX_CM) d = HCSR04_MAX_CM;
  *cm = d;
  return true;
}

/* 量 SAMPLES 次取中位數；有效次數不足一半視為錯誤 */
static bool measure(float *cm, const char **err) {
  float v[SAMPLES];
  int n = 0;
  const char *lastErr = "no_sample";
  for (int i = 0; i < SAMPLES; i++) {
    float d; const char *e = "";
    if (pingOnce(&d, &e)) v[n++] = d; else lastErr = e;
    if (i < SAMPLES - 1) delay(SAMPLE_GAP_MS);
  }
  if (n * 2 < SAMPLES + 1) { *err = lastErr; return false; }
  for (int i = 1; i < n; i++) {           /* 插入排序 */
    float x = v[i]; int j = i - 1;
    while (j >= 0 && v[j] > x) { v[j + 1] = v[j]; j--; }
    v[j + 1] = x;
  }
  *cm = v[n / 2];
  return true;
}

static void updateLeds(DistState st, unsigned long now) {
  if (st == DIST_OK) {
    digitalWrite(PIN_LED_OK, HIGH); digitalWrite(PIN_LED_WARN, LOW);
  } else if (st == DIST_NEAR || st == DIST_FAR) {
    digitalWrite(PIN_LED_OK, LOW); digitalWrite(PIN_LED_WARN, HIGH);
  } else {
    digitalWrite(PIN_LED_OK, LOW);
    digitalWrite(PIN_LED_WARN, ((now / ERROR_BLINK_MS) % 2) ? HIGH : LOW);
  }
}

static void fmt1(char *out, size_t cap, float x) {
  long t = (long)(x * 10.0f + 0.5f);
  snprintf(out, cap, "%ld.%ld", t / 10, t % 10);
}

static void emit(DistState st, bool valid, float cm, const char *src, const char *err) {
  char line[128], s[16];
  if (valid) {
    fmt1(s, sizeof(s), cm);
    snprintf(line, sizeof(line), "{\"seq\":%lu,\"up\":%lu,\"cm\":%s,\"st\":\"%s\",\"src\":\"%s\"}",
             seq, millis(), s, dist_state_name(st), src);
  } else {
    snprintf(line, sizeof(line), "{\"seq\":%lu,\"up\":%lu,\"cm\":null,\"st\":\"ERROR\",\"err\":\"%s\",\"src\":\"%s\"}",
             seq, millis(), err, src);
  }
  Serial.println(line);
  if (!printedAny || st != lastPrinted) {
    Serial.print("# state ");
    Serial.print(printedAny ? dist_state_name(lastPrinted) : "START");
    Serial.print(" -> ");
    Serial.print(dist_state_name(st));
    if (st == DIST_OK)        Serial.println(" : distance OK, ready to shoot (green LED)");
    else if (st == DIST_NEAR) Serial.println(" : too close (< 30 cm), step back (blue LED)");
    else if (st == DIST_FAR)  Serial.println(" : too far (> 100 cm), move closer (blue LED)");
    else                      Serial.println(" : no valid echo, check VCC/GND/Trig/Echo (blue LED blinking)");
    lastPrinted = st;
    printedAny = true;
  }
}

static void handleCommand(char *cmd) {
  if (strncmp(cmd, "inject ", 7) == 0) {
    if (strcmp(cmd + 7, "off") == 0) {
      injectOn = false;
      Serial.println("# inject off: back to sensor readings");
    } else {
      injectOn = true;
      injectCm = atof(cmd + 7);
      Serial.println("# inject on (software value, NOT a physical measurement)");
    }
    dist_debouncer_init(&deb);
  } else if (strcmp(cmd, "status") == 0) {
    Serial.print("# config trig=");  Serial.print(PIN_TRIG);
    Serial.print(" echo=");          Serial.print(PIN_ECHO);
    Serial.print(" near<");          Serial.print((int)DIST_NEAR_BELOW_CM);
    Serial.print(" far>");           Serial.print((int)DIST_FAR_ABOVE_CM);
    Serial.print(" samples=");       Serial.print(SAMPLES);
    Serial.print(" inject=");        Serial.println(injectOn ? "on" : "off");
  } else if (cmd[0]) {
    Serial.println("# commands: inject <cm> | inject off | status");
  }
}

static void pollSerial() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') { cmdBuf[cmdLen] = 0; handleCommand(cmdBuf); cmdLen = 0; }
    else if (cmdLen < sizeof(cmdBuf) - 1) cmdBuf[cmdLen++] = c;
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  pinMode(PIN_TRIG, OUTPUT);
  digitalWrite(PIN_TRIG, LOW);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_LED_OK, OUTPUT);
  pinMode(PIN_LED_WARN, OUTPUT);
  dist_debouncer_init(&deb);
  delay(200);
  Serial.println("# PreShare distance station (AMB82 MINI + HC-SR04)");
  handleCommand((char *)"status");
}

void loop() {
  unsigned long now = millis();
  pollSerial();
  if (now - lastReadMs >= READ_INTERVAL_MS) {
    lastReadMs = now;
    seq++;
    if (injectOn) {
      emit(dist_debouncer_update(&deb, injectCm), true, injectCm, "inject", "");
    } else {
      float cm = 0; const char *err = "";
      if (measure(&cm, &err)) emit(dist_debouncer_update(&deb, cm), true, cm, "sensor", "");
      else                    emit(dist_debouncer_error(&deb), false, 0, "sensor", err);
    }
  }
  updateLeds(deb.stable, millis());
}
