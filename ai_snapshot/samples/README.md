# 本地照片，不公開上傳

請使用自己有權使用、且取得當事人同意的照片。這個GitHub版本不含人臉影像。

CLI建議直接以`--source --style --bare --reference --target`指定外部路徑。網頁固定卸妝參考預期在本目錄`default_bare.png`。

若要使用網頁範例模式，須自己備妥`source.jpg`、`makeup_style.jpg`、`identity_reference.png`、`swap_target.png`與`default_bare.png`。這些檔案受`.gitignore`排除。

獨立驗證照應是來源人物的另一張照片，而不是直接把原圖複製一份。不要默默將資料集另一個人當成同人驗證照。
