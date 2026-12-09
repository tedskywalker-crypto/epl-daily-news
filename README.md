# 每日英超重點新聞全自動網站 (EPL Daily News Autopilot)

這是一套專為上班族設計的**零維護、零伺服器月租費**英超新聞自動化網站專案。透過 GitHub Actions 排程，每天定時抓取英國主流體育媒體的 RSS 資訊，經由 Gemini API 編譯為台灣繁體中文新聞摘要，並自動生成靜態網頁與廣告版位。

## 目錄結構
- `.github/workflows/daily_epl_news.yml`：每日定時排程（台灣時間 07:30 自動執行）
- `scripts/build_site.py`：RSS 抓取、英超關鍵字過濾、AI 編譯與靜態網頁生成腳本
- `templates/`：響應式 HTML 版型（已預留頁首、資訊流與文章內頁 AdSense 廣告插槽）
- `data/news.json`：已發布新聞資料庫（自動去重，避免重複發文）
- `docs/`：生成的靜態網站輸出目錄（可直接由 Cloudflare Pages 或 GitHub Pages 託管）

## 快速上線步驟
1. **取得 Gemini API Key**：前往 Google AI Studio 申請 API Key（具免費額度，每日生成 5 篇摘要幾乎零成本）。
2. **建立 GitHub Repository**：將本資料夾所有檔案上傳至您的 GitHub 儲存庫。
3. **設定 GitHub Secrets & Variables**：
   - 在 Repo 的 `Settings > Secrets and variables > Actions` 新增 Secret：`GEMINI_API_KEY`。
   - （選填）新增 Variable：`SITE_URL`（您的網站網址，例如 `https://epl-news.pages.dev`）與 `ADSENSE_CLIENT_ID`（通過審核後的 `ca-pub-xxxxxxxxxxxxxxxx`）。
4. **連結 Cloudflare Pages（免費託管）**：
   - 登入 Cloudflare Pages 連結該 GitHub Repo，將建置輸出目錄（Build output directory）設為 `docs`，留空 Build command。
5. **手動測試**：到 GitHub Repo 的 `Actions` 分頁，點選 `Daily EPL News Autopilot > Run workflow`，幾分鐘後即可看到網站自動更新。

## Google AdSense 審核提醒
- 建議累積 **25～30 篇以上**高品質編譯文章，並綁定自訂網域（`.com` 或 `.tw` 每年約台幣 300–500 元）後再送出 AdSense 審核。
- 請務必至 `templates/privacy.html` 填入您的真實聯絡信箱。
