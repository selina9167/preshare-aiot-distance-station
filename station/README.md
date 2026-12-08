# 電腦端工具：Serial 紀錄、MQTT、Dashboard、SSAT++ 光線閘門

> 狀態：已用模擬讀值與本機 MQTT broker 測過整條流程；尚未接上真實 AMB82 MINI。

```mermaid
flowchart LR
  B[AMB82 MINI + BH1750] -- USB Serial --> S[serial_bridge.py]
  B -. Wi-Fi MQTT（ENABLE_MQTT=1）.-> Q[(MQTT broker)]
  S -- --mqtt --> Q
  S --> L[logs/latest.json<br>logs/readings-日期.csv]
  Q --> D[dashboard/index.html]
  L --> G[light_gate.py]
  Q --> G
  G -- 合格才執行 --> R[ai_snapshot/run_image.py（SSAT++）]
```

## 安裝

```bash
python -m pip install -r station/requirements.txt   # pyserial、paho-mqtt
```

## 1. 記錄拍攝光線（serial_bridge.py）

```bash
python station/serial_bridge.py --list               # 找序列埠
python station/serial_bridge.py --port COM5          # Windows
python station/serial_bridge.py --port /dev/ttyACM0  # Linux／macOS 依實際名稱
python station/serial_bridge.py --port COM5 --mqtt   # 同時轉送 MQTT 給 Dashboard
python station/serial_bridge.py --simulate           # 沒有板子時的模擬（src=sim）
```

**Arduino IDE 的 Serial Monitor 和本程式不能同時開同一個埠。** 紀錄寫在 `station/logs/`（不會進 Git）。

## 2. Dashboard

直接用瀏覽器開 `station/dashboard/index.html`：

- 預設連 `wss://broker.emqx.io:8084/mqtt`、topic `preshare12/light`（要與韌體或 bridge 相同）。
- `index.html?demo=1` 是瀏覽器內模擬資料，頁面會標示「示範模式」，錄影時請說明。
- 顯示目前照度、狀態、對數刻度趨勢圖、狀態變化，以及「能否送進 SSAT++」，規則與 `light_gate.py` 相同。

公開 broker 任何人都能訂閱：只傳 lux 與狀態，不傳照片。建議把 topic 改成組內自訂字串。

## 3. 光線不合格時不送進 SSAT++（light_gate.py）

```bash
# 現在能不能拍？
python station/light_gate.py check

# 拍完照立刻綁定當下光線（以照片 SHA-256 識別，寫入 logs/captures.csv）
python station/light_gate.py capture my_photo.jpg

# 包住 SSAT++：自動抓 --source，合格才執行
python station/light_gate.py run -- python ai_snapshot/run_image.py \
    --source my_photo.jpg --style style.jpg --bare bare.png
```

判斷規則：

| 情況 | 結果 | 結束碼 |
| --- | --- | --- |
| 照片有 `capture` 紀錄 | 以**拍照當時**的狀態為準（OK 且來源為 sensor 才放行） | 0 / 2 |
| 沒有紀錄 | 用現在的讀值（假設照片是現在拍的）並提示 | |
| 狀態 DARK／BRIGHT／ERROR | 不執行 SSAT++ | 2 |
| 來源是 `inject` 或 `sim` | 不放行（測試時可加 `--allow-inject`） | 2 |
| 沒有讀值或超過 10 秒 | 不放行 | 3 |

`--force` 可強制執行，輸出會標示 override。改從 MQTT 取值：加 `--source mqtt`。

照度合格只代表環境照度落在暫定範圍內，不代表照片品質、妝容自然度或隱私防護效果。

## 測試

```bash
python3 -m unittest discover -s tests -v
```

包含：規則與去抖動、C／Python 規則一致性、`.ino` 主機編譯與 H02–H07 模擬（需 gcc／g++，CI 的 ubuntu 有）、閘門判斷與 Serial 紀錄的端對端流程。
