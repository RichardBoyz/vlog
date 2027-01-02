---
name: youtube-upload
description: 用 YouTube Data API v3 將 Vlog 橫式長片（final.mp4）、封面縮圖（thumbnail.jpg）與多國語言 SRT 軟字幕（subtitles/*.srt）上傳到獨立綁定的 Vlog YouTube 頻道。使用者說「上傳 Vlog」「發佈」「補傳字幕」「綁定 Vlog 帳號」時使用。
---

# YouTube 上傳（獨立 Vlog 帳號＋多國語言 SRT）

```bash
S=.claude/skills/youtube-upload/scripts/upload.py
uv run $S auth                                                                 # 第一次或換頻道：登入 Vlog 專屬帳號
uv run $S upload episodes/<集數>                                                # 預設 private 上傳影片 + 縮圖 + 多語字幕
uv run $S upload episodes/<集數> --publish-at 2026-01-10T20:00:00+08:00         # 排程公開
uv run $S upload episodes/<集數> --privacy unlisted                             # 不公開（方便先在手機看）
uv run $S captions episodes/<集數> --replace                                    # 單獨補傳或覆蓋多國語言 SRT 字幕
uv run $S details episodes/<集數>                                               # 把 metadata.json 的標題、說明、標籤（含各語言版本）更新到已上傳的影片
uv run $S thumbnail episodes/<集數>                                             # 單獨補傳或更換封面圖
```

## 獨立帳號與安全防護

- 本專案憑證獨立放在 `.secrets/`（`client_secret.json`、`token.json`、`channel.json`），不可提交、不可外傳。
- `client_secret.json` 的取得步驟在 `docs/youtube.md`，用 Google 的 Personal 模式。建立專案和執行 `auth` 必須是**同一個 Vlog 專用的 Google 帳號**。
- `auth` 會把頻道 ID 釘死在 `.secrets/channel.json`；之後若 token 對到別的頻道會直接中止，防止傳錯帳號。
- 預設上傳為 `private`；未經使用者同意不直接設為 `public`。已有 `upload.json` 時拒絕重複上傳影片（要更新字幕或縮圖請改用 `captions` / `thumbnail` 指令）。

## 字幕與封面支援

- **各語言的標題和說明**：`metadata.json` 的 `localizations.<語言>`。`subtitleLanguages` 裡除了預設語言，每個都要有，缺了就不上傳。
  - `details` 會直接改到線上的影片，也會蓋掉在 YouTube 工作室改過的標題、說明和標籤。影片已公開時，先讓使用者看過文字、同意後才執行。
- **多國語言字幕**：自動掃描 `episodes/<集數>/subtitles/*.srt`（依檔名辨識語言，如 `zh-TW.srt`、`en.srt`、`ja.srt`、`ko.srt`），透過 `captions.insert` 上傳為 YouTube CC 軟字幕。
  - 注意：`captions.insert` 需要 `youtube.force-ssl` OAuth 權限（已寫在 `upload.py` 的 `SCOPES` 中）。
- **封面縮圖**：若資料夾有 `thumbnail.jpg` 或 `thumbnail.png`（建議 `1280×720`，2MB 以內），會自動設為影片縮圖（需該 YouTube 頻道已完成手機號碼驗證）。
- **長片大檔續傳**：採用 10 MB 分塊續傳並顯示上傳進度百分比，適合 10～20 分鐘的 1080p/4K 長片。

## 配額參考（每日 10,000 units）

- 上傳影片：另有獨立額度，每日 100 支，不佔這 10,000 units
- 設定縮圖：`~50` units
- 更新標題和說明：`~50` units
- 上傳 1 種語言字幕：`~400` units（中英兩種約 `800` units）
- 單集完整上傳（片＋封面＋中英字幕）合計約 `850` units，每日免費額度足夠上約 11 集。

改過腳本後跑 `uv run .claude/skills/youtube-upload/scripts/test_upload.py`（不會連到 YouTube）。

## 常見錯誤

- `invalid_grant` / token 過期：刪掉 `.secrets/token.json`，重跑 `uv run $S auth`。Personal 模式不受 7 天過期限制；External 的「測試」模式才會 7 天過期。
- 未稽核的 API 專案上傳後會被鎖成私人：這個限制已在 2026-11-02 取消。
