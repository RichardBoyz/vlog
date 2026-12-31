---
name: vlog-edit
description: 照 edit.json 用 ffmpeg 自動剪出 4K60 SDR 的 Vlog 成片：HDR 轉 SDR、人臉自動霧化、環境音加合成配樂、片名與地名字卡，並產生 zh-TW 和 en 的 SRT。使用者說「開剪」「自動剪輯」「重剪」「臉沒遮到」時使用。
---

# Vlog 剪輯（ffmpeg）

```bash
M=.claude/skills/vlog-edit/scripts/make_vlog.py
uv run $M episodes/<集數>                # 全部：final.mp4、subtitles/*.srt、chapters.txt
uv run $M episodes/<集數> --subs         # 只重寫字幕和章節時間
uv run $M episodes/<集數> --only 0094    # 只算這幾支素材的片段，用來檢查
uv run .claude/skills/vlog-edit/scripts/test_make_vlog.py   # 改過腳本後跑
uv run .claude/skills/vlog-edit/scripts/test_preview_server.py   # 改過預覽頁後跑
```

- 沒改過的片段會沿用 `_work/` 裡算好的，重跑很快。上傳後可以刪掉整個 `_work/`
- 整集很久（約為片長的 5 倍），用背景執行
- 規格（解析度、音量、人臉、字幕字數）以 `channel.md` 為準；有 `channel.local.md` 時它優先

## edit.json

範例和所有欄位見 `docs/manual.md`「edit.json 的寫法」，動手寫之前先讀。空白範例在 `episodes/_template/edit.json`。

## 人臉

`faces.py` 用 YuNet 每 2 格找一次臉（4K 畫面裡約 16 px 寬以上），串成軌跡、補上漏掉的格，前後各多遮 0.3 秒，再疊上邊緣柔化的模糊。模糊強度依臉的大小分三級（`LEVELS`）：太弱認得出是誰，太強小臉會變成灰色圓片。有 NVIDIA 顯示卡時由 `yunet.py` 在顯示卡上跑同一個模型，同時最多 3 個程序：再多會塞滿 8 GB 顯示卡記憶體，反而卡住。

## 結尾動畫

`endcard/endcard.mp4` 是每支影片共用的結尾。要改樣式見 `docs/manual.md`「結尾動畫」。

## 完成後檢查

腳本會檢查解析度、幀率、總格數和音量，**不會檢查臉有沒有遮好**。每一集都要：

1. 每秒一格拼成總覽圖，用 Read 看節奏、色彩、字卡
2. 人多的片段另外截原尺寸的圖看，正臉都要看不出是誰
3. 漏掉的加 `blur`，誤判的加 `not_faces`；救不了就換一段素材

單次調整（防手震、變速、量音量）可以用 `ffmpeg-skill`。

## 限制

- 編碼用 libx264：NVENC 要很新的驅動，不是每台電腦都能用
- `gpu()` 優先選 NVIDIA：同時有內顯時，用內顯會慢約 4 倍
