# GitHub上傳說明

建議儲存庫名稱：`preshare-aiot-light-station`，公開。此資料夾就是儲存庫根目錄，不要把整個SSAT_plus或私有交接ZIP上傳。

已確認建立的公開儲存庫：https://github.com/caterinaaa1015/preshare-aiot-light-station
2026-12-01已完成首次上傳，包含66份程式與文件。未包含權重、私人設定或個人照片。

## 使用已登入的Chrome上傳

1. 開啟上述儲存庫，點選空白儲存庫頁面的「uploading an existing file」。
2. 從本資料夾拖入README.md、PUBLISHING.md、NOTICE.md，以及analysis、ai_snapshot、data、docs、firmware、hardware、tests、tools等資料夾。
3. 按Ctrl+H顯示隱藏項目，另加入`.gitignore`和`.github`，不要加入`.git`、`__pycache__`或權重與個人照片。
4. 確認README.md位於根目錄，並保留子資料夾結構；按「Commit changes」完成提交。
5. 回到儲存庫首頁確認README顯示，至Actions確認檢查結果。

## 建立與推送

1. GitHub登入後建立同名空白公開儲存庫，不自動加入另一份README。
2. 在此資料夾以自己的GitHub身分提交，再把遠端設定為自己建立的儲存庫網址。
3. 推送`main`，確認網站README、檔案與Actions檢查結果。

```bash
git init -b main
git add .
git commit -m "Document PreShare AIoT Part1 progress and image prototype"
git remote add origin https://github.com/caterinaaa1015/preshare-aiot-light-station.git
git push -u origin main
```

若提示作者資訊，請設定你自己的GitHub姓名與noreply email；不要使用別人的身分。登入與2FA請在GitHub或Git credential manager內完成，不把權杖放進程式或聊天。

ZIP只供交接，解壓後再上傳內部檔案；直接把ZIP放上GitHub不會變成可瀏覽的程式樹。大型權重與人臉照片不在本次公開範圍。

遠端已建立並完成首次推送；日後修改仍需提交與推送，Actions以對應提交的實際執行結果為準。
