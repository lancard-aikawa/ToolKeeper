"""掃除（docs/design.md §11）。本物の %TEMP% やキャッシュは触らず、一時フォルダの中に作って試す"""
import contextlib
import io
import os
import stat
import subprocess
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from toolkeeper import clean, cli, config, store

DAY = 86400


def _make(p: Path, age_days: float = 0, text: str = "x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    t = time.time() - age_days * DAY
    os.utime(p, (t, t))
    return p


def _age_dir(p: Path, age_days: float) -> None:
    t = time.time() - age_days * DAY
    os.utime(p, (t, t))


def _junction(link: Path, target: Path) -> None:
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)


class Folder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.root = self.base / "root"
        self.data = self.base / "data"
        self.root.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _cfg(self, **target):
        return {"clean": [{"name": "t", "path": str(self.root), "glob": "*", **target}]}

    def test_dry_run_lists_old_and_deletes_nothing(self):
        _make(self.root / "old" / "a.txt", 40, "12345")
        _age_dir(self.root / "old", 40)
        _make(self.root / "new" / "a.txt", 1)
        r, = clean.run(self._cfg(older_than_days=30), self.data, apply=False)
        self.assertEqual((r["found"], r["bytes"]), (1, 5))
        self.assertTrue((self.root / "old").exists())
        self.assertFalse((self.data / clean.HISTORY_FILE).exists())

    def test_folder_with_a_new_file_inside_is_kept(self):
        """古さは中のいちばん新しいファイルで決める（使っているフォルダは中の何かが新しい）"""
        _make(self.root / "mixed" / "old.txt", 40)
        _make(self.root / "mixed" / "deep" / "new.txt", 1)
        _age_dir(self.root / "mixed", 40)
        _make(self.root / "old.txt", 40)
        r, = clean.run(self._cfg(older_than_days=30), self.data, apply=True)
        self.assertEqual(r["removed"], 1)
        self.assertTrue((self.root / "mixed" / "deep" / "new.txt").exists())
        self.assertFalse((self.root / "old.txt").exists())

    def test_open_file_inside_keeps_the_folder(self):
        """名前を変えられない（中のファイルを開いている）物は飛ばす"""
        f = _make(self.root / "busy" / "sub" / "a.txt", 40)
        _age_dir(self.root / "busy" / "sub", 40)
        _age_dir(self.root / "busy", 40)
        with open(f, encoding="utf-8"):
            r, = clean.run(self._cfg(older_than_days=30), self.data, apply=True)
        self.assertEqual((r["removed"], r["kept"]), (0, 1))
        self.assertTrue(f.exists())
        self.assertTrue(r["ok"])

    def test_read_only_file_is_removed(self):
        f = _make(self.root / "ro" / "a.txt", 40)
        os.chmod(f, stat.S_IREAD)
        _age_dir(self.root / "ro", 40)
        r, = clean.run(self._cfg(older_than_days=30), self.data, apply=True)
        self.assertEqual(r["removed"], 1)
        self.assertFalse((self.root / "ro").exists())

    def test_junction_is_removed_but_its_target_is_kept(self):
        outside = self.base / "outside"
        keep = _make(outside / "precious.txt", 40)
        (self.root / "old").mkdir()
        _junction(self.root / "old" / "link", outside)
        _make(self.root / "old" / "a.txt", 40)
        # 作ったばかりのリンクは自身の時刻が新しく「古くない」ので、古さに関係なく消す every_days で試す
        r, = clean.run(self._cfg(every_days=1), self.data, apply=True)
        self.assertEqual(r["removed"], 1)
        self.assertFalse((self.root / "old").exists())
        self.assertTrue(keep.exists())

    def test_glob_does_not_go_through_a_junction(self):
        outside = self.base / "outside"
        keep = _make(outside / "s-1-2-3-4" / "a.txt", 40)
        _age_dir(outside / "s-1-2-3-4", 40)
        _junction(self.root / "proj", outside)
        r, = clean.run(self._cfg(glob="*/*-*-*-*-*", older_than_days=30), self.data, apply=True)
        self.assertEqual(r["found"], 0)
        self.assertTrue(keep.exists())

    def test_glob_selects_by_depth_and_name(self):
        old = _make(self.root / "proj" / "aaaa-b-c-d-e" / "f.txt", 40)
        _age_dir(old.parent, 40)
        other = _make(self.root / "proj" / "notes" / "f.txt", 40)
        _age_dir(other.parent, 40)
        r, = clean.run(self._cfg(glob="*/*-*-*-*-*", older_than_days=30), self.data, apply=True)
        self.assertEqual(r["removed"], 1)
        self.assertFalse(old.parent.exists())
        self.assertTrue(other.exists())

    def test_exclude_keeps_matching_entries(self):
        """%TEMP% の claude は scratchpad の決まりに任せ、temp の決まりでは消さない"""
        keep = _make(self.root / "Claude" / "proj" / "a.txt", 40)
        for p in (keep.parent, keep.parent.parent):
            _age_dir(p, 40)
        _make(self.root / "claudeX.tmp", 40)
        r, = clean.run(self._cfg(older_than_days=7, exclude=["claude"]), self.data, apply=True)
        self.assertEqual(r["removed"], 1)
        self.assertTrue(keep.exists())
        self.assertFalse((self.root / "claudeX.tmp").exists())

    def test_exclude_must_be_a_list_of_names(self):
        _make(self.root / "old.txt", 40)
        r, = clean.run(self._cfg(older_than_days=7, exclude="claude"), self.data, apply=True)
        self.assertFalse(r["ok"])
        self.assertTrue((self.root / "old.txt").exists())

    def test_every_days_removes_all_then_waits(self):
        _make(self.root / "a" / "x.txt", 0)
        now = store.now()
        r, = clean.run(self._cfg(every_days=30), self.data, apply=True, now=now)
        self.assertEqual(r["removed"], 1)
        _make(self.root / "b" / "x.txt", 0)
        r, = clean.run(self._cfg(every_days=30), self.data, apply=True, now=now + timedelta(days=10))
        self.assertIn("次は", r["skipped"])
        self.assertTrue((self.root / "b").exists())
        # 週 1 回のタスクの時刻のずれ（数分早い）でも 30 日目に動く
        r, = clean.run(self._cfg(every_days=30), self.data, apply=True, now=now + timedelta(days=30, minutes=-5))
        self.assertEqual(r["removed"], 1)

    def test_path_longer_than_260_is_removed(self):
        deep = clean._long(self.root / "old")
        for _ in range(8):
            deep = os.path.join(deep, "d" * 40)
        os.makedirs(deep)
        with open(os.path.join(deep, "a.txt"), "w", encoding="utf-8") as f:
            f.write("x")
        self.assertGreater(len(deep), 300)
        r, = clean.run(self._cfg(every_days=1), self.data, apply=True)
        self.assertEqual((r["removed"], r["stuck"]), (1, 0))
        self.assertFalse((self.root / "old").exists())

    def test_stuck_entry_gets_its_name_back_and_is_not_a_failure(self):
        _make(self.root / "locked" / "a.txt", 40)
        _age_dir(self.root / "locked", 40)
        with mock.patch.object(clean, "_remove_tree", return_value=["x: アクセスが拒否されました。"]):
            r, = clean.run(self._cfg(older_than_days=30), self.data, apply=True)
        self.assertEqual((r["removed"], r["stuck"]), (0, 1))
        self.assertTrue(r["ok"])
        self.assertEqual([p.name for p in self.root.iterdir()], ["locked"])
        self.assertIn("アクセス", (self.data / clean.HISTORY_FILE).read_text(encoding="utf-8"))
        self.assertEqual(clean.last_run(self.data)["failed"], 0)

    def test_leftover_with_the_mark_is_removed_next_time(self):
        # 途中まで消したのでフォルダの時刻は新しい。それでも拾う
        _make(self.root / "x.tmp.tk-clean-123" / "a.txt", 0)
        r, = clean.run(self._cfg(older_than_days=30), self.data, apply=True)
        self.assertEqual(r["removed"], 1)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_dry_run_does_not_advance_every_days(self):
        _make(self.root / "a" / "x.txt", 0)
        clean.run(self._cfg(every_days=30), self.data, apply=False)
        r, = clean.run(self._cfg(every_days=30), self.data, apply=False)
        self.assertEqual(r["found"], 1)

    def test_disabled_target_is_skipped(self):
        _make(self.root / "a.txt", 40)
        r, = clean.run(self._cfg(older_than_days=30, enabled=False), self.data, apply=True)
        self.assertIn("enabled", r["skipped"])
        self.assertTrue((self.root / "a.txt").exists())

    def test_missing_folder_is_skipped(self):
        r, = clean.run({"clean": [{"name": "t", "path": str(self.base / "none"), "older_than_days": 1}]},
                       self.data, apply=True)
        self.assertIn("ありません", r["skipped"])

    def test_history_and_last_run(self):
        _make(self.root / "a.txt", 40)
        clean.run(self._cfg(older_than_days=30), self.data, apply=True)
        last = clean.last_run(self.data)
        self.assertEqual(last["failed"], 0)
        self.assertIsNotNone(store.parse_time(last["last"]))


