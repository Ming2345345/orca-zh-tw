"""start_update.sh 與 finish_update.py 的端到端測試。

git 用暫存的本機 remote，gh 是假的；不會碰到真的 GitHub。
"""
import fcntl
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_orca_update_check import INSTALLED, SYNCED, commit_all, git, make_repo, write_plist

ROOT = Path(__file__).resolve().parents[1]

FAKE_GH = r"""#!/bin/bash
echo "$*" >> "$FAKE_LOG/gh.args"
case "$1 $2" in
  "pr list")
    case "$*" in
      *"--head "*) if [ -f "$FAKE_LOG/created" ]; then
          jq -n --arg head "$(git branch --show-current)" '[{number:99, url:"https://github.com/Ming2345345/orca-zh-tw/pull/99", state:"OPEN", isCrossRepository:false, headRefName:$head, baseRefName:"main"}]'
        elif [ -f "$FAKE_LOG/head.json" ]; then cat "$FAKE_LOG/head.json"
        else echo '[]'; fi ;;
      *) if [ -f "$FAKE_LOG/created" ] && [ -f "$FAKE_LOG/race.json" ]; then cat "$FAKE_LOG/race.json"
        else cat "$FAKE_LOG/prs.json"; fi ;;
    esac ;;
  "pr view")
    if [ -f "$FAKE_LOG/comment.body" ]; then jq -Rsc '{comments: [{body: .}]}' "$FAKE_LOG/comment.body"
    else echo '{"comments":[]}'; fi ;;
  "pr close") ;;
  "pr create"|"pr comment")
    if [ "$2" = comment ] && [ -f "$FAKE_LOG/fail-comment" ]; then echo "HTTP 502" >&2; exit 1; fi
    if [ "$2" = create ] && [ -f "$FAKE_LOG/fail-create" ]; then echo "HTTP 502" >&2; exit 1; fi
    [ "$2" = create ] && touch "$FAKE_LOG/created"
    all=("$@")
    for ((i = 0; i < ${#all[@]}; i++)); do
      [ "${all[i]}" = "--body-file" ] && cat "${all[i+1]}" >> "$FAKE_LOG/$2.body"
    done
    echo "https://github.com/Ming2345345/orca-zh-tw/pull/99" ;;
  *) echo "fake gh: 非預期指令：$*" >&2; exit 64 ;;
esac
"""


