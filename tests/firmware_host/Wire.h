// 假 Wire + 假 BH1750：可設定「接線正常／SDA 拔除／匯流排浮接」與目前照度。
#pragma once
#include "Arduino.h"

struct FakeBH1750 {
  bool connected = true;   // false = 拔掉 SDA，所有傳輸 NACK
  bool floating = false;   // true = ACK 但讀到 0xFFFF
  bool powered = false;
  bool measuring = false;
  float lux = 500.0f;
};
extern FakeBH1750 g_bh;

class FakeWire {
  uint8_t addr_ = 0, buf_[2] = {0, 0}, n_ = 0, pos_ = 0, cmd_ = 0;
  bool hasCmd_ = false;
 public:
  void begin() {}
  void beginTransmission(uint8_t a) { addr_ = a; hasCmd_ = false; }
  void write(uint8_t c) { cmd_ = c; hasCmd_ = true; }
  // 依 AMB82 MINI（AmebaPro2 SDK 4.0.9）實測行為模擬：
  //  - 不帶資料的空傳輸：任何位址都回傳 0
  //  - 帶資料的寫入：沒有裝置時回傳 255
  //  - requestFrom：沒有裝置也回報 2 bytes，內容為 0
  uint8_t endTransmission() {
    if (!hasCmd_) return 0;
    if (addr_ != 0x23 || !g_bh.connected) return 255;
    if (hasCmd_) {
      if (cmd_ == 0x01) g_bh.powered = true;
      if (cmd_ == 0x10 && g_bh.powered) g_bh.measuring = true;
    }
    return 0;
  }
  uint8_t requestFrom(uint8_t a, uint8_t n) {
    n_ = pos_ = 0;
    if (a != 0x23 || !g_bh.connected) {
      buf_[0] = buf_[1] = 0;
      n_ = n < 2 ? n : 2;
      return n_;
    }
    unsigned v = g_bh.floating ? 0xFFFF : (g_bh.measuring ? (unsigned)(g_bh.lux * 1.2f + 0.5f) : 0);
    if (v > 0xFFFF) v = 0xFFFF;
    buf_[0] = v >> 8; buf_[1] = v & 0xFF;
    n_ = n < 2 ? n : 2;
    return n_;
  }
  int available() { return n_ - pos_; }
  int read() { return pos_ < n_ ? buf_[pos_++] : -1; }
};
extern FakeWire Wire;
