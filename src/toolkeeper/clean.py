"""掃除: 取り直せる一時ファイルとキャッシュを消す（docs/design.md §11）

フォルダの対象は、中のいちばん新しいファイルの時刻で古さを決め、名前を変えられた物だけ消す
（中のファイルを開いているプロセスがあれば Windows は名前の変更を断る）。リンクはたどらない。
"""
import contextlib
import fnmatch
import json
import os
import re
import shutil
import stat
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from . import store

HISTORY_FILE = "clean-history.jsonl"
STATE_FILE = "clean-state.json"
LOCK_NAME = "clean.lock"
RUN_TIMEOUT = 3600
IF_TIMEOUT = 60
# 週 1 回のタスクは毎回少しずつ時刻がずれる。7 日ごとの物が 6 日 23 時間 59 分で「まだ」にならないよう、半日の余裕を見る
SLACK = timedelta(hours=12)
_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_MOVED = re.compile(r"(\.tk-clean-\d+)+$")  # 消す前に付ける印（§11.1）


class BadTarget(ValueError):
    """設定が危ない・足りない"""


def _is_link(st: os.stat_result) -> bool:
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & _REPARSE)


def _norm(p: str | Path) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(p)))).rstrip("\\/")


def _forbidden() -> set[str]:
    """丸ごと対象にしてはいけない場所（§11.1）"""
    names = ["USERPROFILE", "SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432",
             "ProgramData", "LOCALAPPDATA", "APPDATA"]
    out = {_norm(os.environ[n]) for n in names if os.environ.get(n)}
    out.add(_norm(Path.home()))
    return out


def expand(path: str) -> Path:
    p = os.path.expandvars(os.path.expanduser(path))
    if "%" in p or "$" in p:
        raise BadTarget(f"環境変数を展開できません: {path}")
    if not os.path.isabs(p):
        raise BadTarget(f"絶対パスではありません: {path}")
    n = _norm(p)
    if n == _norm(Path(p).anchor) or n in _forbidden():
        raise BadTarget(f"ここは対象にできません: {p}")
    return Path(p)


def _long(p: Path | str) -> str:
    """\\\\?\\ を付けた長いパスの書き方。長いパスが有効でない Windows でも 260 文字を超える中身を読み書きできる
    （2026-12-02、試験が %TEMP% に残した 349 文字のパスが「パスが見つかりません」で消せなかった）"""
    s = os.path.abspath(str(p))
    if os.name != "nt" or s.startswith("\\\\?\\"):
        return s
    return "\\\\?\\UNC\\" + s[2:] if s.startswith("\\\\") else "\\\\?\\" + s


def _short(s: str) -> str:
    """出力に出すときは \\\\?\\ を外す"""
    return s[4:] if s.startswith("\\\\?\\") and not s.startswith("\\\\?\\UNC\\") else s


def scan(p: Path | str) -> tuple[float, int]:
    """(中のいちばん新しい時刻, 大きさ)。リンクはたどらない（リンクそのものの時刻だけ見る）"""
    return _scan(_long(p))


def _scan(s: str) -> tuple[float, int]:
    try:
        st = os.lstat(s)
    except OSError:
        return 0.0, 0
    if _is_link(st) or not stat.S_ISDIR(st.st_mode):
        return st.st_mtime, 0 if _is_link(st) else st.st_size
    newest, size = st.st_mtime, 0
    try:
        with os.scandir(s) as it:
            entries = [e.path for e in it]
    except OSError:
        return newest, size
    for e in entries:
        m, n = _scan(e)
        newest, size = max(newest, m), size + n
    return newest, size


def _remove_tree(p: Path | str) -> list[str]:
    """p を消す。消せなかった物の説明を返す。リンクはリンクだけ消す。読み取り専用は外してからもう一度"""
    return _remove(_long(p))


