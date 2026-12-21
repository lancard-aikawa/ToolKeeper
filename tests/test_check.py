import copy
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from toolkeeper import check, cygwin, eol, ghostscript, labels, winget
from toolkeeper.config import DEFAULTS
from tests.helpers import fixture


class FakeLookup:
    def __init__(self, fail=()):
        self.fail = set(fail)

    def get(self, product, cycle):
        if product in self.fail:
            raise OSError("つながらない")
        try:
            cycles = json.loads(fixture(f"eol_{product}.json"))
        except OSError:
            return None
        return eol.state(cycles, product, cycle, date(2026, 10, 28))


class Fake(check.Sources):
    """本物の winget・choco・ネットを使わない"""

    def __init__(self, **over):
        self.over = over
        self.cyg_root_seen = None
        self.date_calls = []

    def winget_upgrades(self):
        if "winget" in self.over:
            raise self.over["winget"]
        return winget.parse(fixture("winget_upgrade.txt"))

    def winget_installed(self):
        return winget.parse(fixture("winget_list.txt"))

    def winget_one(self, winget_id):
        self.one_calls = getattr(self, "one_calls", []) + [winget_id]
        if winget_id in self.over.get("one_fail", ()):
            raise RuntimeError("winget list --id が失敗")
        return winget.parse_one(fixture("winget_list_one.txt"), winget_id) if self.over.get("one") else None

    def winget_date(self, winget_id, version):
        self.date_calls.append(winget_id)
        if "date" in self.over:
            raise self.over["date"]
        return "2026-09-20" if winget_id == "Gyan.FFmpeg" else None

    def choco_available(self):
        return True

    def choco_outdated(self):
        from toolkeeper import choco
        return choco.parse(fixture("choco_outdated.txt"))

    def gs_installed(self):
        return self.over.get("gs_installed", ["9.56.1", "10.05.1"])

    def gs_latest(self, cache, hours):
        if "gs" in self.over:
            raise self.over["gs"]
        return ghostscript.parse_release(json.loads(fixture("gs_release.json")))

    def cyg_installed(self, root):
        return cygwin.parse_installed(fixture("installed.db"))

    def cyg_setup_rc(self, root):
        return cygwin.parse_setup_rc(fixture("setup.rc"))

    def cyg_latest(self, mirror, cache, hours):
        self.mirror_seen = mirror
        return cygwin.parse_setup_ini(fixture("setup.ini"))

    def cyg_running(self, root):
        return ["mintty.exe"]

    def php(self):
        return self.over.get("php", ("8.3.7", r"C:\work\php-8.3.7-nts-Win32-vs16-x64\php.exe"))

    def eol(self, cache, hours, today):
        return FakeLookup(self.over.get("eol_fail", ()))

    def env_registry(self):
        if "env" in self.over:
            raise self.over["env"]
        # 無いフォルダを指す変数 1 つ（切れている）だけ
        return {"machine": {"JAVA_HOME": r"Z:\nowhere\jdk-21.0.9.10-hotspot"}, "user": {}}


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        root = Path(self.tmp.name) / "cygwin64"
        (root / "etc" / "setup").mkdir(parents=True)
        (root / "etc" / "setup" / "installed.db").write_text("INSTALLED.DB 3\n", encoding="utf-8")
        self.cfg = copy.deepcopy(DEFAULTS)
        self.cfg["cygwin_root"] = str(root)

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, **over):
        self.src = Fake(**over)
        return check.run(self.cfg, self.data, self.src)

    def by_key(self, result):
        return {it["key"]: it for it in result["items"]}

    def test_tiers(self):
        items = self.by_key(self.run_check())
        self.assertEqual(items["winget:Gyan.FFmpeg"]["tier"], "B")
        self.assertEqual(items["winget:Microsoft.WSL"]["tier"], "C")
        self.assertEqual(items["choco:gh"]["tier"], "D")
        self.assertEqual(items["php"]["tier"], "A")
        self.assertEqual(items["ghostscript"]["tier"], "A")
        self.assertEqual(items["cygwin"]["tier"], "A")

    def test_eol_moves_to_e(self):
        node = self.by_key(self.run_check())["winget:OpenJS.NodeJS.20"]
        self.assertEqual(node["tier"], "E")
        self.assertEqual(node["eol"], {"product": "nodejs", "cycle": "20", "date": "2026-04-30", "state": "ended"})

    def test_eol_only_items_without_updates_are_not_listed_when_ok(self):
        items = self.by_key(self.run_check())
        self.assertNotIn("winget:Python.Python.3.12", items)  # 更新も無く、サポート中
        self.assertIsNone(items["winget:Microsoft.WSL"]["eol"])

    def test_php_manual_install(self):
        php = self.by_key(self.run_check())["php"]
        self.assertEqual((php["installed"], php["latest"], php["updatable"]), ("8.3.7", "8.3.36", True))
        self.assertEqual(php["notes"], ["manual"])

    def test_php_from_winget_is_left_to_winget_row(self):
        exe = r"C:\Users\x\AppData\Local\Microsoft\WinGet\Links\php.exe"
        self.assertNotIn("php", self.by_key(self.run_check(php=("8.3.36", exe))))

    def test_ghostscript(self):
        gs = self.by_key(self.run_check())["ghostscript"]
        self.assertEqual((gs["installed"], gs["latest"], gs["updatable"]), ("10.05.1", "10.08.0", True))
        self.assertEqual(gs["notes"], ["old:9.56.1"])
        up = self.by_key(self.run_check(gs_installed=["10.08.0"]))["ghostscript"]
        self.assertFalse(up["updatable"])

    def test_cygwin(self):
        cyg = self.by_key(self.run_check())["cygwin"]
        self.assertEqual((cyg["installed"], cyg["latest"]), ("3.6.0-1", "3.6.12-1"))
        self.assertEqual(cyg["packages"], {"installed": 5, "outdated": 2, "names": ["bash", "cygwin"]})
        self.assertEqual(cyg["notes"], ["running:mintty.exe"])

    def test_cygwin_missing_is_skipped(self):
        self.cfg["cygwin_root"] = str(Path(self.tmp.name) / "nowhere")
        self.assertNotIn("cygwin", self.by_key(self.run_check()))

    def test_choco_twins_and_pins(self):
        items = self.by_key(self.run_check())
        self.assertEqual(items["choco:gh"]["notes"], ["twin:winget:GitHub.cli"])
        self.assertEqual(items["choco:jq"]["notes"], ["pinned"])

    def test_pinned_count(self):
        self.assertEqual(self.by_key(self.run_check())["winget:(pinned)"]["notes"], ["pinned:1"])

    def test_summary(self):
        r = self.run_check()
        # A: php・ghostscript・cygwin、B: 7zip・FFmpeg・gh・OpenJDK 17・Python Launcher
        # サポート終了: Node.js 20（終了）と OpenJDK 17（材料では 2027-01-15 で、90 日以内）
        self.assertEqual(r["summary"], {"updatable": 8, "eol": 2, "new": 0, "failed": 0, "env": 1})
        jdk = self.by_key(r)["winget:Microsoft.OpenJDK.17"]
        self.assertEqual((jdk["tier"], jdk["eol"]["state"]), ("B", "soon"))
        self.assertEqual(r["schema"], check.SCHEMA)

    def test_order(self):
        tiers = [it["tier"] for it in self.run_check()["items"]]
        self.assertEqual(tiers, sorted(tiers, key=check.TIER_ORDER.get))
        self.assertEqual(tiers[0], "E")

    def test_one_source_failing_keeps_others(self):
        r = self.run_check(winget=RuntimeError("winget upgrade が失敗しました"), gs=OSError("GitHub に接続できない"))
        self.assertEqual([f["source"] for f in r["failed"]], ["winget", "ghostscript"])
        items = self.by_key(r)
        self.assertIn("cygwin", items)
        self.assertIsNone(items["ghostscript"]["latest"])
        self.assertFalse(any(k.startswith("winget:") for k in items))

    def test_eol_failure_is_reported(self):
        r = self.run_check(eol_fail=["nodejs"])
        self.assertIn("endoflife.date (nodejs)", [f["source"] for f in r["failed"]])

    def test_new_compares_with_previous(self):
        self.run_check()
        prev = json.loads((self.data / check.CHECK_FILE).read_text(encoding="utf-8"))
        for it in prev["items"]:
            if it["key"] == "winget:Gyan.FFmpeg":
                it["latest"] = "9.0.1"
        prev["items"] = [it for it in prev["items"] if it["key"] != "ghostscript"]
        (self.data / check.CHECK_FILE).write_text(json.dumps(prev), encoding="utf-8")
        r = self.run_check()
        self.assertEqual(sorted(it["key"] for it in r["items"] if it["new"]), ["ghostscript", "winget:Gyan.FFmpeg"])
        self.assertEqual(r["summary"]["new"], 2)

    def test_release_dates(self):
        items = self.by_key(self.run_check())
        dates = {k: it["latest_date"] for k, it in items.items()}
        self.assertEqual(dates["winget:Gyan.FFmpeg"], "2026-09-20")      # winget show
        self.assertEqual(dates["winget:OpenJS.NodeJS.20"], "2026-03-24")  # endoflife.date（版が同じ）
        self.assertEqual(dates["ghostscript"], "2026-09-08")              # GitHub の公開日
        self.assertEqual(dates["php"], "2026-10-21")
        self.assertIsNone(dates["winget:GitHub.cli"])                     # winget に載っていない
        self.assertIsNone(dates["cygwin"])
        self.assertIsNone(dates["choco:gh"])
        # 引くのは B・E の更新できる物だけ。endoflife.date で分かった物は引かない
        self.assertEqual(sorted(self.src.date_calls),
                         ["7zip.7zip", "GitHub.cli", "Gyan.FFmpeg", "Microsoft.OpenJDK.17", "Python.Launcher"])

    def test_eol_date_needs_same_release(self):
        self.assertTrue(check._same_release("21.0.13.0.2", "21.0.13.1021"))
        self.assertFalse(check._same_release("3.14.10", "3.14.7"))
        self.assertFalse(check._same_release("24", "24"))
        self.assertFalse(check._same_release(None, "1.2.3"))

    def test_release_dates_are_cached(self):
        self.run_check()
        cache = json.loads((self.data / "cache" / check.DATES_FILE).read_text(encoding="utf-8"))
        self.assertEqual(cache["Gyan.FFmpeg@9.0.2"], "2026-09-20")
        self.assertIsNone(cache["GitHub.cli@2.103.3"])  # 載っていないことも覚えておく
        r = self.run_check()
        self.assertEqual(self.src.date_calls, [])
        self.assertEqual(self.by_key(r)["winget:Gyan.FFmpeg"]["latest_date"], "2026-09-20")

    def test_old_versions_leave_the_cache(self):
        path = self.data / "cache" / check.DATES_FILE
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"Gyan.FFmpeg@9.0.1": "2026-08-01"}), encoding="utf-8")
        self.run_check()
        self.assertNotIn("Gyan.FFmpeg@9.0.1", json.loads(path.read_text(encoding="utf-8")))

    def test_release_date_failure_is_not_a_failure(self):
        r = self.run_check(date=RuntimeError("winget show が失敗しました"))
        self.assertEqual(r["failed"], [])
        self.assertIsNone(self.by_key(r)["winget:Gyan.FFmpeg"]["latest_date"])
        self.run_check()  # 失敗した物は覚えず、次にもう一度引く
        self.assertIn("Gyan.FFmpeg", self.src.date_calls)

    def test_env_goes_to_env_json(self):
        """パスを含むので check.json には数だけ（§3.7）"""
        self.run_check()
        found = json.loads((self.data / "env.json").read_text(encoding="utf-8"))["items"]
        self.assertEqual([(f["name"], f["state"]) for f in found], [("JAVA_HOME", "bad")])

    def test_env_failure_keeps_others(self):
        r = self.run_check(env=OSError("読めない"))
        self.assertIn("環境変数", [f["source"] for f in r["failed"]])
        self.assertEqual(r["summary"]["env"], 0)
        self.assertIn("cygwin", self.by_key(r))

    def test_no_local_paths_in_check_json(self):
        """RepoTether が画面の画像を撮ることがあるので、手元のパスを入れない（§9.1）"""
        self.run_check()
        text = (self.data / check.CHECK_FILE).read_text(encoding="utf-8")
        self.assertNotIn(":\\\\", text)
        self.assertNotIn(self.tmp.name.replace("\\", "\\\\"), text)


