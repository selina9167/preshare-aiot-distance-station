/*
 * PreShare 拍攝光線感測站 — AMB82 MINI (Ameba Pro Mini) + BH1750
 * 物聯網概論與應用 AIoT 期末實作 第十二組
 *
 * 功能
 *  - 每 READ_INTERVAL_MS 讀一次 BH1750（不依賴第三方函式庫，直接下 I2C 指令）
 *  - DARK / OK / BRIGHT / ERROR 判定（規則見 light_rules.h）
 *  - 綠燈 = OK；紅燈恆亮 = DARK 或 BRIGHT；紅燈閃爍 = ERROR
 *  - Serial 每筆輸出一行 JSON，狀態改變時另輸出一行以 # 開頭的提示文字
 *  - 通訊失敗時輸出 ERROR、lux 為 null，不沿用舊值；之後每個週期自動重新初始化（H05 / H07）
 *  - Serial 指令（Serial Monitor 行尾選 Newline）：
 *      inject <lux>  以軟體注入照度（只用於 H06 邊界測試，輸出標記 src=inject）
 *      inject off    回到感測器讀值
 *      status        顯示目前設定
 *  - 加分：config.h 的 ENABLE_MQTT 設 1 時，同一行 JSON 也發布到 MQTT
 *
 * 狀態：程式已撰寫，尚未上板驗證。實測結果請記錄於 hardware/test-results-template.csv。
 */
#include <Wire.h>
#include "config.h"
#include "light_rules.h"

#if ENABLE_MQTT
#include <WiFi.h>
#include <PubSubClient.h>
#include "arduino_secrets.h"
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
unsigned long lastNetAttemptMs = 0;
const unsigned long NET_RETRY_MS = 5000;
#endif

/* BH1750 指令 */
const uint8_t BH_POWER_ON = 0x01;
const uint8_t BH_RESET = 0x07;
const uint8_t BH_CONT_HRES = 0x10;

LightDebouncer deb;
bool sensorReady = false;
unsigned long sensorReadyAtMs = 0;  /* 初始化後需等待第一次量測完成 */
unsigned long lastReadMs = 0;
unsigned long seq = 0;
LightState lastPrintedState = LIGHT_ERROR;
bool printedAnyState = false;

bool injectOn = false;
float injectLux = 0;

char cmdBuf[32];
uint8_t cmdLen = 0;

/* ---------- BH1750 ---------- */

static bool bhCommand(uint8_t cmd) {
  Wire.beginTransmission(BH1750_ADDR);
  Wire.write(cmd);
  return Wire.endTransmission() == 0;
}

static bool bhInit() {
  if (!bhCommand(BH_POWER_ON)) return false;
  if (!bhCommand(BH_RESET)) return false;
  if (!bhCommand(BH_CONT_HRES)) return false;
  return true;
}

/* 成功回傳 true 並寫入 raw；失敗時 err 指向原因字串 */
static bool bhRead(unsigned int *raw, const char **err) {
  /* 先確認裝置仍會 ACK。
     AMB82 MINI 實測（AmebaPro2 SDK 4.0.9）：不帶資料的空傳輸對任何位址都回傳 0，
     沒有裝置時 requestFrom 仍回報讀到 2 bytes（內容為 0）。
     只有「帶資料的寫入」會在沒有裝置時回傳非 0（實測 255），
     所以這裡重送連續量測指令（0x10）當作存在檢查，否則拔線會被誤判成 0 lx。 */
  if (!bhCommand(BH_CONT_HRES)) {
    *err = "i2c_nack";
    return false;
  }
  uint8_t n = Wire.requestFrom((uint8_t)BH1750_ADDR, (uint8_t)2);
  if (n < 2 || Wire.available() < 2) {
    while (Wire.available()) Wire.read();
    *err = "i2c_short_read";
    return false;
  }
  uint8_t hi = Wire.read();
  uint8_t lo = Wire.read();
  unsigned int v = ((unsigned int)hi << 8) | lo;
  /* SDA 浮接時常讀到全 1；真實 65535 counts 約 54,600 lx（直射陽光），
     與其誤報成 BRIGHT，不如當成可疑讀值，讓使用者檢查接線。 */
  if (v == 0xFFFF) {
    *err = "suspect_bus_float";
    return false;
  }
  *raw = v;
  return true;
}

