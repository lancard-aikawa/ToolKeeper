# 変更履歴

<!-- 見出しは `## <版番号>` の形にする。まだ出していない変更は「## 未公開」に書き、リリースのときに版番号へ書き換える -->

## 0.5.2

- 掃除の既定に `claude-scratchpad-s`（`%TEMP%\claude\s\<番号>`、30 日より前）を足した。新しい Claude Code は scratchpad をここに置き、名前に `-` が無いので `claude-scratchpad` の glob に当たらず、消えずに溜まっていた。`toolkeeper.json` で `clean` を書いている人は、自分で足す
- winget が「適用できる更新が無い」（`0x8A15002B`）と返したとき、入っている版を問い直し、前のままなら「失敗」にした。
  これまでは「済み」と出ていた。NVM for Windows 1.1.12 は PC 全体に入っていて、winget の 2.0.1 はユーザーごとの入れ方だけなので、winget では上げられない
- そうして上げられなかった版は、`notes` に `noupgrade` を付け、「winget では上げられない（手で上げる）」と出して、更新のボタンを付けない。
  0.5.1 で「済み」と記録された分にも付く

## 0.5.1

- 区分 B の ID で、`winget upgrade`・`winget list` のまとめての一覧に出なかった物は、`winget list --id <ID> --exact` で 1 件ずつ問う（design.md §3.1）。
  NVM for Windows 1.1.12 は、まとめての一覧では winget の物と結び付かず、2.0.1 があっても出なかった
- 区分 B に `AuthorSoftware.NVMWindows`（NVM for Windows）を足した。`toolkeeper.json` で `winget_update` を書いている人は、自分で足す

## 0.5.0

上げるときに気を付けること:

- `check.json` と `status --json` の形（`schema`）は 1 のまま。`status --json` に `clean` を足しただけ
- 掃除は、`toolkeeper clean --apply` を打つか `register-task.ps1 -Clean` でタスクを登録したときだけ動く。上げただけでは何も消さない

変更:

- 掃除（`toolkeeper clean`、design.md §11）。`%TEMP%`・Claude Code の scratchpad と file-history・npx・npm / pip / pnpm のキャッシュは古い物か一定の日数ごとに消し、
  uv は `uv cache prune`、Docker は build cache と宙に浮いたイメージを消す。既定は消す物を出すだけで、`--apply` で消す。
  中のファイルを開いているフォルダは飛ばし、リンクはたどらない
- `%TEMP%` は 7 日より前の物を消す。`%TEMP%\claude` は除き、scratchpad の決まり（30 日）に任せる。対象に `exclude`（消さない物の名前）を書ける
- `scripts\register-task.ps1 -Clean` で、週 1 回消すタスク「ToolKeeper clean」を登録できる。ログは `data\last-clean.log`

## 0.4.0
- Python の要らない exe を Release に付ける（`ToolKeeper-<版>-win-x64.zip`、design.md §9.3）。`toolkeeper.exe`（コマンド）と `toolkeeperw.exe`（窓を出さない。画面と定期実行）。
  設定とデータは exe の隣に置き、zip には入れない。手元では `scripts\build-exe.cmd` で作る
- exe で動くときは、画面が `check` などを隣の `toolkeeper.exe` で呼び、`scripts\register-task.ps1` が隣の `toolkeeperw.exe` を登録する（Python を探さない）

## 0.3.0

上げるときに気を付けること:

- `check.json` と `status --json` の形（`schema`）は 1 のまま。RepoTether はそのまま読める
- 画面の「環境」のタブは「環境変数」という名前になった

変更:

- 画面の「環境」のタブを「環境変数」に改めた
- 環境変数のタブの行を右クリックすると、値・説明・直し方・行全体をクリップボードにコピーできる

## 0.2.0

上げるときに気を付けること:

- `check.json` の形（`schema`）は 1 のまま。項目を足しただけなので、RepoTether 0.15.0 の道具タブもそのまま読める
  （`latest_date`・`summary.env` は無いものとして扱われる）
- 画面の環境のタブは既定では見るだけ。PATH や環境変数を画面から直すには、設定 `env_fix` を `true` にする

変更:

- 環境変数と PATH を調べる（design.md §3.7。`toolkeeper env` と画面の「環境」のタブ）。設定 `env_vars` の変数が無い場所を指していないか、
  PATH の切れ・重複・版の入ったフォルダ、同じコマンドが PATH に 2 つあるか（`env_commands`）。PATH はレジストリから読む。
  `check.json` の `summary.env` に、切れている物と注意の数を出す。PHP の場所もレジストリの PATH で探す
- 直し方が 1 つに決まる物を直す（`toolkeeper env --fix <ID>`・`--undo`。画面では設定 `env_fix` が `true` のときだけ）。マシンの変数は UAC が 1 回出る
- 最新版の公開日（`latest_date`。design.md §3.8）。endoflife.date か `winget show` から取り、画面と `list` に「公開日」の列
- winget が「更新あり」と出し続ける Microsoft の OpenJDK（`21.0.13.21` と `21.0.13.1021`）を、同じ版として扱う（注意に「版の書き方が違うだけで最新」）
- 更新を安全にした:
  - winget を `--silent` で呼ばない。PC 全体に入れた MSI の古い版を消すときに UAC を出せず、1603 で失敗していた（OpenJDK 17）
  - 1 つ失敗したらそこで止め、残りは動かさない
  - 画面を閉じても、裏の更新は最後まで続ける（閉じたら OpenJDK 11 が途中で落ちた）。仕事が動いている間に閉じるときは確かめる
- 失敗の理由を出す: `winget error` で引いた終了コードの意味と、Windows のイベントログにある MSI のエラー（Strawberry Perl の Error 1730）。
  履歴に `reason`、画面に失敗の窓と履歴の「理由」の列
- 管理者でないと上げられない MSI（Error 1730・1925）は、失敗の窓のあとで、管理者のターミナルで `winget upgrade` を動かすかを聞く
- インストーラが環境変数を書き換えたら知らせる（OpenJDK 17 を上げたら `JAVA_HOME` が 17 になった）。履歴に `env`
- winget が黙っている間（取り込みとインストール）、2 秒ごとに経過時間を出す
- 画面: 選んだ行を黄色で塗って太字にし、選んでいる物を表の上に並べる
- 通信の許可（design.md §3.9。`toolkeeper firewall` と画面の「通信の許可」のタブ）。Windows ファイアウォールの規則のうち、プログラムを指す物を見るだけ。
  ブロック、上げて場所が変わり規則が無い物、無いプログラムを指す物を先に並べる

## 0.1.0

- `toolkeeper check`: winget・choco・PHP・Ghostscript・Cygwin の道具が古くなっていないかを調べ、`<data>/check.json` に書く（RepoTether が読む）
- `toolkeeper update`: 区分 A・B の物を上げる。Ghostscript は SHA-256 と Artifex の署名を確かめてから入れる。Cygwin は動いているプログラムがあれば止める
- 週に 1 回 `check` を動かすタスク（`scripts/register-task.ps1`）
- 画面（`toolkeeper gui`）: 道具の一覧・更新・調べ直す・履歴
