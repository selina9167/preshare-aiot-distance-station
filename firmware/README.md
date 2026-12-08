# 韌體：AMB82 MINI（Ameba Pro Mini）

## Part 2 實作：HC-SR04 拍攝距離感測站（實機通過，2026-12-08）

| 資料夾 | 用途 |
| --- | --- |
| `distance_station/` | 主程式：每 0.5 秒量 3 次取中位數，NEAR（<30 cm）／OK（30–100 cm）／FAR（>100 cm）／ERROR，板上綠燈＝OK、藍燈恆亮＝太近或太遠、藍燈閃＝收不到回波 |
| `hcsr04_probe/` | 診斷：印出 Echo 電位與高電位時間 |

接線：HC-SR04 Vcc→VDD33、Gnd→GND、Trig→GPIO 2、Echo→GPIO 1（3.3V 供電時 Echo 可直接接；若改 5V 供電，Echo 必須 1 kΩ／2 kΩ 分壓）。上傳：按住 UART_DOWNLOAD、按 RESET、放開後按 Upload，完成後按 RESET；Serial 115200。實測紀錄見 [`../hardware/hcsr04-test-results.csv`](../hardware/hcsr04-test-results.csv)。

實機發現：Trig/Echo 接 GPIO 10/9 並以迴圈讀取時完全收不到回波（`high_us=0`），改用 1126 課堂範例的 GPIO 2/1 與 `pulseIn()` 後正常。

---

# 原 Part 1 規劃：BH1750（保留備用）

> **狀態：程式已撰寫，尚未上板。** 已在電腦上用 Arduino API 替身編譯同一份 `.ino`，並以假 BH1750 模擬 H02–H07（見 `tests/firmware_host/`）。這不是 Ameba SDK 編譯，也不是硬體實測；上板後請把結果填入 [`hardware/test-results-template.csv`](../hardware/test-results-template.csv)。

| 資料夾 | 用途 | 對應測試 |
| --- | --- | --- |
| `bh1750_probe/` | 實際寫入指令並讀值，確認 BH1750 在 0x23（取代 i2c_scan） | H01 |
| `i2c_scan/` | 一般 I²C 掃描；**在此 SDK 上不可靠**，見下方實測紀錄 | 參考 |
| `light_station/` | 讀照度、判定 DARK／OK／BRIGHT／ERROR、紅綠 LED、Serial 輸出；可選 MQTT | H02–H07、加分 |

## 1. 安裝開發環境（Arduino IDE 2）