class Refuse(unittest.TestCase):
    def test_roots_are_refused(self):
        for p in ["C:\\", "%USERPROFILE%", "~", "%LOCALAPPDATA%", "%SystemRoot%", "%ProgramFiles%\\"]:
            with self.subTest(p), self.assertRaises(clean.BadTarget):
                clean.expand(p)

    def test_unexpanded_and_relative_are_refused(self):
        for p in ["%NO_SUCH_VAR_TK%\\x", "relative\\dir"]:
            with self.subTest(p), self.assertRaises(clean.BadTarget):
                clean.expand(p)

    def test_refused_target_is_a_failure_and_others_still_run(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "root"
            _make(root / "a.txt", 40)
            cfg = {"clean": [{"name": "bad", "path": "%USERPROFILE%", "older_than_days": 30},
                             {"name": "good", "path": str(root), "older_than_days": 30}]}
            bad, good = clean.run(cfg, Path(d) / "data", apply=True)
            self.assertFalse(bad["ok"])
            self.assertEqual(good["removed"], 1)

    def test_dotdot_glob_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            r, = clean.run({"clean": [{"name": "t", "path": d, "glob": "../*", "older_than_days": 1}]},
                           Path(d) / "data", apply=False)
        self.assertFalse(r["ok"])


class Command(unittest.TestCase):
    def _run(self, target, which, run, apply=True):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(clean.shutil, "which", which), \
                mock.patch.object(clean.subprocess, "run", run):
            return clean.run({"clean": [{"name": "c", **target}]}, Path(d), apply=apply)[0]

    def test_missing_tool_is_skipped(self):
        r = self._run({"run": [["uv", "cache", "prune"]]}, lambda n: None, mock.Mock())
        self.assertIn("入っていません", r["skipped"])

    def test_dry_run_runs_nothing(self):
        run = mock.Mock()
        r = self._run({"run": [["uv", "cache", "prune"]]}, lambda n: "C:\\uv.exe", run, apply=False)
        self.assertEqual(r["plan"], ["uv cache prune"])
        run.assert_not_called()

    def test_if_failure_skips(self):
        run = mock.Mock(return_value=subprocess.CompletedProcess([], 1, b"", b""))
        r = self._run({"if": ["docker", "info"], "run": [["docker", "image", "prune", "-f"]]},
                      lambda n: f"C:\\{n}.exe", run)
        self.assertIn("docker info", r["skipped"])
        self.assertEqual(run.call_count, 1)

    def test_success_keeps_tail_and_failure_stops(self):
        ok = subprocess.CompletedProcess([], 0, "1\n2\n3\n4\n5\nRemoved 9 files\n".encode(), b"")
        r = self._run({"run": [["uv", "cache", "prune"]]}, lambda n: "C:\\uv.exe", mock.Mock(return_value=ok))
        self.assertTrue(r["ok"])
        self.assertEqual(r["tail"][-1], "Removed 9 files")
        bad = subprocess.CompletedProcess([], 2, b"", "エラー".encode())
        run = mock.Mock(return_value=bad)
        r = self._run({"run": [["a"], ["b"]]}, lambda n: f"C:\\{n}.exe", run)
        self.assertFalse(r["ok"])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(r["tail"], ["エラー"])


class Defaults(unittest.TestCase):
    def test_every_default_is_valid_and_mcp_profiles_off(self):
        names = [t["name"] for t in config.DEFAULTS["clean"]]
        self.assertEqual(len(names), len(set(names)))
        for t in config.DEFAULTS["clean"]:
            with self.subTest(t["name"]):
                self.assertTrue(("path" in t) != ("run" in t))
                if "path" in t:
                    self.assertTrue(t.get("older_than_days") or t.get("every_days"))
        mcp = next(t for t in config.DEFAULTS["clean"] if t["name"] == "playwright-mcp-profiles")
        self.assertIs(mcp["enabled"], False)
        temp = next(t for t in config.DEFAULTS["clean"] if t["name"] == "temp")
        self.assertIn("claude", temp["exclude"])  # 7 日で scratchpad まで消さない

    def test_new_scratchpad_layout_is_covered(self):
        """新しい形の %TEMP%\\claude\\s\\<番号> も、古い形の <16 進>\\<セッション> も、どれかの既定の決まりに当たる"""
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            old = root / "0123456789abcdef" / "9b6ebd34-2766-4787-b9ef-ab5624f1ee91"
            new = root / "s" / "543008699272"
            keep = root / "bash-edit-diff"
            for p in (old, new, keep):
                p.mkdir(parents=True)
            hit = set()
            for t in config.DEFAULTS["clean"]:
                if t.get("path", "").startswith("%TEMP%\\claude"):
                    sub = t["path"][len("%TEMP%\\claude"):].strip("\\")
                    base = root / sub if sub else root
                    hit |= set(clean.matches(base, t["glob"]))
            self.assertIn(old, hit)
            self.assertIn(new, hit)
            self.assertNotIn(keep, hit)  # Claude Code 自身の物は消さない

    def test_design_lists_every_default(self):
        from toolkeeper.paths import APP_DIR
        text = (APP_DIR / "docs" / "design.md").read_text(encoding="utf-8")
        section = text[text.index("## 11."):]
        for t in config.DEFAULTS["clean"]:
            self.assertIn(f"`{t['name']}`", section, t["name"])


class Cli(unittest.TestCase):
    def test_log_goes_to_last_clean_log(self):
        """check の last-run.log を掃除で上書きしない"""
        with tempfile.TemporaryDirectory() as d:
            cfgp = Path(d) / "c.json"
            cfgp.write_text('{"clean": []}', encoding="utf-8")
            code = cli.main(["--config", str(cfgp), "--data", d, "--log", "clean"])
            self.assertEqual(code, cli.EXIT_OK)
            self.assertTrue((Path(d) / "last-clean.log").exists())
            self.assertFalse((Path(d) / "last-run.log").exists())

    def test_failure_exit_code(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as out:
            cfgp = Path(d) / "c.json"
            cfgp.write_text('{"clean": [{"name": "bad", "path": "C:\\\\", "older_than_days": 1}]}', encoding="utf-8")
            code = cli.main(["--config", str(cfgp), "--data", d, "clean", "--apply"])
        self.assertEqual(code, cli.EXIT_FAILED)
        self.assertIn("対象にできません", out.getvalue())


if __name__ == "__main__":
    unittest.main()