if __name__ == "__main__":
    unittest.main()


class SameBuild(unittest.TestCase):
    def test_openjdk_notation(self):
        """Microsoft.OpenJDK は入れたあとも 21.0.13.21 → 21.0.13.1021 と更新ありに出る（2026-10-29）"""
        self.assertTrue(check._same_build("21.0.13.21", "21.0.13.1021"))
        self.assertTrue(check._same_build("17.0.21.21", "17.0.21.1021"))

    def test_real_updates(self):
        for installed, available in [("21.0.9.10", "21.0.13.1021"), ("11.0.24.8", "11.0.24.9"), ("< 3.14.7", "3.14.7"),
                                     ("3.14.0", "3.14.7"), ("12.0.21005.1", "12.0.40664.0"), ("26.2.3.2", "26.8.1.1")]:
            with self.subTest(installed):
                self.assertFalse(check._same_build(installed, available))

    def test_item_is_not_updatable(self):
        class Same(Fake):
            def winget_upgrades(self):
                up = super().winget_upgrades()
                for r in up["items"]:
                    if r["id"] == "Gyan.FFmpeg":
                        r["version"], r["available"] = "21.0.13.21", "21.0.13.1021"
                return up
        with tempfile.TemporaryDirectory() as d:
            cfg = copy.deepcopy(DEFAULTS)
            it = {i["key"]: i for i in check.run(cfg, Path(d), Same())["items"]}["winget:Gyan.FFmpeg"]
        self.assertEqual((it["updatable"], it["notes"], it["latest_date"]), (False, ["same"], None))