/* ---------- LED ---------- */

static void updateLeds(LightState st, unsigned long now) {
  switch (st) {
    case LIGHT_OK:
      digitalWrite(PIN_LED_GREEN, HIGH);
      digitalWrite(PIN_LED_RED, LOW);
      break;
    case LIGHT_DARK:
    case LIGHT_BRIGHT:
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, HIGH);
      break;
    default: /* ERROR：紅燈閃爍 */
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, ((now / ERROR_BLINK_MS) % 2) ? HIGH : LOW);
      break;
  }
}

/* ---------- 輸出 ---------- */

/* 不依賴 printf 的 %f（部分 SDK 不支援），手動格式化到小數一位 */
static void fmtLux(char *out, size_t cap, float lux) {
  long tenths = (long)(lux * 10.0f + 0.5f);
  snprintf(out, cap, "%ld.%ld", tenths / 10, tenths % 10);
}

static void emitReading(LightState st, bool valid, unsigned int raw, float lux,
                        const char *src, const char *err) {
  char line[128];
  char luxStr[16];
  if (valid && strcmp(src, "inject") == 0) {
    fmtLux(luxStr, sizeof(luxStr), lux);
    snprintf(line, sizeof(line),
             "{\"seq\":%lu,\"up\":%lu,\"raw\":null,\"lux\":%s,\"st\":\"%s\",\"src\":\"inject\"}",
             seq, millis(), luxStr, light_state_name(st));
  } else if (valid) {
    fmtLux(luxStr, sizeof(luxStr), lux);
    snprintf(line, sizeof(line),
             "{\"seq\":%lu,\"up\":%lu,\"raw\":%u,\"lux\":%s,\"st\":\"%s\",\"src\":\"sensor\"}",
             seq, millis(), raw, luxStr, light_state_name(st));
  } else {
    snprintf(line, sizeof(line),
             "{\"seq\":%lu,\"up\":%lu,\"raw\":null,\"lux\":null,\"st\":\"ERROR\",\"err\":\"%s\",\"src\":\"%s\"}",
             seq, millis(), err, src);
  }
  Serial.println(line);

#if ENABLE_MQTT
  if (mqtt.connected()) {
    mqtt.publish(SECRET_MQTT_TOPIC, line);
  }
#endif

  if (!printedAnyState || st != lastPrintedState) {
    Serial.print("# state ");
    Serial.print(printedAnyState ? light_state_name(lastPrintedState) : "START");
    Serial.print(" -> ");
    Serial.print(light_state_name(st));
    switch (st) {
      case LIGHT_OK:     Serial.println(" : light OK, ready to shoot (green LED)"); break;
      case LIGHT_DARK:   Serial.println(" : too dark (< 200 lx), add light (red LED)"); break;
      case LIGHT_BRIGHT: Serial.println(" : too bright (> 2000 lx), move away from direct light (red LED)"); break;
      default:           Serial.println(" : sensor read failed, check SDA/SCL/3V3/GND (red LED blinking)"); break;
    }
    lastPrintedState = st;
    printedAnyState = true;
  }
}

/* ---------- Serial 指令 ---------- */

static void printStatus() {
  Serial.print("# config addr=0x");
  Serial.print(BH1750_ADDR, HEX);
  Serial.print(" dark<");
  Serial.print((int)LIGHT_DARK_BELOW_LUX);
  Serial.print(" bright>");
  Serial.print((int)LIGHT_BRIGHT_ABOVE_LUX);
  Serial.print(" debounce=");
  Serial.print(LIGHT_DEBOUNCE_COUNT);
  Serial.print(" interval_ms=");
  Serial.print(READ_INTERVAL_MS);
  Serial.print(" mqtt=");
  Serial.print(ENABLE_MQTT);
  Serial.print(" inject=");
  Serial.println(injectOn ? "on" : "off");
}

