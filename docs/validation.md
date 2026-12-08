# 本次整理的驗證紀錄

日期：2026-12-01。

## 已執行

- 已閱讀Part1 PDF全部六頁文字與渲染頁面，核對流程、圖片位置、數字表格、硬體規劃及參考連結。
- 以Ameba官方文件核對AMB82 MINI的預設I²C12/13及LED預計使用的GPIO8/9；實物仍未核對。
- `python tools/check_source.py`：32支Python語法通過，35份既有來源檔案SHA256與交接快照一致，未包含禁止公開的模型／圖片／PDF等資產。
- `python -m unittest discover -s tests -v`：3項測試通過，包含原始報告三個差值、重複配對及無效數值拒絕。
- `python analysis/reproduce_part1_metrics.py`：重算-0.02784、-0.03821、+0.00531，與報告一致。
- `python ai_snapshot/check_assets.py --protect --swap --verify-hashes`：預期列出6項MISSING並以1結束。此公開版本刻意不包含權重；沒有把它寫成模型已準備好的成功測試。
- 2026-12-01首次推送66份程式與文件至公開儲存庫`caterinaaa1015/preshare-aiot-light-station`的main分支；遠端Actions已觸發，結果以對應提交的執行頁面為準。

## 沒有執行

- 沒有重新安裝圖片推論套件或重新訓練／推論模型。
- 沒有重新呼叫CompreFace、上傳照片、建立新的臉部Embedding或新的辨識結果。
- 沒有執行感測器接線、I²C Scan、LED、MQTT或Dashboard硬體測試。
- GitHub遠端建立、上傳及Actions執行必須以GitHub實際頁面為準；本地檢查通過不代表遠端已存在。

檔案檢查不是完整秘密掃描或法律授權審查。上傳新照片、權重、報告或設定檔前需再確認內容與權利。
