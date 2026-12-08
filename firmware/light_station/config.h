/*
 * config.h — 腳位與功能開關
 * 接腳依 Part 1 預計接線；實作前以手上 AMB82 MINI 的官方 Pinout 與絲印再確認。
 */
#ifndef PRESHARE_CONFIG_H
#define PRESHARE_CONFIG_H

/* I2C：AMB82 MINI 預設 Wire 使用 Pin12 (PE4) = SDA、Pin13 (PE3) = SCL，
   程式只呼叫 Wire.begin()，不另外指定腳位。 */
#define BH1750_ADDR        0x23   /* ADDR 接低或空接；ADDR 接高時改 0x5C */

/* LED（各串 220 Ω 到 LED 正極，負極接 GND） */
#define PIN_LED_GREEN      8
#define PIN_LED_RED        9

/* 讀取週期（ms）；BH1750 H-Res 單次量測最長約 180 ms，週期不可小於此值 */
#define READ_INTERVAL_MS   1000
#define BH1750_MEAS_WAIT_MS 180

/* ERROR 時紅燈閃爍，與 DARK/BRIGHT 的紅燈恆亮區分 */
#define ERROR_BLINK_MS     250

/* Serial 速率 */
#define SERIAL_BAUD        115200

/* ===== 加分：MQTT =====
   0 = 只用 Serial + LED（Part 2 基本要求）
   1 = 另外透過 Wi-Fi 發布到 MQTT；需複製 arduino_secrets.example.h 為 arduino_secrets.h 並填寫 */
#define ENABLE_MQTT        0

#endif /* PRESHARE_CONFIG_H */