class NotApplicable(unittest.TestCase):
    """winget が「この PC には合わない」と上げなかった版には印を付け、更新の数に入れない"""

    def run_with_history(self, to, frm=None, ok=False):
        with tempfile.TemporaryDirectory() as d:
            data = Path(d)
            with open(data / "history.jsonl", "w", encoding="utf-8") as f:
                f.write("壊れた行\n")
                f.write(json.dumps({"key": "winget:Gyan.FFmpeg", "from": frm or ff_row()["version"], "to": to,
                                    "ok": ok, "code": "0x8A15002B"}) + "\n")
            cfg = copy.deepcopy(DEFAULTS)
            cfg["cygwin_root"] = None
            r = check.run(cfg, data, Fake())
        return r, {it["key"]: it for it in r["items"]}["winget:Gyan.FFmpeg"]

    def test_marked_for_same_version(self):
        base, _ = self.run_with_history("0.0")
        r, ff = self.run_with_history(ff_row()["available"])
        self.assertIn("noupgrade", ff["notes"])
        self.assertTrue(ff["updatable"])
        self.assertEqual(r["summary"]["updatable"], base["summary"]["updatable"] - 1)
        self.assertFalse(labels.can_update(ff))
        self.assertIn("winget では上げられない", labels.note_text(ff))

    def test_old_record_written_as_done_is_marked_too(self):
        """0.5.1 までは「済み」(ok: true) と書いていた"""
        _, ff = self.run_with_history(ff_row()["available"], ok=True)
        self.assertIn("noupgrade", ff["notes"])

    def test_newer_version_clears_mark(self):
        _, ff = self.run_with_history("0.0")
        self.assertNotIn("noupgrade", ff["notes"])

    def test_installed_version_changed_clears_mark(self):
        _, ff = self.run_with_history(ff_row()["available"], frm="0.0")
        self.assertNotIn("noupgrade", ff["notes"])