static void handleCommand(char *cmd) {
  if (strncmp(cmd, "inject ", 7) == 0) {
    const char *arg = cmd + 7;
    if (strcmp(arg, "off") == 0) {
      injectOn = false;
      light_debouncer_init(&deb);
      Serial.println("# inject off: back to sensor readings");
    } else {
      injectOn = true;
      injectLux = atof(arg);
      light_debouncer_init(&deb); /* 注入值立即生效，方便測邊界 */
      Serial.println("# inject on (software value, NOT a physical measurement)");
    }
  } else if (strcmp(cmd, "status") == 0) {
    printStatus();
  } else if (cmd[0] != 0) {
    Serial.println("# commands: inject <lux> | inject off | status");
  }
}

static void pollSerial() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      cmdBuf[cmdLen] = 0;
      handleCommand(cmdBuf);
      cmdLen = 0;
    } else if (cmdLen < sizeof(cmdBuf) - 1) {
      cmdBuf[cmdLen++] = c;
    }
  }
}

/* ---------- MQTT（加分） ---------- */

#if ENABLE_MQTT
static void serviceNetwork(unsigned long now) {
  if (mqtt.connected()) {
    mqtt.loop();
    return;
  }
  /* 非阻塞重試：網路斷線時感測與 LED 照常運作 */
  if (now - lastNetAttemptMs < NET_RETRY_MS && lastNetAttemptMs != 0) return;
  lastNetAttemptMs = now;
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("# wifi connecting...");
    char ssid[] = SECRET_WIFI_SSID;
    char pass[] = SECRET_WIFI_PASS;
    WiFi.begin(ssid, pass);
    if (WiFi.status() != WL_CONNECTED) {
      Serial.println("# wifi not connected, retry later");
      return;
    }
    Serial.println("# wifi connected");
  }
  if (mqtt.connect(SECRET_MQTT_CLIENT)) {
    Serial.print("# mqtt connected, topic=");
    Serial.println(SECRET_MQTT_TOPIC);
  } else {
    Serial.print("# mqtt connect failed, rc=");
    Serial.println(mqtt.state());
  }
}
#endif

/* ---------- 主程式 ---------- */

void setup() {
  Serial.begin(SERIAL_BAUD);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  digitalWrite(PIN_LED_GREEN, LOW);
  digitalWrite(PIN_LED_RED, LOW);

  Wire.begin();
  light_debouncer_init(&deb);

  delay(200);
  Serial.println("# PreShare light station (AMB82 MINI + BH1750)");
  printStatus();

#if ENABLE_MQTT
  mqtt.setServer(SECRET_MQTT_HOST, SECRET_MQTT_PORT);
#endif
}

void loop() {
  unsigned long now = millis();
  pollSerial();

#if ENABLE_MQTT
  serviceNetwork(now);
#endif

  if (now - lastReadMs >= READ_INTERVAL_MS) {
    lastReadMs = now;
    seq++;

    if (injectOn) {
      LightState st = light_debouncer_update(&deb, injectLux);
      emitReading(st, true, 0, injectLux, "inject", "");
    } else {
      if (!sensorReady) {
        if (bhInit()) {
          sensorReady = true;
          sensorReadyAtMs = now;
          Serial.println("# BH1750 initialized");
        }
      }
      if (!sensorReady) {
        LightState st = light_debouncer_error(&deb);
        emitReading(st, false, 0, 0, "sensor", "init_failed");
      } else if (now - sensorReadyAtMs < BH1750_MEAS_WAIT_MS) {
        /* 剛初始化，第一次量測尚未完成；下個週期再讀 */
        seq--;
      } else {
        unsigned int raw = 0;
        const char *err = "";
        if (bhRead(&raw, &err)) {
          float lux = bh1750_raw_to_lux(raw);
          LightState st = light_debouncer_update(&deb, lux);
          emitReading(st, true, raw, lux, "sensor", "");
        } else {
          sensorReady = false; /* 下個週期重新初始化 */
          LightState st = light_debouncer_error(&deb);
          emitReading(st, false, 0, 0, "sensor", err);
        }
      }
    }
  }

  updateLeds(deb.stable, now);
}
