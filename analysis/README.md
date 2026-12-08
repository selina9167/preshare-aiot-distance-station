# 報告重算

`reproduce_part1_metrics.py`只重算使用者報告的六組數字，完全不連網、不呼叫模型、不生成新實驗結果。

```bash
python3 analysis/reproduce_part1_metrics.py
```

若需另存JSON，`--output`指定尚未存在的檔案，程式拒絕覆寫。`tests`檢查重複配對、NaN／超範圍值與報告差值，避免單一資料錯誤被默默忽略。