1. 依 [Ameba 官方 AMB82 MINI Getting Started](https://github.com/Ameba-AIoT/ameba-arduino-doc/blob/main/source/ameba_pro2/amb82-mini/Getting_Started/Getting%20Started%20with%20Ameba.rst)，在「偏好設定 → 額外的開發板管理員網址」加入官方文件給的 AmebaPro2 套件網址，再到「開發板管理員」安裝 **Realtek Ameba Boards (AmebaPro2)**。
2. 「工具 → 開發板」選 **AMB82-MINI**；「工具 → 連接埠」選板子的 COM 埠（Windows 若看不到，依官方文件安裝 USB 驅動）。
3. 記下 SDK 版本，測試紀錄要填。

## 2. 接線（上電前再核對一次）

| AMB82 MINI | 接到 |
| --- | --- |
| 3V3 | BH1750 VCC（**不要接 5V**） |
| GND | BH1750 GND、兩顆 LED 負極 |
| Pin 12（PE4，SDA） | BH1750 SDA |
| Pin 13（PE3，SCL） | BH1750 SCL |
| Pin 8 | 220 Ω → 綠 LED 正極 |
| Pin 9 | 220 Ω → 紅 LED 正極 |

BH1750 的 ADDR 腳空接或接 GND → 位址 0x23。若掃不到，SDA、SCL 各加 4.7 kΩ 上拉到 3V3（多數 GY-302 模組已內建）。腳位不同時改 `light_station/config.h`。

## 3. 上傳流程

AMB82 MINI 上傳前要先進入下載模式：

1. 按住 **BOOT**（UART_DOWNLOAD）鍵 → 按一下 **RST** → 放開 BOOT。
2. Arduino IDE 按「上傳」。
3. 上傳完成後按一下 **RST** 讓程式開始執行。
4. 開 Serial Monitor：**115200 baud**、行尾選 **Newline**。

（若你們的板子／SDK 版本流程不同，以官方文件為準。）

## 4. 測試順序

### 已實測的 SDK 行為（2026-12-08，AMB82 MINI，AmebaPro2 4.0.9-build20250805，尚未接 BH1750）

- `i2c_scan`、`bh1750_probe` 皆在 Ameba SDK 編譯並上傳成功。
- `i2c_scan`：沒接任何裝置時，0x08–0x77 **全部**顯示 found，因為不帶資料的空傳輸一律回傳 0。
- `bh1750_probe`：沒接裝置時，帶資料寫入回傳 `255`（可判斷錯誤）；`requestFrom` 仍回報 2 bytes、內容 0。
- 因此 `light_station` 每次讀值前改送 0x10 指令檢查 ACK，避免拔線被誤判為 0 lx（主機模擬已依此行為更新）。

**H01 — BH1750 Probe**：上傳 `bh1750_probe/bh1750_probe.ino`。0x23 那行應為 `write_err=0/0` 且 `raw` 不是 0；用手遮住時 `raw` 明顯變小。對照組 0x50 應為 `write_err=255/255`。

**H02–H07 — 感測站**：上傳 `light_station/light_station.ino`。每秒一行：

```text
# state START -> OK : light OK, ready to shoot (green LED)
{"seq":5,"up":6000,"raw":720,"lux":600.0,"st":"OK","src":"sensor"}
```

| 測試 | 操作 | 應看到 |
| --- | --- | --- |
| H02 過暗 | 手掌遮住感測器約 3 秒 | `"st":"DARK"`、紅燈恆亮 |
| H03 正常 | 教室日光燈下 | `"st":"OK"`、綠燈 |
| H04 過亮 | 手電筒直照或窗邊 | `"st":"BRIGHT"`、紅燈恆亮 |
| H05 異常 | 拔掉 SDA 線 | `"st":"ERROR"`、`"lux":null`、紅燈**閃爍** |
| H06 邊界 | Serial 輸入 `inject 200`、`inject 2000`，最後 `inject off` | 兩者皆 OK，且標記 `"src":"inject"`（軟體注入，不是實測照度） |
| H07 恢復 | H05 後把 SDA 接回 | 下一秒自動恢復有效讀值，seq 繼續遞增 |

設計細節：

- 狀態改變要連續 3 筆相同判定（約 3 秒），避免在 200／2000 lx 附近閃爍；門檻本身不偏移，所以 200 和 2000 都是 OK。ERROR 立即生效。
- 讀到 `0xFFFF` 視為可疑讀值（SDA 浮接常見現象）回報 ERROR，而不是誤報 BRIGHT。
- 規則寫在 `light_rules.h`（純 C），與 `station/light_rules.py` 由單元測試比對一致。

## 5. 加分：MQTT

1. 複製 `light_station/arduino_secrets.example.h` 為 `arduino_secrets.h`，填 Wi-Fi（AMB82 MINI 用 2.4 GHz）與 topic。這個檔案已列入 `.gitignore`。
2. `config.h` 改 `#define ENABLE_MQTT 1` 再上傳。程式用 SDK 內附的 `WiFi.h` 和 `PubSubClient.h`；若編譯找不到 `PubSubClient.h`，從程式庫管理員安裝 PubSubClient。
3. 網路斷線時 Serial 和 LED 照常運作，每 5 秒重試。

不方便讓板子連 Wi-Fi 時，維持 `ENABLE_MQTT 0`，改用電腦端 `station/serial_bridge.py --mqtt` 從 USB 轉送，Dashboard 不用改。見 [station/README.md](../station/README.md)。

## 實測後要記錄

板卡與 BH1750 模組型號、SDK 版本、I²C 位址、每個測試的 Serial log 片段與 LED 狀態（照片或影片時間點）。不要把預期結果或主機模擬結果填成實測。
