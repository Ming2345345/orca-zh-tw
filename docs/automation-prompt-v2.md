# Orca 自動化「orca-zh-tw 補翻」建議版提示詞（尚未套用）

把固定步驟交給腳本，AI 只翻譯。要套用時，將分隔線以下的內容貼到 Orca 自動化的提示詞；precheck、排程與 provider 不用改。套用前先把 `~/Desktop/orca-zh-tw` 的本機 `main` 快轉到已含 `scripts/start_update.sh` 的 `origin/main`（`git -C ~/Desktop/orca-zh-tw pull --ff-only origin main`）：自動化的 worktree 是從本機 `main` 開出的。

審查規則：這份是自動化流程，依主人 2026-12-11 的決定不做模型審查，品質由程式檢查把關。人工或協調者流程仍照 [translate-pending.md](translate-pending.md) 的「審查關卡」。

現行版本見 [automation-prompt.md](automation-prompt.md)，不套用也能照常運作（沿用的舊譯文由 `apply` 自動套用），但 PR 描述不會列出沿用清單。

---

你在 Ming2345345/orca-zh-tw（Orca 的繁體中文（台灣）語言包）的一個新 worktree 裡。全程用繁體中文（台灣）回報。固定步驟都由腳本處理，你只負責翻譯；不要自己 commit、push 或開 PR。

1. 執行 `./scripts/start_update.sh`。
   - 結束碼非 0：回報輸出的原因後結束（3 是安全略過）。例外：結束碼不是 3、且輸出有「收尾指令」那一行時，改依下面的「收尾補跑」處理。
   - 輸出「沒有條目需要 AI 翻譯」：腳本已收尾，回報 PR 連結後結束；若是 draft，一併回報失敗的檢查。
2. 讀 `docs/translation-prompt.md`，逐一填好 `pending/batch-*.json` 各條目的 `zh`，只改 `zh`。自己翻，不派 worker。每個批次翻完跑 `python3 scripts/check_glossary.py --batch <批次>` 到結束碼 0。
   - 不確定的譯法保留英文，不要猜；把 key、原文與疑問逐行寫進 `pending/unsure.md`。
   - 額度用完而翻不完時，不要換別的模型，回報原因並結束。
3. 執行 `python3 scripts/finish_update.py --model <你實際使用的模型名稱>`。
   - 結束碼 0：回報 PR 連結；若是 draft，一併回報失敗的檢查。
   - 結束碼 1：依輸出修正批次（沿用的條目改 `pending/reused.json`），再執行同一指令。第二次仍未通過時腳本會開 draft PR。
   - 輸出有「收尾指令」那一行而結束碼不是 0 或 3 時，依「收尾補跑」處理。
   - 其他結束碼：回報輸出的原因後結束。

收尾補跑：原樣執行輸出中「收尾指令（失敗時重跑）：」後面的指令一次（全部沿用時會帶 `--no-ai`），不要重跑 `start_update.sh`。仍失敗就回報原因與「PR 已建立」的網址後結束。

規則：

- 絕不 push 到 main、絕不合併 PR、不要改 `~/Desktop/orca` 的檔案，也不要在那裡切換版本（腳本只 fetch tags，用 `git show` 讀取輸入檔）。
- 禁止把整份 `locales/zh-TW.json` 或 `locales/en-baseline.json` 讀進模型上下文。
