# Part 2 硬體規劃（尚未接線）

## 板卡與接線

報告標註 Ameba Pro Mini／AMB82 MINI；實作前仍須以手上板卡型號、絲印與官方Pinout確認。以下對照Ameba官方AMB82 MINI文件的I²C與GPIO位置，不代表已完成實測。

| 板卡腳位 | 計畫連接 |
| --- | --- |
| 3V3 | BH1750模組VCC |
| GND | BH1750 GND及LED共同地 |
| Pin12（PE4） | BH1750 SDA |
| Pin13（PE3） | BH1750 SCL |
| Pin8（PF15） | 220Ω串聯綠LED；腳位仍待實物確認 |
| Pin9（PF2） | 220Ω串聯紅LED；使用預設I²C12/13，避免另啟用同腳複用功能 |

感測器及I²C上拉使用3.3V。BH1750模組的穩壓／上拉設計依模組而異，先核對GY-302實物；不要因模組標示VCC就假設I/O可承受5V。

ADDR接低時預期位址0x23；以I²C Scan實測為準。I²C失敗時先查供電、共地、接反與上拉，不將通訊失敗假裝成0 lx。

## 暫定狀態規則

| 狀態 | 暫定規則 | 提示 |
| --- | --- | --- |
| DARK | lux < 200 | 紅LED |
| OK | 200 ≤ lux ≤ 2000 | 綠LED，僅為暫定照度合格 |
| BRIGHT | lux > 2000 | 紅LED |
| ERROR | 通訊失敗或無有效讀值 | 顯示錯誤、lux留空，不沿用舊數值 |

數位lux輸出便於設定門檻，不代表無誤差或永遠不需校正。正式評估應記錄模組、量測位置、方向、遮擋與時間。單一環境照度無法判斷人臉背光、局部陰影或相機曝光是否適合。

門檻取自Part 1規劃，尚未由影像品質實驗驗證；200 lx和2000 lx的邊界也要測試。

## 文獻核對

- [Ameba官方AMB82 MINI入門與Pinout](https://github.com/Ameba-AIoT/ameba-arduino-doc/blob/main/source/ameba_pro2/amb82-mini/Getting_Started/Getting%20Started%20with%20Ameba.rst)
- [報告引用的Ameba I²C範例入口](https://www.amebaiot.com/?p=41294)
- BH1750規格與ROHM技術文件連結見 [references.md](references.md)。PDF內的BH1750規格仍需在實作時對照實物與原廠文件，沒有硬體驗證。