@unittest.skipUnless(shutil.which("defaults") and shutil.which("jq"), "需要 macOS 的 defaults 與 jq")
class UpdateFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.log = self.root / "log"
        self.log.mkdir()
        (self.log / "prs.json").write_text("[]")
        self.app = self.root / "Orca.app"
        write_plist(self.app, INSTALLED)
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        (bin_dir / "gh").write_text(FAKE_GH)
        (bin_dir / "gh").chmod(0o755)
        self.env = {
            "PATH": f"{bin_dir}:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(self.root), "LANG": "zh_TW.UTF-8",
            "FAKE_LOG": str(self.log), "ORCA_APP": str(self.app), "ORCA_SRC": str(self.root / "src"),
            "ORCA_ZH_TW_REPO": str(self.root / "work"), "ORCA_ZH_TW_PUSH_URL": str(self.root / "origin.git"),
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
        }

    def build(self, english):
        """語言包有一條 old.save；english 是新版 Orca 的英文目錄。"""
        self.origin, self.work = make_repo(self.root, SYNCED)
        shutil.copytree(ROOT / "scripts", self.work / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        (self.work / "scripts" / "translation-baseline.json").write_text("{}\n")
        (self.work / "locales" / "zh-TW.json").write_text('{"old": {"save": "儲存"}}\n')
        (self.work / "locales" / "en-baseline.json").write_text('{"old": {"save": "Save"}}\n')
        (self.work / "orca-plugin.json").write_text('{\n  "version": "1.2.0"\n}\n')
        (self.work / "tests").mkdir()
        (self.work / "tests" / "__init__.py").write_text("")
        (self.work / "tests" / "test_ok.py").write_text(
            "import unittest\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n")
        (self.work / ".gitignore").write_text("pending/\n__pycache__/\n")
        commit_all(self.work, "pack")
        git("push", "-q", "origin", "main", cwd=self.work)

        src, src_origin = self.root / "src", self.root / "src.git"
        git("init", "-q", "--bare", str(src_origin))
        git("init", "-q", "-b", "main", str(src))
        en = src / "src" / "renderer" / "src" / "i18n" / "locales" / "en.json"
        en.parent.mkdir(parents=True)
        en.write_text(json.dumps(english))
        chrome = src / "src" / "shared" / "plugins" / "plugin-translatable-chrome.ts"
        chrome.parent.mkdir(parents=True)
        chrome.write_text("'auto.components.settings.plugin.allowed'")
        commit_all(src, "src")
        git("tag", f"v{INSTALLED}", cwd=src)
        git("remote", "add", "origin", str(src_origin), cwd=src)
        git("push", "-q", "--tags", "origin", "main", cwd=src)

    def run_in_work(self, *command):
        result = subprocess.run(command, cwd=self.work, env=self.env, capture_output=True, text=True, timeout=120)
        return result.returncode, result.stdout + result.stderr

    def start(self):
        return self.run_in_work("bash", "scripts/start_update.sh")

    def finish(self, *extra):
        return self.run_in_work("python3", "scripts/finish_update.py",
                                *(extra or ("--model", "claude-sonnet-5-6")))

    def fill(self, zh):
        path = self.work / "pending" / "batch-001.json"
        batch = json.loads(path.read_text())
        for entry in batch["entries"]:
            entry["zh"] = zh
        path.write_text(json.dumps(batch, ensure_ascii=False))

    def gh_args(self):
        return (self.log / "gh.args").read_text()

    def pushed(self, path):
        branch = git("branch", "--show-current", cwd=self.work).strip()
        return git("show", f"{branch}:{path}", cwd=self.origin)

    def ready(self):
        self.build({"new": {"open": "Open file"}})
        self.assertEqual(self.start()[0], 0)
        self.fill("開啟檔案")

    def test_push_refspec_config_and_staged_files_stay_out(self):
        self.ready()
        branch = git("branch", "--show-current", cwd=self.work).strip()
        main = git("rev-parse", "main", cwd=self.origin)
        git("config", "remote.origin.push", f"refs/heads/{branch}:refs/heads/main", cwd=self.work)
        (self.work / "stray.txt").write_text("secret\n")
        git("add", "stray.txt", cwd=self.work)
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertEqual(git("rev-parse", "main", cwd=self.origin), main)
        self.assertNotIn("stray.txt", git("ls-tree", "-r", "--name-only", branch, cwd=self.origin))
        self.assertIn("A  stray.txt", git("status", "--porcelain", cwd=self.work))

    def test_unrelated_commit_on_branch_blocks_publish(self):
        self.ready()
        (self.work / "stray.txt").write_text("x\n")
        commit_all(self.work, "stray")
        code, out = self.finish()
        self.assertEqual(code, 2, out)
        self.assertIn("stray.txt", out)
        self.assertNotIn("pr create", self.gh_args())

    def test_wrong_push_destination_blocks_publish(self):
        self.ready()
        other = self.root / "other.git"
        git("init", "-q", "--bare", str(other))
        git("config", "remote.origin.pushurl", str(other), cwd=self.work)
        code, out = self.finish()
        self.assertEqual(code, 2, out)
        self.assertIn("push 目的地", out)
        self.assertEqual(git("branch", "--list", cwd=other), "")

    def test_input_snapshot_ignores_shared_source_changes(self):
        self.build({"new": {"open": "Open file"}})
        head = git("rev-parse", "HEAD", cwd=self.root / "src")
        self.assertEqual(self.start()[0], 0)
        en = self.root / "src" / "src" / "renderer" / "src" / "i18n" / "locales" / "en.json"
        en.write_text('{"other": "Different version"}')
        self.fill("開啟檔案")
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(self.pushed("locales/en-baseline.json")), {"new": {"open": "Open file"}})
        self.assertEqual(git("rev-parse", "HEAD", cwd=self.root / "src"), head)

    def test_later_duplicate_pr_closes_itself(self):
        self.ready()
        (self.log / "race.json").write_text(json.dumps([
            {"number": n, "headRefName": "auto/orca-v9", "baseRefName": "main", "isCrossRepository": False}
            for n in (98, 99)]))
        code, out = self.finish()
        self.assertEqual(code, 3, out)
        self.assertIn("pr close", self.gh_args())

    def test_failed_comment_is_completed_on_rerun(self):
        self.ready()
        (self.work / "pending" / "reused.json").write_text(json.dumps({"entries": [
            {"key": "new.open", "en": "Open file", "zh": "開啟檔案", "reused_from": ["x"]}] * 1500}))
        (self.log / "fail-comment").touch()
        code, out = self.finish()
        self.assertEqual(code, 2, out)
        self.assertIn("PR 已建立：https://github.com/Ming2345345/orca-zh-tw/pull/99", out)
        self.assertIn("收尾指令（失敗時重跑）：python3 scripts/finish_update.py --model claude-sonnet-5-6", out)
        (self.log / "fail-comment").unlink()
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertIn("orca-sync-reused 1/", (self.log / "comment.body").read_text())
        self.assertEqual(self.gh_args().count("pr create"), 1)
        self.assertFalse((self.work / "pending" / "reused.json").exists())
        posted = self.gh_args().count("pr comment")
        self.assertEqual(self.finish()[0], 0)
        self.assertEqual(self.gh_args().count("pr comment"), posted)

    def test_merge_commit_blocks_publish(self):
        self.ready()
        branch = git("branch", "--show-current", cwd=self.work).strip()
        git("checkout", "-q", "-b", "side", cwd=self.work)
        git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "side",
            cwd=self.work)
        git("checkout", "-q", branch, cwd=self.work)
        git("-c", "user.name=t", "-c", "user.email=t@example.com", "merge", "-q", "--no-ff", "--no-commit", "side",
            cwd=self.work)
        (self.work / "stray.txt").write_text("only in merge\n")
        git("add", "stray.txt", cwd=self.work)
        git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "merge", cwd=self.work)
        code, out = self.finish()
        self.assertEqual(code, 2, out)
        self.assertIn("merge commit", out)
        self.assertEqual(git("branch", "--list", "auto/*", cwd=self.origin), "")
        self.assertNotIn("pr create", self.gh_args())

    def test_pr_against_other_base_is_not_resumed(self):
        self.ready()
        branch = git("branch", "--show-current", cwd=self.work).strip()
        (self.log / "head.json").write_text(json.dumps([{
            "number": 5, "url": "https://github.com/Ming2345345/orca-zh-tw/pull/5", "state": "OPEN",
            "isCrossRepository": False, "headRefName": branch, "baseRefName": "dev"}]))
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertIn("pr create", self.gh_args())
        self.assertIn(f"--head {branch} --base main", self.gh_args())

    def test_version_in_env_is_never_evaluated(self):
        self.ready()
        env = self.work / "pending" / "update.env"
        env.write_text(env.read_text().replace(f"VERSION={INSTALLED}", "VERSION=x[$(touch pwned)]"))
        code, out = self.finish()
        self.assertEqual(code, 2, out)
        self.assertFalse((self.work / "pwned").exists())

    def test_all_reused_comment_failure_prints_no_ai_rerun(self):
        self.build({"moved": {"old": {"save": "Save"}}})
        (self.log / "fail-create").touch()
        code, out = self.start()
        self.assertEqual(code, 2, out)
        self.assertIn("收尾指令（失敗時重跑）：python3 scripts/finish_update.py --no-ai", out)

    def test_publish_waits_for_the_lock(self):
        self.ready()
        with open(self.work / ".git" / "orca-zh-tw-publish.lock", "w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            process = subprocess.Popen(["python3", "scripts/finish_update.py", "--model", "m"], cwd=self.work,
                                       env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.addCleanup(process.kill)
            with self.assertRaises(subprocess.TimeoutExpired):
                process.wait(timeout=8)
            self.assertNotIn("pr create", self.gh_args())
        self.assertEqual(process.wait(timeout=60), 0)
        self.assertIn("pr create", self.gh_args())

    def test_all_reused_publishes_without_ai(self):
        self.build({"moved": {"old": {"save": "Save"}}})
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertIn("沒有條目需要 AI 翻譯", out)
        self.assertEqual(json.loads(self.pushed("locales/zh-TW.json")), {"moved": {"old": {"save": "儲存"}}})
        self.assertEqual(self.pushed("locales/orca-version.txt").strip(), INSTALLED)
        self.assertIn('"1.3.0"', self.pushed("orca-plugin.json"))
        self.assertNotIn("--draft", self.gh_args())
        body = (self.log / "create.body").read_text()
        self.assertIn("` moved.old.save `：` Save ` → ` 儲存 `", body)
        self.assertIn("| 清除孤兒與保護文案 | 1 |", body)
        self.assertIn("沒有使用 AI", body)
        self.assertNotIn("Claude Code", body)

    def test_translated_batch_publishes(self):
        self.build({"moved": {"old": {"save": "Save"}}, "new": {"open": "Open file"}})
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertIn("finish_update.py", out)
        code, out = self.finish()
        self.assertEqual(code, 1, out)
        self.assertIn("還有 1 條沒有翻譯", out)
        self.assertNotIn("pr create", self.gh_args())
        self.fill("開啟檔案")
        (self.work / "pending" / "unsure.md").write_text("- new.open：待確認事項\n")
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertNotIn("--draft", self.gh_args())
        body = (self.log / "create.body").read_text()
        self.assertIn("翻譯模型：claude-sonnet-5-6", body)
        self.assertIn("沒有做模型審查", body)
        self.assertIn("待確認事項", body)
        self.assertIn("Co-Authored-By: claude-sonnet-5-6",
                      git("log", "-1", "--format=%B", cwd=self.work))

    def test_failed_check_retries_once_then_opens_draft(self):
        self.build({"new": {"open": "Open file"}})
        self.assertEqual(self.start()[0], 0)
        self.fill("打開文件")  # 違反術語：file 不可譯「文件」
        code, out = self.finish()
        self.assertEqual(code, 1, out)
        self.assertNotIn("pr create", self.gh_args())
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertIn("--draft", self.gh_args())
        body = (self.log / "create.body").read_text()
        self.assertTrue(body.startswith("## ⚠️ 檢查未通過"), body[:100])
        self.assertIn("term:file", body)

    def test_publish_guard_blocks_commit_and_push(self):
        self.build({"new": {"open": "Open file"}})
        self.assertEqual(self.start()[0], 0)
        self.fill("開啟檔案")
        (self.log / "prs.json").write_text(json.dumps([{
            "number": 7, "headRefName": "auto/orca-v9", "baseRefName": "main", "isCrossRepository": False}]))
        head = git("rev-parse", "HEAD", cwd=self.work)
        code, out = self.finish()
        self.assertEqual(code, 3, out)
        self.assertEqual(git("rev-parse", "HEAD", cwd=self.work), head)
        self.assertEqual(git("branch", "--list", "auto/*", cwd=self.origin), "")
        self.assertNotIn("pr create", self.gh_args())

    def test_start_skips_when_sync_pr_is_open(self):
        self.build({"new": {"open": "Open file"}})
        (self.log / "prs.json").write_text(json.dumps([{
            "number": 7, "headRefName": "auto/orca-v9", "baseRefName": "main", "isCrossRepository": False}]))
        code, out = self.start()
        self.assertEqual(code, 3, out)
        self.assertEqual(git("branch", "--show-current", cwd=self.work).strip(), "main")


if __name__ == "__main__":
    unittest.main()