def ff_row():
    return {r["id"]: r for r in winget.parse(fixture("winget_upgrade.txt"))["items"]}["Gyan.FFmpeg"]


class WingetOne(unittest.TestCase):
    """まとめての一覧で結び付かない B の物は、ID で 1 件ずつ問う（NVM for Windows、2026-12-18）"""

    def run_check(self, **over):
        self.src = Fake(one=True, **over)
        with tempfile.TemporaryDirectory() as d:
            self.cfg = copy.deepcopy(DEFAULTS)
            self.cfg["cygwin_root"] = None
            return {it["key"]: it for it in check.run(self.cfg, Path(d), self.src)["items"]}, None

    def test_found_by_id(self):
        items, _ = self.run_check()
        nvm = items["winget:AuthorSoftware.NVMWindows"]
        self.assertEqual((nvm["tier"], nvm["installed"], nvm["latest"], nvm["updatable"]), ("B", "1.1.12", "2.0.1", True))

    def test_only_ids_missing_from_bulk_lists_are_asked(self):
        self.run_check()
        listed = {r["id"] for r in winget.parse(fixture("winget_list.txt"))["items"]}
        self.assertIn("AuthorSoftware.NVMWindows", self.src.one_calls)
        self.assertFalse(set(self.src.one_calls) & listed)
        self.assertNotIn("Gyan.FFmpeg", self.src.one_calls)  # upgrade に出ている

    def test_not_installed_is_not_listed(self):
        items, _ = self.run_check()
        self.assertIn("Kitware.CMake", self.src.one_calls)
        self.assertNotIn("winget:Kitware.CMake", items)

    def test_one_failure_does_not_stop_others(self):
        self.src = Fake(one=True, one_fail={"Kitware.CMake"})
        with tempfile.TemporaryDirectory() as d:
            cfg = copy.deepcopy(DEFAULTS)
            cfg["cygwin_root"] = None
            r = check.run(cfg, Path(d), self.src)
        self.assertIn("winget list --id Kitware.CMake", [f["source"] for f in r["failed"]])
        self.assertIn("winget:AuthorSoftware.NVMWindows", {it["key"] for it in r["items"]})
