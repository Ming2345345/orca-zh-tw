#!/usr/bin/env python3
"""同步的收尾：套用譯文、檢查、升版本號、commit、push、開 PR。

用法：python3 scripts/finish_update.py --model <翻譯模型>
在 prepare_update.sh 建立的同步分支上、填完 pending/batch-*.json 之後執行。
不確定的譯法寫在 pending/unsure.md，內容會放進 PR 的待確認清單。

檢查第一次沒過時不發布，修正後再跑同一指令；第二次仍沒過就開 draft PR 並寫明原因。
沒有使用 AI（--no-ai）時沒有東西可修，直接開 draft PR。
結束碼：0 已開 PR（含 draft）；1 需要修正或補翻後重跑；2 查不到資訊或指令失敗；3 別的 run 已經發布。
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from catalog_lib import flatten, read_json, write_json
from check_translation import (BASELINE, CONSISTENCY_EXEMPTIONS, RETAINED_ENGLISH, audit, load_rules,
                               read_baseline, read_consistency_exemptions)

ROOT = Path(__file__).resolve().parent.parent
PENDING = ROOT / "pending"
GH_REPO = "Ming2345345/orca-zh-tw"
# GitHub 的 PR 描述與留言上限是 65,536 字元，留一點餘裕。
BODY_LIMIT = 60000
PUBLISHED_FILES = (
    "locales/zh-TW.json", "locales/en-baseline.json", "locales/orca-version.txt", "orca-plugin.json",
    "scripts/translation-baseline.json", "scripts/translation-retained-english.json",
    "scripts/translation-consistency-exemptions.json",
)


class Abort(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def sh(*command):
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    return result.returncode, (result.stdout + result.stderr).strip()


def must(*command):
    code, output = sh(*command)
    if code:
        raise Abort(2, f"指令失敗（{code}）：{' '.join(command[:3])}\n{output}")
    return output


def read_env():
    path = PENDING / "update.env"
    if not path.is_file():
        raise Abort(2, "找不到 pending/update.env，請先執行 ./scripts/start_update.sh")
    env = dict(line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines() if "=" in line)
    branch = must("git", "branch", "--show-current")
    if not branch.startswith("auto/orca-v") or branch != env.get("BRANCH"):
        raise Abort(2, f"目前分支「{branch}」不是這次的同步分支「{env.get('BRANCH')}」")
    return env


def shrink_baseline():
    """移除已修正的基準項目（基準只能縮小），不新增任何項目。"""
    findings, _ = audit(
        flatten(read_json(ROOT / "locales/en-baseline.json")), flatten(read_json(ROOT / "locales/zh-TW.json")),
        load_rules(), retained_english=read_json(RETAINED_ENGLISH),
        consistency_exemptions=read_consistency_exemptions(read_json(CONSISTENCY_EXEMPTIONS)))
    old = read_baseline(read_json(BASELINE))
    if old <= findings:
        return
    kept = {}
    for key, rule_id in sorted(old & findings):
        kept.setdefault(key, []).append(rule_id)
    write_json(BASELINE, kept)


def run_checks(env, batches):
    """回傳 [(名稱, 是否通過, 輸出)]。"""
    en, chrome, python = env["EN"], env["CHROME"], sys.executable
    results = []

    def check(name, *command, passed=lambda code, output: code == 0):
        code, output = sh(python, *command)
        results.append((name, passed(code, output), output))

    inputs = [argument for path in batches for argument in ("--in", str(path))]
    check("套用譯文（略過 0）", "scripts/sync_catalog.py", "apply", "--en", en, "--chrome", chrome, "--prune", *inputs,
          passed=lambda code, output: code == 0 and re.search(r"略過 0，", output) is not None)
    check("apply_glossary.py", "scripts/apply_glossary.py", en)
    check("check_glossary.py --pack", "scripts/check_glossary.py", "--pack", "--en", en)
    try:
        shrink_baseline()
    except (OSError, ValueError, KeyError, TypeError) as error:
        results.append(("縮小檢查基準", False, str(error)))
    check("check_translation.py", "scripts/check_translation.py", "--base-ref", "origin/main")
    check("validate.py", "scripts/validate.py", en, chrome)
    check("單元測試", "-m", "unittest", "discover", "-s", "tests")
    with tempfile.TemporaryDirectory() as temp:
        code, output = sh(python, "scripts/sync_catalog.py", "diff", "--en", en, "--chrome", chrome,
                          "--out", str(Path(temp) / "left.json"))
        left = None if code else read_json(Path(temp) / "diff-summary.json")
    results.append(("沒有漏掉的條目", bool(left) and left["new"] + left["changed"] == 0, output))
    return results


def code_span(text):
    """單行的 inline code：避免譯文裡的 @、HTML 或 Markdown 在 PR 上被解讀。"""
    text = text.replace("\r", "").replace("\n", "⏎")
    fence = "`"
    while fence in text:
        fence += "`"
    return f"{fence} {text} {fence}"


def reused_lines():
    path = PENDING / "reused.json"
    if not path.is_file():
        return []
    # 從語言包取值：apply_glossary 或人工修正後的才是實際發布的譯文。
    pack = flatten(read_json(ROOT / "locales/zh-TW.json"))
    return [f"- {code_span(e['key'])}：{code_span(e['en'])} → {code_span(pack.get(e['key'], e['zh']))}"
            for e in read_json(path)["entries"]]


def chunks(lines, first_limit, limit=BODY_LIMIT):
    """按整行分段；第一段用 first_limit。"""
    result, current, size = [], [], 0
    for line in lines:
        line = line[:limit]
        if size + len(line) + 1 > (first_limit if not result else limit):
            result.append(current)
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    result.append(current)
    return result


def build_body(version, counts, results, model, lines):
    """回傳 (PR 描述, 放不下而要另外留言的沿用清單)。"""
    failed = [(name, output) for name, passed, output in results if not passed]
    parts = []
    if failed:
        parts.append("## ⚠️ 檢查未通過，以 draft 開出")
        parts += [f"### {name}\n\n~~~~text\n{output[-3000:]}\n~~~~" for name, output in failed]
    parts.append(f"同步 Orca v{version}。\n\n| 項目 | 數量 |\n|---|---|\n| 新增 | {counts['new']} |\n"
                 f"| 變更 | {counts['changed']} |\n| 清除孤兒與保護文案 | {counts['removed']} |\n"
                 f"| 其中沿用舊譯文（未經 AI） | {len(lines)} |")
    parts.append(f"翻譯模型：{model}。沒有做模型審查，品質由下列程式檢查把關。")
    parts.append("## 檢查結果\n\n" + "\n".join(f"- {name}：{'通過' if passed else '**失敗**'}"
                                            for name, passed, _ in results))
    unsure = PENDING / "unsure.md"
    text = unsure.read_text(encoding="utf-8").strip() if unsure.is_file() else ""
    parts.append("## 待確認清單\n\n" + (text[:10000] or "無"))
    footer = "🤖 Generated with [Claude Code](https://claude.com/claude-code)" if "claude" in model.lower() else ""
    body = "\n\n".join(parts)
    rest = []
    if lines:
        first, *rest = chunks(lines, max(BODY_LIMIT - len(body), 0))
        note = "清單較長，其餘見下方留言。\n\n" if rest else ""
        body += "\n\n## 沿用舊譯文清單\n\n" + note + "\n".join(first)
    return "\n\n".join(filter(None, (body, footer))), ["\n".join(part) for part in rest]


def bump_version(version):
    (ROOT / "locales/orca-version.txt").write_text(version + "\n", encoding="utf-8")
    # 以 origin/main 的版本為準，重跑才不會連升兩次。
    major, minor, _ = json.loads(must("git", "show", "origin/main:orca-plugin.json"))["version"].split(".")
    path = ROOT / "orca-plugin.json"
    text, count = re.subn(r'("version"\s*:\s*)"[^"]*"', rf'\g<1>"{major}.{int(minor) + 1}.0"',
                          path.read_text(encoding="utf-8"), count=1)
    if not count:
        raise Abort(2, "orca-plugin.json 沒有 version 欄位")
    path.write_text(text, encoding="utf-8")


def finish(args):
    env = read_env()
    version, branch = env["VERSION"], env["BRANCH"]
    batches = sorted(PENDING.glob("batch-*.json"))
    empty = [e["key"] for path in batches for e in read_json(path)["entries"] if not e.get("zh", "").strip()]
    if empty:
        raise Abort(1, f"還有 {len(empty)} 條沒有翻譯（例如 {'、'.join(empty[:5])}），填完再跑；沒有發布任何東西")
    summary = read_json(PENDING / "diff-summary.json")
    must("git", "fetch", "-q", "origin")

    results = run_checks(env, batches)
    for name, passed, output in results:
        print(f"{'通過' if passed else '失敗'}：{name}")
        if not passed:
            print(output[-3000:])
    failed = not all(passed for _, passed, _ in results)
    marker = PENDING / "finish-attempted"
    if failed and not args.no_ai and not marker.exists():
        marker.touch()
        raise Abort(1, "檢查未通過。修正 pending/ 裡的批次（沿用的條目改 pending/reused.json）後，"
                       "再跑一次同一指令；第二次仍未通過會開 draft PR。")

    code, output = sh("bash", "scripts/publish_guard.sh", version)
    print(output)
    if code:
        raise Abort(3 if code == 3 else 2, "不發布。")

    bump_version(version)
    old = flatten(json.loads(must("git", "show", "origin/main:locales/zh-TW.json")))
    removed = len(old.keys() - flatten(read_json(ROOT / "locales/zh-TW.json")).keys())
    counts = dict(new=summary["new"], changed=summary["changed"], removed=removed)
    model = "沒有使用 AI（全部沿用或只有清理）" if args.no_ai else args.model
    body, comments = build_body(version, counts, results, model, reused_lines())

    must("git", "add", "--", *(path for path in PUBLISHED_FILES if (ROOT / path).exists()))
    if sh("git", "diff", "--cached", "--quiet")[0]:
        message = (f"feat: 同步 Orca v{version}（新增 {counts['new']}、變更 {counts['changed']}、"
                   f"清除孤兒 {removed}）")
        if "claude" in model.lower():
            message += f"\n\nCo-Authored-By: {model} <noreply@anthropic.com>"
        must("git", "commit", "-q", "-m", message)
    must("git", "push", "-q", "-u", "origin", branch)
    body_file = PENDING / "pr-body.md"
    body_file.write_text(body, encoding="utf-8")
    url = must("gh", "pr", "create", "--repo", GH_REPO, "--base", "main", "--head", branch,
               "--title", f"同步 Orca v{version}", "--body-file", str(body_file),
               *(["--draft"] if failed else [])).splitlines()[-1]
    print(f"已開{' draft' if failed else ''} PR：{url}")
    for index, comment in enumerate(comments, 1):
        body_file.write_text(f"沿用舊譯文清單（續 {index}／{len(comments)}）\n\n{comment}", encoding="utf-8")
        must("gh", "pr", "comment", url, "--repo", GH_REPO, "--body-file", str(body_file))
    # 留著的話，之後手動執行 apply 會再套一次舊內容。
    (PENDING / "reused.json").unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    who = parser.add_mutually_exclusive_group(required=True)
    who.add_argument("--model", help="翻譯用的模型名稱，寫進 PR 描述")
    who.add_argument("--no-ai", action="store_true", help="沒有任何條目需要 AI 翻譯")
    args = parser.parse_args(argv)
    try:
        finish(args)
    except Abort as error:
        print(error)
        return error.code
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
