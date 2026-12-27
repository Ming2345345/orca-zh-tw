#!/bin/bash
# 同步的開工：確認需要更新、建立同步分支並產生批次；沒有條目需要 AI 翻譯時直接收尾開 PR。
# 在 orca-zh-tw 的工作目錄（或 worktree）根目錄執行，用法 ./scripts/start_update.sh。
# 結束碼：0 有批次待翻譯，或已自動收尾開好 PR；3 不需要更新（安全略過）；其他為失敗。
set -euo pipefail

# 包在函式裡：prepare_update.sh 切分支會換掉這個檔案，要先整支讀完。
main() {
  . "$(dirname "$0")/sync_lib.sh"
  local app="${ORCA_APP:-/Applications/Orca.app}" repo="${ORCA_ZH_TW_REPO:-$HOME/Desktop/orca-zh-tw}"
  local installed synced prs
  installed=$(defaults read "$app/Contents/Info.plist" CFBundleShortVersionString) || exit 2
  is_version "$installed" || { echo "Orca 版本格式不對：「${installed}」"; exit 2; }
  synced=$(main_version .) || exit 2
  if ! version_gt "$installed" "$synced"; then
    echo "origin/main 已同步到 Orca ${synced}（本機 ${installed}），不需要更新"
    exit 3
  fi
  if ! /usr/bin/grep -Fqx "# orca-zh-tw: opencode-precheck" "$repo/scripts/orca_update_check.sh" 2>/dev/null; then
    echo "本機 checkout 的 precheck 尚未更新，略過這次同步"
    exit 3
  fi
  # 手動啟動不跑 precheck：先擋掉開著的同步 PR，免得翻完才發現不能發布。
  prs=$(open_sync_prs) || exit 2
  if [ -n "$prs" ]; then
    echo "同步 PR 還開著：${prs}，不需要更新"
    exit 3
  fi

  ./scripts/prepare_update.sh "$installed"
  if compgen -G "pending/batch-*.json" >/dev/null; then
    echo "下一步：依 docs/translation-prompt.md 填好上列批次的 zh，再執行 python3 scripts/finish_update.py --model <你的模型>"
  else
    echo "沒有條目需要 AI 翻譯，直接收尾"
    python3 scripts/finish_update.py --no-ai
  fi
  exit
}

main "$@"
