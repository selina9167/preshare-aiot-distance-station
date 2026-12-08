# Part 1 圖片原型程式快照

來源：2026-11-27圖片交接包。這份程式對應Part 1的SSAT++卸妝／轉妝、參考眼唇合成、上眼候選（25步、8/255）及下游換臉，不是後續尚未證實的研究分支。

**模型權重及照片不在GitHub中。** 此快照本次只檢查語法、程式來源雜湊與結構，沒有缺權重情況下重跑推論；既有交接包曾成功執行，不代表新電腦已驗證。

## 程式入口

| 檔案 | 用途 |
| --- | --- |
| `run_image.py` | 單組照片卸妝估計→重新分割→轉妝→眼唇合成；可選候選與換臉 |
| `app.py`、`index.html` | 精簡照片網頁；預設只監聽127.0.0.1:8785 |
| `pipeline.py` | 相對路徑載入模型、裁切及人臉分割 |
| `reference_style_composite.py` | 模型眼妝候選＋來源唇形上的參考唇色 |
| `reference_eye_refine.py` | 既有眼妝合成相關處理 |
| `protect_image.py`、`privacy_core.py` | 固定上眼候選最佳化，不重訓網路 |
| `run_swap.py` | 同一目標與模型，比較原圖、自然轉妝與候選三組來源 |
| `evaluate_compreface.py`、`compreface_client.py` | 呼叫另行部署的Face Verification，私密輸入金鑰 |
| `check_assets.py` | 本次新增的本地資源檢查，不下載權重 |

精簡網站與完整研究網站的濃淡滑桿／Chrome擴充套件並非同一份前端；不要將本快照說成包含原環境的所有展示功能。

## 環境

既有成功環境：Ubuntu、Python3.10、PyTorch2.3.1／torchvision0.18.1、NVIDIA GPU。新電腦完整安裝仍待驗證。

```bash
cd ai_snapshot
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install torch==2.3.1 torchvision==0.18.1 --index-url https://download.pytorch.org/whl/cu118
python -m pip install -r requirements.txt
```

dlib可能需要系統C++編譯器與CMake，OpenCV可能需要圖形相依套件；由使用者或電腦管理者依環境準備。Windows原生推論未驗證，建議Ubuntu或WSL2；瀏覽器端可使用Windows。

## 準備模型與照片

先看 [`weights/README.md`](weights/README.md) 和 [`samples/README.md`](samples/README.md)。權重來源、檔案大小與SHA256列於 `MODEL_ASSETS.json`；本庫不自動下載或傳送任何照片。

```bash
python check_assets.py --prepare-dirs
python check_assets.py --protect --swap --verify-hashes
```

第二行缺少資源時會非零結束並列出檔名；這是正確的「未準備好」狀態，不是測試通過。

## 執行一組自己的照片

```bash
python run_image.py   --source '/你的照片/source.jpg'   --style '/你的照片/style.jpg'   --bare '/你的照片/bare_reference.png'   --reference '/你的照片/independent_same_person.jpg'   --target '/你的照片/swap_target.jpg'   --protect --swap
```

只轉妝可移除`--protect --swap`與`--target`；獨立同人驗證照可選。`--bare`是卸妝參考、`--style`是妝容參考、`--reference`是評估參考、`--target`是下游換臉提供姿勢背景的目標，不能混為一談。

預設產生新的`outputs/<run_id>`，不覆寫舊實驗。原始`run_image.py`的預設範例路徑已留在程式，但本庫不含範例照片，因此上面明確提供自己的路徑。

## 網頁及CompreFace

準備好本地`samples/default_bare.png`和必要模型後：

```bash
python app.py --host 127.0.0.1 --port 8785
```

用自己的照片操作；網頁「使用範例」需另行提供所有samples，不能憑空使用。本庫不附CompreFace Server或Docker映像，評估前請依[官方文件](https://github.com/exadel-inc/CompreFace/tree/master/docs)另行部署；`python evaluate_compreface.py --help`可查看客戶端參數。

不要把API金鑰寫入Git。模型候選不是已驗證的防護，預訓練權重也沒有在這些入口中更新。

## 授權

保留 `licenses/` 的上游文本及根目錄 `NOTICE.md`。SSAT++和BlendFace有非商用／相同方式分享限制，模型權重另依來源條款；不因公開此庫就變成可任意商用。