def _remove(s: str) -> list[str]:
    def retry(fn, target):
        try:
            fn(target)
        except PermissionError:
            os.chmod(target, stat.S_IWRITE)
            fn(target)

    errors: list[str] = []
    try:
        st = os.lstat(s)
    except FileNotFoundError:
        return errors
    except OSError as e:
        return [f"{_short(s)}: {e.strerror or e}"]
    try:
        if _is_link(st):
            # リンクそのものだけを消す。フォルダを指すリンク（ジャンクションも）は rmdir で消え、先は残る
            is_dir_link = bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_DIRECTORY)
            retry(os.rmdir if is_dir_link else os.unlink, s)
        elif stat.S_ISDIR(st.st_mode):
            with os.scandir(s) as it:
                children = [e.path for e in it]
            for c in children:
                errors += _remove(c)
            if not errors:
                retry(os.rmdir, s)
        else:
            retry(os.unlink, s)
    except OSError as e:
        errors.append(f"{_short(s)}: {e.strerror or e}")
    return errors


def matches(root: Path, pattern: str) -> list[Path]:
    """root の中で pattern に当たる物。途中のフォルダがリンクなら外す（リンクの先を消さないため）"""
    if ".." in Path(pattern).parts or Path(pattern).is_absolute():
        raise BadTarget(f"glob に .. や絶対パスは書けません: {pattern}")
    out = []
    rn = _norm(root)
    for m in root.glob(pattern):
        rel = m.relative_to(root)
        cur, ok = root, True
        for part in rel.parts[:-1]:
            cur = cur / part
            try:
                if _is_link(os.lstat(cur)):
                    ok = False
                    break
            except OSError:
                ok = False
                break
        if ok and _norm(m).startswith(rn + os.sep):
            out.append(m)
    return sorted(out)


def _excluded(root: Path, m: Path, patterns: list[str]) -> bool:
    """m（root からの相対パス、区切りは /）が exclude のどれかに当たるか。大文字小文字は区別しない"""
    rel = m.relative_to(root).as_posix().lower()
    return any(fnmatch.fnmatchcase(rel, p.replace("\\", "/").lower()) for p in patterns)


def _due(target: dict, state: dict, now: datetime) -> tuple[bool, str | None]:
    days = target.get("every_days")
    if not days:
        return True, None
    last = store.parse_time(state.get(target["name"]))
    if last is None:
        return True, None
    nxt = last + timedelta(days=days)
    if now + SLACK >= nxt:
        return True, None
    return False, f"前回 {last.date()}、次は {nxt.date()} 以降"


def _folder(target: dict, apply: bool, now: datetime) -> dict:
    root = expand(target["path"])
    if not root.is_dir():
        return {"skipped": f"フォルダがありません: {root}"}
    days = target.get("older_than_days")
    limit = (now - timedelta(days=days)).timestamp() if days else None
    exclude = target.get("exclude") or []
    if not isinstance(exclude, list) or not all(isinstance(x, str) and x for x in exclude):
        raise BadTarget("exclude は名前の並びで書きます（[\"claude\"]）")
    picked = []
    for m in matches(root, target.get("glob") or "*"):
        if _excluded(root, m, exclude):
            continue
        newest, size = scan(m)
        # 印の付いた物は前の回に消すと決めた物。途中まで消したことでフォルダの時刻が新しくなっているので、古さを見ない
        if limit is None or newest < limit or _MOVED.search(m.name):
            picked.append((m, size))
    res = {"found": len(picked), "bytes": sum(s for _, s in picked), "removed": 0, "freed": 0, "kept": 0,
           "stuck": 0, "stuck_reasons": [], "errors": []}
    if not apply:
        return res
    for m, size in picked:
        # 名前を変えられなければ、中のファイルを開いているプロセスがある（§11.1）。その 1 つは飛ばす
        original = m.with_name(_MOVED.sub("", m.name))  # 前の回で消し切れずに残った名前なら元に戻した名前
        moved = original.with_name(f"{original.name}.tk-clean-{os.getpid()}")
        try:
            os.rename(m, moved)
        except FileNotFoundError:
            continue
        except OSError:
            res["kept"] += 1
            continue
        errs = _remove_tree(moved)
        if errs:
            # 権限が無い（管理者で動いたインストーラの残り）などで消し切れない。名前を元に戻し、対象の失敗にはしない
            # （毎週同じ物で「失敗」が出続けると、本当の失敗が埋もれる）。何が残ったかは出力と履歴に出す
            res["stuck"] += 1
            res["stuck_reasons"] += errs[:2]
            res["freed"] += max(0, size - scan(moved)[1])
            with contextlib.suppress(OSError):
                if not original.exists():
                    os.rename(moved, original)
        else:
            res["removed"] += 1
            res["freed"] += size
    return res


