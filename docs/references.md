# 來源與參考

## 本庫整理依據

- 使用者提供《AIoT期末實作Part 1：PreShare拍攝光線感測站》，6頁。公開內容採匿名整理，不直接重製含學號、人像的完整PDF。
- 既有圖片交接包的2026-11-27程式快照；檔案對照SHA256見 `ai_snapshot/SOURCE_MANIFEST.json`。

## 官方專案與技術文件

- [SSAT++](https://github.com/Snowfallingplum/SSAT_plus)：妝容轉移與卸妝估計。
- [CompreFace文件](https://github.com/exadel-inc/CompreFace/tree/master/docs)：獨立Face Verification評估。
- [AMT-GAN](https://github.com/CGCL-codes/AMT-GAN)：研究參考，不表示本庫完整重現。
- [CLIP2Protect](https://github.com/fahadshamshad/Clip2Protect)：研究參考，不表示本庫使用其訓練流程。
- [Ameba官方AMB82 MINI Pinout](https://github.com/Ameba-AIoT/ameba-arduino-doc/blob/main/source/ameba_pro2/amb82-mini/Getting_Started/Getting%20Started%20with%20Ameba.rst)：已核對12/PE4 SDA、13/PE3 SCL及8、9 GPIO。
- [Ameba I²C Scan範例（報告連結）](https://www.amebaiot.com/?p=41294)。
- [ROHM BH1750FVI技術文件（報告引用的鏡像PDF）](https://www.rgbautomatyka.pl/it/p/file/1070/BH1750FVI-TR__ROHM_92_1_2.pdf)：本次自動擷取連線未成功，保留報告原連結；未把它標示為本次已完整重新核對。

## 快照授權

`ai_snapshot/licenses/` 保留既有授權文本，包括SSAT++和BlendFace的CC BY-NC-SA 4.0，及相關套件授權。原作者與來源見 `NOTICE.md`。本庫沒有把這些第三方檔案重新宣告為MIT或授權商用；權重和資料另受各自條款限制。
