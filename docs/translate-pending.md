# 翻譯待處理批次

以下指令都在專案根目錄執行。先指定同一版本的英文目錄及分派給你的批次檔案；將 `pending/batch-001.json` 換成實際路徑：

```bash
. pending/update.env   # prepare_update.sh 產生：EN、CHROME 指向 pending/source/ 的版本快照
BATCH='pending/batch-001.json'
cat docs/translation-prompt.md
```

1. **先讀翻譯提示詞。** 把 `docs/translation-prompt.md` 的常用術語帶入每批翻譯，遇到未列的詞再查 `docs/zh-TW-glossary.md`。
2. 開啟批次，逐條閱讀 `entries` 的 `en`、`status` 及既有譯文。只填寫或修改 `zh`，不得改動 `key`、`en`、`status`、`previous_en`、`previous_zh`、`en_source` 或條目順序。
3. `new` 條目依 `en` 翻譯；`changed` 條目先從 `previous_zh` 出發，對照 `previous_en` 與目前 `en` 的差異，再調整成符合新英文的譯文。不要直接沿用已不符合原文的舊譯。
4. 保留目前 `en` 中所有插值與佔位符（例如 `{{name}}`）、HTML 標籤、快速鍵符號（例如 ⌘、⇧）及反引號程式碼，文字與符號須逐字相同。`changed` 條目若原文改了插值，應以新 `en` 為準。
5. 按鈕、選單及標題要簡短。中文與英文、數字之間加半形空格，中文字之間不加空格，使用全形中文標點。不要自行縮寫或改動產品名稱。
6. 不確定的詞先保留英文，列進交付報告末尾的「待確認」，附 `key`、原文及疑問，不要猜測。完全尚未翻譯的條目保留空字串 `zh`。
7. 以 UTF-8 儲存，維持 JSON 兩格縮排、中文不轉成 Unicode 跳脫序列（`ensure_ascii=False`、`indent=2`），檔尾保留換行。
8. 執行下列檢查，修正每一項違規後重新執行，直到結束碼為 0。檢查器只檢查非空 `zh`；零違規不代表整份批次都已翻譯，交付前另行確認未完成條目。

```bash
python3 scripts/check_glossary.py --batch "$BATCH"
# 需要機器可讀結果時：
python3 scripts/check_glossary.py --batch "$BATCH" --json
```

每項違規會列出 key、規則及摘錄；摘要包含總數與各規則數量。結束碼 1 表示有違規，2 表示輸入或使用方式有誤。規則以可機械判斷的禁用詞為主；一般 context、relay、技能介紹等語意仍須依術語表人工確認。proxy 與 agent 同句時「代理」可能指 proxy，檢查器不報這個詞，仍須人工辨別；「智慧體」不適用此例外。程式碼、插值與 HTML 標籤內容不做術語替換，檢查器也不驗證它們是否被刪改。

**不要自己合併。** 可能有好幾個 agent 同時在翻不同批次，`locales/zh-TW.json` 只由協調者統一合併，避免互相覆蓋。翻譯 agent 交付的只有填好 `zh` 的批次檔。

協調者收齊批次後，用同一版英文目錄依序執行：

```bash
python3 scripts/sync_catalog.py apply --en "$EN" --chrome "$CHROME" --prune --in pending/batch-001.json --in pending/batch-002.json
python3 scripts/check_glossary.py --pack --en "$EN"
python3 scripts/check_translation.py --base-ref origin/main
python3 scripts/validate.py "$EN" "$CHROME"
```

`apply` 會略過英文已變更、插值不一致或超過 8,192 字元的條目，並逐條列出原因；被略過的條目要退回給翻譯 agent 重做。

`check_translation.py` 使用 repo 內的兩份語言檔，逐項回報新增錯誤與爭議詞警告。新增錯誤須修正後重跑。遇到同一原文的多種譯法或疑似漏句，先對照介面語境與完整原文。若情境確實需要例外，在 PR 中交由維護者確認。

逐 key 例外有兩份清單，都要寫理由：保留原文的條目列在 `scripts/translation-retained-english.json`（譯文既非中文也不同於原文時，例如 HTML 語言代碼，另以 `target` 指定）；同一原文因語境不同而譯法不同的條目列在 `scripts/translation-consistency-exemptions.json`。原文或譯文一變動，例外就失效。

既有問題登記在 `scripts/translation-baseline.json`。檢查器回報基準項目已無問題時，刪除該 key 底下對應的規則 ID。若該 key 已無規則 ID，移除整個 key。與 `origin/main` 比對時，基準只能縮小。警告保留原譯，附上 key 與原文供維護者判斷。規則與修法集中在 `scripts/translation-rules.json`。

交付報告應記錄批次路徑、完成與未完成條目數、檢查結果，並在最後列出「待確認」（沒有則寫「無」）。全包檢查若發現其他批次的既有問題，記錄 key 及規則並回報，不要擅自擴大修改範圍。

## 翻譯記憶

`sync_catalog.py diff` 會比對舊版基準。新增或變更條目的英文和某條舊英文完全相同、舊譯文只有一種、且通過術語與佔位符檢查時，直接沿用，寫進 `pending/reused.json`，不放進批次。為了避免短字串套錯語境（例如 `Previous` 是「上一頁」還是「先前版本」），另外要符合下列任一項：

- 英文超過三個單字
- 來源 key 已從新版消失，而且最後兩段（元件與名稱）相同，也就是確定是搬家

其餘情況照舊交給 AI；有舊譯文可參考時，批次條目會附 `candidates`。

`apply` 會自動套用 `pending/reused.json`，不必加 `--in`。要修改沿用的譯文，改這個檔案的 `zh` 後重跑 `apply`。

## 開工與收尾腳本

```bash
./scripts/start_update.sh                             # 檢查、建分支、產生批次
python3 scripts/finish_update.py --model <翻譯模型>   # 套用、檢查、版本號、commit、push、開 PR
```

這兩支腳本供自動化使用：收尾開出的 PR 沒有經過模型審查。人工或協調者流程要照下方「審查關卡」，不用 `finish_update.py`。

沒有條目需要 AI 時，`start_update.sh` 會自己收尾。不確定的譯法寫在 `pending/unsure.md`。檢查第一次沒過時不發布，修正後重跑；第二次仍沒過就開 draft PR。沿用清單會附在 PR 描述，放不下的部分另外留言。PR 建立後的步驟失敗時，重跑同一指令會依分支找回 PR 補完；建 PR 期間若出現較早的同步 PR，會關掉自己剛開的那個。

限制：發布步驟用 git 共用目錄的檔案鎖排隊，只管得到同一台機器、同一個 clone 的各個 worktree。不同機器或不同 clone 同時執行時，靠建 PR 後的重查收斂，可能短暫出現兩張 PR。

## 審查關卡

適用人工或協調者流程。Orca 自動化依主人 2026-12-11 的決定不做模型審查。

`apply` 與全包檢查通過後，**開 PR 之前**必須交給另一位 agent 審查，流程見 `docs/review-pending.md`。翻譯 agent 不得審查自己翻的批次。審查報告要放進 PR 描述。