def _command(target: dict, apply: bool) -> dict:
    which, run = shutil.which, subprocess.run  # 呼ぶときに引く（テストが差し替えられるように）
    cmds = target["run"]
    if not cmds or not all(isinstance(c, list) and c for c in cmds):
        raise BadTarget("run はコマンドの並びの並びで書きます（[[\"uv\", \"cache\", \"prune\"]]）")
    exe = which(cmds[0][0])
    if not exe:
        return {"skipped": f"{cmds[0][0]} が入っていません"}
    if not apply:
        return {"plan": [" ".join(c) for c in cmds]}
    cond = target.get("if")
    if cond:
        cexe = which(cond[0])
        try:
            r = run([cexe or cond[0], *cond[1:]], capture_output=True, timeout=IF_TIMEOUT, creationflags=_NO_WINDOW)
            if r.returncode != 0:
                return {"skipped": f"{' '.join(cond)} が通りません（{r.returncode}）"}
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"skipped": f"{' '.join(cond)} が通りません（{e}）"}
    out, errors = [], []
    for c in cmds:
        cexe = which(c[0]) or c[0]
        try:
            r = run([cexe, *c[1:]], capture_output=True, timeout=RUN_TIMEOUT, creationflags=_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired) as e:
            errors.append(f"{' '.join(c)}: {e}")
            break
        text = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
        out += [x for x in text.splitlines() if x.strip()]
        if r.returncode != 0:
            errors.append(f"{' '.join(c)}: 終了コード {r.returncode}")
            break
    return {"ran": len(cmds) if not errors else None, "errors": errors, "tail": out[-5:]}


def run(cfg: dict, data: Path, apply: bool, now: datetime | None = None) -> list[dict]:
    """対象ごとの結果の並び。apply のときだけ消し、履歴と状態を書く"""
    now = now or store.now()
    state = store.read_json(data / STATE_FILE) or {}
    results = []
    for target in cfg.get("clean") or []:
        name = target.get("name") or "?"
        r = {"name": name}
        if target.get("enabled", True) is False:
            r["skipped"] = "使わない設定（enabled: false）"
            results.append(r)
            continue
        due, why = _due({**target, "name": name}, state, now)
        if not due:
            r["skipped"] = why
            results.append(r)
            continue
        try:
            if "run" in target:
                r.update(_command(target, apply))
            elif "path" in target:
                r.update(_folder(target, apply, now))
            else:
                raise BadTarget("path か run のどちらかを書きます")
        except BadTarget as e:
            r["errors"] = [str(e)]
        except OSError as e:
            r["errors"] = [f"{e.filename or ''}: {e.strerror or e}"]
        r["ok"] = not r.get("errors")
        results.append(r)
        if apply and "skipped" not in r:
            store.append_jsonl(data / HISTORY_FILE, {
                "at": store.iso(now), "name": name, "ok": r["ok"], "removed": r.get("removed"),
                "bytes": r.get("freed"), "kept": r.get("kept"), "stuck": r.get("stuck"),
                "reason": "\n".join((r.get("errors") or []) + (r.get("stuck_reasons") or [])) or None,
                "tail": r.get("tail")})
            if r["ok"]:
                state[name] = store.iso(now)
    if apply:
        store.write_json(data / STATE_FILE, state)
    return results


def last_run(data: Path) -> dict | None:
    """最後に掃除した回の時刻と、その回の失敗の数（status 用、§9.2）"""
    rows = []
    try:
        with open(data / HISTORY_FILE, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue  # 書きかけの行は飛ばす
                if isinstance(row, dict) and row.get("at"):
                    rows.append(row)
    except OSError:
        return None
    if not rows:
        return None
    last = rows[-1]["at"]
    return {"last": last, "failed": sum(1 for r in rows if r.get("at") == last and not r.get("ok"))}


def human(n: int | None) -> str:
    if not n:
        return "0 B"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"
