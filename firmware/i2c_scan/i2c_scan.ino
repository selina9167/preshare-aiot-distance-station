/*
 * I2C Scan — 測試 H01：確認 BH1750 位址（預期 0x23；ADDR 接高為 0x5C）
 * AMB82 MINI 預設 Wire：Pin12 (PE4) SDA、Pin13 (PE3) SCL
 * 每 5 秒掃描一次，方便邊插拔邊觀察。也可改用 Ameba 官方 I2C Scan 範例。
 *
 * 注意（2026-12-08 實測，AMB82 MINI + AmebaPro2 SDK 4.0.9，未接任何裝置）：
 *   空傳輸對每個位址都回傳 0，本程式會顯示「全部位址都找到」，不能用來判斷。
 *   請改用 ../bh1750_probe/，以「帶資料寫入」的錯誤碼判斷裝置是否存在。
 */
#include <Wire.h>

void setup() {
  Serial.begin(115200);
  Wire.begin();
  delay(200);
  Serial.println("# I2C scan start (expect BH1750 at 0x23)");
}

void loop() {
  int found = 0;
  for (uint8_t addr = 0x08; addr < 0x78; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.print("found 0x");
      if (addr < 16) Serial.print("0");
      Serial.print(addr, HEX);
      if (addr == 0x23 || addr == 0x5C) Serial.print("  <- BH1750");
      Serial.println();
      found++;
    }
  }
  if (found == 0) {
    Serial.println("no device found: check 3V3/GND, SDA=Pin12, SCL=Pin13; add 4.7k pull-ups to 3V3 if module has none");
  }
  Serial.println("---");
  delay(5000);
}
