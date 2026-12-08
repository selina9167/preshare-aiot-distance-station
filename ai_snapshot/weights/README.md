# 另行準備的模型權重

本庫不包含、也不自動下載權重。請由合法可用的原始來源或組內既有授權交接包取得，放在本目錄；不得提交Git。原交接包對照雜湊見上一層 `MODEL_ASSETS.json`。

| 檔名 | 何時需要 | 原始來源脈絡 |
| --- | --- | --- |
| `ssatpp_00999.pth` | SSAT++必需 | [SSAT++](https://github.com/Snowfallingplum/SSAT_plus) 的00999.pth；依快照命名 |
| `face_parsing_79999.pth` | 人臉分割必需 | 既有makeup-priors／face parsing相依模型 |
| `shape_predictor_68_face_landmarks.dat` | 眼唇合成必需 | dlib68點模型；使用者須確認模型訓練資料及使用條款 |
| `irse50.pth` | `--protect` | 既有IR-SE50身分回饋權重 |
| `blendswap.pth` | `--swap` | [BlendFace](https://github.com/mapooon/BlendFace)／BlendSwap |
| `det_10g.onnx` | `--swap` | 既有InsightFace偵測模型；取得方式與授權依來源 |

沒有權重時，只能重算Part1 CSV與檢查語法，不能進行真實模型推論。不要用空檔案假裝模型已備妥。
