---
name: vlog-episode
description: Vlog 單集完整工作流：看素材與規劃 → ffmpeg 自動剪出 4K60 成片（人臉霧化、配樂）→ 中英字幕 → 檢查 → 上傳專屬 Vlog YouTube 頻道。使用者說「剪這集 Vlog」「做 Vlog」「開始新的一集」時使用。
---

# Vlog 單集完整流程

資料夾：`episodes/<YYYY-MM-DD-主題>/`（日期是拍攝日），從 `episodes/_template/` 複製。規格在 `channel.md`；有 `channel.local.md` 時它優先。已經有 `upload.json` 表示已上傳，先確認是否只要補傳字幕或封面。

1. **規劃（`vlog-plan`）**：掃描使用者說的素材資料夾（沒說就看 `channel.local.md`），看預覽圖，寫 `edit.json`。資料夾有好幾天就一天一集
2. **剪輯（`vlog-edit`）**：算出 `final.mp4`、中英 SRT、`chapters.txt`，並檢查人臉和畫面
3. **字幕（`vlog-subtitles`）**：驗證 SRT；要加其他語言時才翻譯
4. **`metadata.json`**：填標題、說明（貼上 `chapters.txt`，從 `00:00` 起跳）、標籤
5. **預覽圖（`youtube-thumbnail`）**：從 `final.mp4` 挑畫面做 `thumbnail.jpg`
6. **給使用者看成片**：跑 `vlog-edit/scripts/preview_page.py`，請使用者點兩下專案資料夾的 `開啟預覽.cmd` 看，用上面的選單切換集數（可套字幕、邊看邊記意見），停下來等確認。使用者說記完了就讀這一集的 `意見.json`（略過 `deleted` 和空白的），全部改完再重算一次，不要一則算一次
7. **上傳（`youtube-upload`）**：確認 `.secrets/channel.json` 是 Vlog 頻道。預設 `private`，未經使用者同意不設 `public`

任何一步缺檔或驗證失敗就停下回報，不要跳過直接上傳。
