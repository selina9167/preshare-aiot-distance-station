# 來源、修改與授權聲明

本庫整理PreShare課程Part 1成果，維護單位為課程第十二組。原始PDF的學號、未確認公開授權的人像、私人服務位址與模型權重不在本庫中。

`ai_snapshot/` 取自既有2026-11-27圖片交接包。它是研究用整合與修改版本，不是各上游專案官方發行版。本次保留原程式內容與授權文本，不重新授權第三方程式。

- `model.py`、`networks.py`、`dataset_makeup.py`、`options.py`、`losses.py`、`pytorch_spl_loss.py`：基於Snowfallingplum/SSAT_plus，含本專案卸妝與轉妝整合修改。CC BY-NC-SA 4.0，見 `ai_snapshot/licenses/SSAT_plus.txt`。
- `vendor/blendface/`：基於mapooon/BlendFace換臉程式；保留CC BY-NC-SA 4.0文本 `BlendFace.txt`。權重未包含。
- `vendor/face_align_ffhq.py`：基於SimSwap相關對齊實作，見 `SimSwap.txt`。
- `vendor/face_parsing/`、`vendor/irse.py`：由既有makeup_priors相依來源匯出，見 `makeup_priors.txt`。權重未包含。
- `compreface_client.py` 與評估入口：既有本地整合程式，CompreFace本體未包含，保留參考授權 `CompreFace.txt`。

本庫沒有對所有新文件與原始碼額外套用統一MIT授權。使用前請逐一遵循上游與模型／資料條款；研究展示不自動授權商業部署。
