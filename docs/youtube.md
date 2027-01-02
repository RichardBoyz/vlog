# 連接 YouTube（只要做一次）

不想用自動上傳可以跳過這頁：剪好的 `final.mp4`、字幕和預覽圖，也能自己在 [YouTube 工作室](https://studio.youtube.com)上傳。

全程用**擁有要上傳的那個頻道的 Google 帳號**，而且該帳號要先有 YouTube 頻道。瀏覽器登入了好幾個帳號時，建議用無痕視窗，避免用錯。

## 1. 取得 client_secret.json

用 Google 的 Personal 模式：只有建立者自己能用，不用送審，登入也不會 7 天就過期。

1. 打開 [Personal 模式設定頁](https://console.cloud.google.com/auth/overview/personal)，登入那個 Google 帳號
2. 專案選 **Create a new project**；第一次使用會自動建立，預設名稱是 `personal-mode-app`
3. **Application type** 選 **Desktop app**
4. 只勾同意服務條款，其他選項不用勾，按 **Continue**
5. 在 **OAuth client created** 視窗按 **Download JSON**。關掉視窗後就不能再下載，要另外建立新的 secret

## 2. 啟用 YouTube API

打開 [YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com)，確認上方選的是剛才的專案，按 **Enable**。

## 3. 把檔案放進專案

在專案根目錄用 PowerShell 執行，會把「下載」資料夾裡最新的一份移過來並改名：

```powershell
New-Item -ItemType Directory -Force .secrets | Out-Null
Get-ChildItem "$HOME\Downloads\client_secret_*.json" | Sort-Object LastWriteTime | Select-Object -Last 1 | Move-Item -Destination .secrets\client_secret.json
```

這個檔案等同密碼，不要傳給別人或貼到聊天裡。`.secrets/` 已設定不進 git。

## 4. 登入並綁定頻道

```powershell
uv run .claude/skills/youtube-upload/scripts/upload.py auth
```

在瀏覽器選要上傳的帳號與頻道，權限全部勾選。成功會印出 `Pinned Vlog channel: 頻道名稱 (ID)`，確認名稱是你要的頻道。之後登入到別的頻道時會直接停下，不會傳錯。

## 遇到問題

| 訊息 | 處理 |
|---|---|
| `missing ...client_secret.json` | 第 3 步沒放好，檔名必須正好是 `client_secret.json` |
| `client_user_mismatch` | 登入的帳號不是建立專案的那個，換回同一個帳號 |
| `accessNotConfigured`，或說 API 沒有啟用 | 回第 2 步，等幾分鐘再試 |
| `this Google account has no YouTube channel` | 先到 YouTube 建立頻道，刪掉 `.secrets/token.json` 再重新登入 |
| 綁錯頻道 | 刪掉 `.secrets/token.json` 和 `.secrets/channel.json`，重做第 4 步 |

步驟依 2026-12-25 的 [Google 官方說明](https://support.google.com/cloud/answer/15544987)整理。

## 上傳

```powershell
uv run .claude/skills/youtube-upload/scripts/upload.py upload episodes/<集數>
```

會一起上傳影片、`thumbnail.jpg` 和 `subtitles/` 裡的所有字幕，**預設是私人**。確認沒問題後，到 YouTube 工作室改成公開。

| 想做的事 | 指令（接在 `upload.py` 後面） |
|---|---|
| 不公開，有連結才能看 | `upload episodes/<集數> --privacy unlisted` |
| 排程公開 | `upload episodes/<集數> --publish-at 2026-01-10T20:00:00+08:00` |
| 改過字幕，重新上傳 | `captions episodes/<集數> --replace` |
| 改過標題、說明或標籤（含英文版），更新到 YouTube。在 YouTube 工作室改過的會被 `metadata.json` 蓋掉 | `details episodes/<集數>` |
| 換預覽圖 | `thumbnail episodes/<集數>` |

- 上傳成功後會產生 `upload.json`。有這個檔就不會再傳第二次，避免重複；影片真的要重傳時才刪掉它
- 自訂預覽圖需要頻道先完成手機號碼驗證
- YouTube 處理 4K 需要時間，剛上傳完可能只看得到低畫質
