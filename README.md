# Orca 繁體中文（台灣，保留開發用詞）

Orca 自 1.4.244 起內建繁體中文。要使用內建譯法，直接到 **設定 → 外觀 → 語言**，選擇 **繁體中文（台灣）**。[Orca 1.4.244 發行說明](https://github.com/stablyai/orca/releases/tag/v1.4.244)

如果你習慣在繁中介面裡看到 agent、worktree、commit、branch 等英文開發用詞，可以安裝本語言包，使用這套替代譯法。本語言包需要 Orca 1.4.269 或更新版本。

## 安裝

可透過 Git URL 直接安裝，或加入 marketplace 來源。

**A. 以 Git URL 直接安裝**

1. 開啟 Orca 的 **設定 → 外掛（Plugins）→ 安裝外掛（Install plugin）**，切到 **Git URL**。
2. 輸入以下 URL。保留 `#main` 以安裝此分支的版本，省略時 Orca 可能會選到較舊的版本標籤。
   ```
   https://github.com/Ming2345345/orca-zh-tw.git#main
   ```
3. 確認安裝，並確認語言包已啟用。

**B. 加入 marketplace 來源（之後可在 Orca 內更新）**

1. 開啟 **設定 → 外掛（Plugins）→ 管理來源（Manage sources）**，填寫以下設定。
   - Git URL：`https://github.com/Ming2345345/orca-zh-tw.git`
   - Git ref（Git 參照）：`main`
2. 在 marketplace 找到 **繁體中文（台灣）** 並安裝、啟用。

安裝後到 **設定 → 外觀 → 語言**，選擇 **繁體中文（台灣，保留開發用詞）**。要切回內建譯法，在同一選單選擇 **繁體中文（台灣）**。

## 用詞原則

台灣開發者慣用的技術詞保留英文，一般介面用語使用台灣中文。

| 保留英文 | 使用中文 |
|---|---|
| agent、worktree、session、repo、PR、MR、commit、branch、diff、hook、token、prompt、rebase、checkout、stage、stash、artifact、callback、plugin、clone、rollback、Issue | 終端機、工作區、遠端、分頁、設定、檔案、資料夾、埠、代理（僅指 proxy）、快速鍵（keyboard shortcut）、捷徑（shortcut） |

中文句子裡的英文與數字前後加半形空格，標點使用全形。

## 涵蓋範圍

- 目前以 Orca 1.4.321 的英文介面字串為翻譯基準。
- 安全對話框等受 Orca 保護的文案，使用此語言包時會顯示英文。
- Orca 新增的字串在語言包補譯前會顯示英文。

## 製作方式

1. 以 Orca 內建簡體中文 catalog 為底稿，經 OpenCC `s2twp` 轉為台灣繁體。
2. 依上方用詞表將技術詞還原為英文；替換前先比對英文原文，避免誤換（例如只有英文為 agent 時，才把「代理」換成 agent）。
3. 以英文原文為準，由 AI 分批逐條校對：修正誤譯、大陸用語與歧義詞，並補齊簡體版缺漏的條目。
4. 後續同步 Orca 新版時，由 AI 依 `docs/translation-prompt.md` 翻譯新增與變更的字串（自動化目前使用 Antigravity 的 Gemini 模型，使用的模型記錄在各 PR）。同步結果沒有另做模型審查，品質靠程式檢查把關，再由維護者審查 PR。
5. 套用 Orca 內建語系的修正規則（品牌名、中英文之間空格），並依 Orca 的語言包規則以本專案的程式檢查，包括條目上限、保護路徑與插值。

歡迎透過 PR 提出翻譯修正。

## 原作者與授權

本專案由 Ming2345345 維護，分支自原作者 mark22013333 的 Orca 繁體中文（台灣）語言包。[原始專案](https://github.com/mark22013333/orca-zh-tw)

語言包採用 MIT 授權，原作者的版權聲明收錄於 [LICENSE](LICENSE)。翻譯所用的英文原文與簡體中文底稿來自 Orca，Orca 的 MIT 授權全文及 Lovecast Inc. 的版權聲明收錄於 [THIRD-PARTY-NOTICES](THIRD-PARTY-NOTICES)。
