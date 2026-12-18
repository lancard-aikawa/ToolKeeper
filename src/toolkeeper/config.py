"""設定ファイル (toolkeeper.json) を読む。形は docs/design.md §6（LockWatch の config.py と同じ作り）"""
import copy
import json
from pathlib import Path

DEFAULTS: dict = {
    "data_dir": None,
    # 区分 B: 更新のボタンを付ける winget の ID。ここに無い winget の物は C（§2）
    "winget_update": [
        "7zip.7zip",
        "GitHub.cli",
        "Kitware.CMake",
        "Gyan.FFmpeg",
        "Python.Python.3.14",
        "Python.Launcher",
        "Rustlang.Rustup",
        "StrawberryPerl.StrawberryPerl",
        "TeraTermProject.teraterm5",
        "Microsoft.OpenJDK.11",
        "Microsoft.OpenJDK.17",
        "Microsoft.OpenJDK.21",
        "EclipseAdoptium.Temurin.11.JDK",
        "EclipseAdoptium.Temurin.8.JRE",
        "PHP.PHP.NTS.8.3",
        "Cygwin.CygwinSetup",
        "AuthorSoftware.NVMWindows",
    ],
    "cygwin_root": "C:\\cygwin64",
    "ghostscript": True,
    "choco": True,
    # winget の ID（正規表現。最初の () が系列）→ endoflife.date の製品（§3.6）
    "eol": [
        {"id": r"OpenJS\.NodeJS\.(\d+)", "product": "nodejs"},
        {"id": r"Python\.Python\.(\d+\.\d+)", "product": "python"},
        {"id": r"PHP\.PHP\.(?:NTS\.)?(\d+\.\d+)", "product": "php"},
        {"id": r"Microsoft\.OpenJDK\.(\d+)", "product": "microsoft-build-of-openjdk"},
        {"id": r"EclipseAdoptium\.Temurin\.(\d+)\.J(?:DK|RE)", "product": "eclipse-temurin"},
    ],
    "choco_twins": {
        "gh": "GitHub.cli",
        "marktext": "MarkText.MarkText",
        "microsoft-openjdk17": "Microsoft.OpenJDK.17",
        "microsoft-openjdk-21": "Microsoft.OpenJDK.21",
        "python314": "Python.Python.3.14",
        "Temurin11": "EclipseAdoptium.Temurin.11.JDK",
        "visualstudio2019buildtools": "Microsoft.VisualStudio.2019.BuildTools",
    },
    "cache_hours": 24,
    # 環境変数と PATH（§3.7）: 見る変数と、PATH に 2 つあるかを見るコマンド
    "env_vars": ["JAVA_HOME", "JDK_HOME", "JRE_HOME", "PHPRC", "GS_LIB", "PYTHONHOME", "PYTHONPATH", "NODE_PATH", "PERL5LIB"],
    "env_commands": ["php", "java", "javac", "python", "node", "git", "gh", "perl", "cmake", "ffmpeg", "gswin64c", "7z"],
    # 画面の環境変数のタブで書き換え（直す・戻す）を出すか。既定は見るだけ（PATH を壊すと素人には原因が分からない）
    "env_fix": False,
    # 掃除（§11）。消すのは取り直せる物だけ。toolkeeper clean --apply か、register-task.ps1 -Clean で登録したタスクのときだけ消す
    "clean": [
        {"name": "temp", "path": "%TEMP%", "glob": "*", "older_than_days": 7, "exclude": ["claude"]},
        {"name": "claude-scratchpad", "path": "%TEMP%\\claude", "glob": "*/*-*-*-*-*", "older_than_days": 30},
        # 新しい Claude Code は %TEMP%\claude\s\<番号>\scratchpad に置く。名前に - が無いので上の glob に当たらない
        {"name": "claude-scratchpad-s", "path": "%TEMP%\\claude\\s", "glob": "*", "older_than_days": 30},
        {"name": "claude-file-history", "path": "~\\.claude\\file-history", "glob": "*", "older_than_days": 30},
        {"name": "npx", "path": "%LOCALAPPDATA%\\npm-cache\\_npx", "glob": "*", "older_than_days": 30},
        {"name": "npm-cache", "path": "%LOCALAPPDATA%\\npm-cache\\_cacache", "glob": "*", "every_days": 30},
        {"name": "pip-cache", "path": "%LOCALAPPDATA%\\pip\\cache", "glob": "*", "every_days": 30},
        {"name": "pnpm-cache", "path": "%LOCALAPPDATA%\\pnpm-cache", "glob": "*", "every_days": 30},
        {"name": "uv", "run": [["uv", "cache", "prune"]], "every_days": 7},
        {"name": "docker", "if": ["docker", "info"], "every_days": 7, "run": [
            ["docker", "builder", "prune", "-f", "--filter", "until=720h"],
            ["docker", "image", "prune", "-f"],
            ["docker", "container", "prune", "-f", "--filter", "until=720h"],
        ]},
        {"name": "playwright-mcp-profiles", "path": "%LOCALAPPDATA%\\ms-playwright", "glob": "mcp-chrome-*",
         "older_than_days": 60, "enabled": False},
    ],
}


def load(path: Path) -> dict:
    """設定を読む。ファイルが無ければ既定値。書いてあるキーだけ既定値を置き換える（並びや表は丸ごと置き換える）"""
    cfg = copy.deepcopy(DEFAULTS)
    if not path.is_file():
        return cfg
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: JSON のオブジェクトではありません")
    cfg.update(data)
    return cfg
