# 中央政府員額查詢

整合主計總處總預算、人事總處公教人力統計年報、銓敘部銓敘統計年報三個公開來源的中央政府員額數字，並對照《中央政府機關總員額法》各類員額上限。

## 檔案
| 檔案 | 用途 |
|---|---|
| `output/index.html` | 查詢網頁（單一檔案，資料已內嵌，可離線開啟；不需密碼） |

## 線上版
與其他三套系統同一個 GitHub Pages 網站，路徑為 `/staffing/`：
`https://dom300301.github.io/manpower/staffing/`
（由 `.github/workflows/pages.yml` 發布；本專案沒有 `main` 分支，合併到預設分支 `claude/dreamy-davinci-0xuicp` 後即自動上線。）

## 資料更新方式
本頁原由本機的 `build_report.py` 產生（即原 Google Apps Script 專案的 `page.html`）。
更新資料時：重新執行 `build_report.py` → 把產出的 `page.html` 改名為 `index.html`，覆蓋 `staffing/output/index.html` → 提交並推送。

## 沿革
2026-11-19：由 Google Apps Script 網頁應用程式（限機關帳號＋密碼登入）改為免密碼的靜態網頁，併入本專案。原登入頁（`login.html`）與伺服器端驗證程式（`程式碼.gs`）不再使用。
2026-12-23：114、115 年度改採主計總處法定預算版（各機關預算員額彙計總表、機關總員額法員額彙計表）。兩年度法定版與預算案逐格比對，所有數字均相同，故只更正版本標示、年度說明與資料來源；116 年度仍為預算案。本頁沒有建檔程式在版控內，此次直接修改 `output/index.html` 內嵌資料。
