/*
 * BH1750 Probe — H01 替代測試
 * 在 AMB82 MINI（AmebaPro2 SDK 4.0.9）上，i2c_scan 的「空傳輸」對所有位址都回傳 0，
 * 無法判斷裝置是否存在。這支程式改用「實際寫入 1 byte 指令＋讀 2 bytes」：
 *   - 0x23 / 0x5C：BH1750 可能的位址
 *   - 0x50：對照組（電路上應該沒有裝置）
 * 每 2 秒印一次。用手遮住感測器，raw 應明顯變小 → 代表真的讀到 BH1750。
 */
#include <Wire.h>

static void probe(uint8_t addr) {
  Wire.beginTransmission(addr);
  Wire.write((uint8_t)0x01);           // Power On
  uint8_t e1 = Wire.endTransmission();
  Wire.beginTransmission(addr);
  Wire.write((uint8_t)0x10);           // Continuous H-Resolution
  uint8_t e2 = Wire.endTransmission();
  delay(180);                          // 等第一次量測完成
  uint8_t n = Wire.requestFrom(addr, (uint8_t)2);
  int avail = Wire.available();
  int hi = avail > 0 ? Wire.read() : -1;
  int lo = avail > 1 ? Wire.read() : -1;
  while (Wire.available()) Wire.read();

  Serial.print("addr 0x");
  Serial.print(addr, HEX);
  Serial.print("  write_err=");
  Serial.print(e1);
  Serial.print("/");
  Serial.print(e2);
  Serial.print("  requestFrom=");
  Serial.print(n);
  Serial.print("  avail=");
  Serial.print(avail);
  if (hi >= 0 && lo >= 0) {
    unsigned int raw = ((unsigned int)hi << 8) | (unsigned int)lo;
    Serial.print("  raw=");
    Serial.print(raw);
    Serial.print("  lux=");
    Serial.print(raw / 1.2);
  }
  Serial.println();
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  delay(300);
  Serial.println("# BH1750 probe: compare 0x23 / 0x5C with empty address 0x50");
}

void loop() {
  probe(0x23);
  probe(0x5C);
  probe(0x50);
  Serial.println("---");
  delay(2000);
}
