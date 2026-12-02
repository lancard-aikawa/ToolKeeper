# ToolKeeper

PC に入れた道具（PHP・Ghostscript・Cygwin と、winget / choco で入れたもの）が古くなっていないかを週に 1 回調べ、
選んだものを最新に上げる。Windows 用。実行時の依存は Python 3.11 以上の標準ライブラリだけ。

設計は [docs/design.md](docs/design.md)。

## 入れ方

**RepoTether を使っているなら、RepoTether の「道具」から入れられる**（Python も clone も要らない）。

自分で入れるときは、[Releases](https://github.com/lancard-aikawa/ToolKeeper/releases) の `ToolKeeper-<版>-win-x64.zip` を展開して使ってもよい
（Python は要らない。`toolkeeper.exe` がコマンド、`toolkeeperw.exe gui` が画面。設定とデータは exe の隣に置く。docs/design.md §9.3）。

## 使い方

ソースから動かすときは、

リポジトリのフォルダで:

```
set PYTHONPATH=src
python -m toolkeeper check                 # 全部を調べ、data\check.json に書く
python -m toolkeeper list --all            # 前回の結果を表で出す（--all で C・D も）
python -m toolkeeper update winget:Gyan.FFmpeg ghostscript cygwin   # 選んだ物を上げる（区分 A・B だけ）
python -m toolkeeper env                   # 道具の環境変数と PATH の切れ・重複・2 つある物を出す（書き換えない）
python -m toolkeeper env --fix <ID>        # 直し方のある行を直す（マシンの分は UAC）。--undo で最後の変更を戻す
python -m toolkeeper status --json         # 使える状態か
```

画面の「環境変数」タブは既定では見るだけ（行を右クリックすると値・説明・直し方をコピーできる）。画面から直す・戻すを出すには、`toolkeeper.json` に `"env_fix": true` を書く
（PATH を壊すと関係の無いアプリまで起動しなくなるので、分かる人だけ）。

`uv` があるなら `uv run toolkeeper check` でもよい。

## 週 1 回の登録

```
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register-task.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register-task.ps1 -Day Friday -At 13:30
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register-task.ps1 -Unregister
```

タスクは調べるだけで、何も入れない。結果は `data\last-run.log` とタスクの「前回の実行結果」
（0 成功、1 ToolKeeper の不具合、2 使い方、3 実行中、4 調べられなかった取得元がある）で見る。

## 掃除

成功したらほぼ二度と使わない一時ファイルとキャッシュ（`%TEMP%`、Claude Code の scratchpad と file-history、npm・pip・pnpm のキャッシュ、
`uv cache prune`、Docker の build cache）を消す。消すのは取り直せるか作り直せる物だけ。対象と日数は `toolkeeper.json` の `clean`（[docs/design.md](docs/design.md) §11）。

```
python -m toolkeeper clean            # 消す物と大きさを出すだけ
python -m toolkeeper clean --apply    # 消す
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register-task.ps1 -Clean              # 週 1 回（月曜 9:30）消すタスクを登録
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register-task.ps1 -Clean -Unregister  # 外す
```

中のファイルを開いているフォルダは飛ばす。結果は `data\last-clean.log` と `data\clean-history.jsonl`。

## 開発

```cmd
set PYTHONPATH=src
python -m unittest discover -s tests
```

テストは winget・choco・netsh もネットも使わない（出力は `tests/fixtures/` に小さく作ってある）。

### リリース

`pyproject.toml` と `src/toolkeeper/__init__.py` の版を上げ、`CHANGELOG.md` にその版の節を書いてから、
`v<版>` のタグを push する。GitHub Actions が版の一致と CHANGELOG の節を検査し、テストを通してから、
その節と「入れ方・更新の仕方」（`.github/release-intro.md`）を本文にした Release をそのまま公開する（下書きにはしない）。
本文は `python .github/release_notes.py v<版> dist/release-body.md` で手元でも作れる。

## ライセンス

MIT
