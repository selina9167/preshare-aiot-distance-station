/*
 * 複製本檔為 arduino_secrets.h（已列入 .gitignore，不會上傳），再填入實際值。
 * 只有 config.h 的 ENABLE_MQTT 設為 1 時才需要。
 */
#ifndef PRESHARE_ARDUINO_SECRETS_H
#define PRESHARE_ARDUINO_SECRETS_H

#define SECRET_WIFI_SSID   "your-2.4GHz-ssid"
#define SECRET_WIFI_PASS   "your-wifi-password"

/* 公開測試 broker 任何人都能訂閱；只傳 lux 與狀態，不傳任何照片或個資。 */
#define SECRET_MQTT_HOST   "broker.emqx.io"
#define SECRET_MQTT_PORT   1883
#define SECRET_MQTT_TOPIC  "preshare12/light"   /* 建議改成組內自訂字串，避免與他人衝突 */
#define SECRET_MQTT_CLIENT "preshare12-amb82"

#endif
