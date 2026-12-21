# ToolKeeper 設計

2026-10-28 時点の案。実装しながら直す。
数字は作者の PC（Windows 11、winget 1.29.380、choco 2.5.1）で 2026-10-28 に測ったもの。

## 1. 何をするか

PC に入れた道具（PHP・Ghostscript・Cygwin と、winget / choco で入れたもの）が古くなっていないかを週に 1 回調べ、
画面で選んだものを最新に上げる。

LockWatch とは見る物が違う。LockWatch はリポジトリの lock ファイルに書かれた依存を照合する。
ToolKeeper は**この PC に入っている道具そのもの**の版を見る。両方は互いに呼び合わない。

2026-10-28 の手元の状態（作るきっかけ）:

| 道具 | 入っている版 | 最新 | 入れ方 |
|---|---|---|---|
| PHP | 8.3.7（2024-05） | 8.3.36 | `C:\work\php-8.3.7-nts-Win32-vs16-x64` に zip を手で展開 |
| Ghostscript | 10.05.1 | 10.08.0（2026-09-08） | `C:\Program Files\gs\gs10.05.1`、インストーラを手で実行 |
| Cygwin | 3.6.0（最後の更新 2025-04-01） | 3.6.12-1 | `C:\cygwin64`、パッケージ 77 個 |
| winget | 44 件が更新できる | | Godot と osv-scanner は pin で版を固定している |
| choco | 20 件が古い | | 管理者権限が要る |

## 2. 区分

道具を 5 つに分け、区分ごとに扱いを変える。区分は設定（§6）の ID の一覧で決める。一覧に無い winget の物は C とみなす。

| 区分 | 対象（2026-10-28 の例） | 調べる | 更新のボタン |
|---|---|---|---|
| **A. 専用の処理** | PHP（winget へ乗り換える、§7）、Ghostscript、Cygwin | する | 付ける |
| **B. winget の開発の道具** | `7zip.7zip`、`GitHub.cli`、`Kitware.CMake`、`Gyan.FFmpeg`、`Python.Python.3.14`、`Python.Launcher`、`Rustlang.Rustup`、`StrawberryPerl.StrawberryPerl`、`TeraTermProject.teraterm5`、`Microsoft.OpenJDK.11/17/21`、`EclipseAdoptium.Temurin.11.JDK`、`EclipseAdoptium.Temurin.8.JRE`、`PHP.PHP.NTS.8.3`、`Cygwin.CygwinSetup`、`AuthorSoftware.NVMWindows` | する | 付ける |
| **C. winget の残り** | 自分で更新するアプリ（Claude・Slack・Zoom・Docker・Notion）、大きく変わるもの（VS 2022 の 17.7 → 17.14、VS Build Tools、WSL、VirtualBox 7.1 → 7.2）、VCRedist、NVIDIA など | する | 付けない（一覧に出すだけ） |
| **D. choco** | 20 件 | する | 付けない（知らせるだけ） |
| **E. 大きい版の乗り換え** | Node.js 20（2026-04 にサポート終了）、JDK 8・11、Python・PHP の系列 | サポート終了だけ | 付けない（警告だけ） |

- **止めたい物は winget の pin に任せる。**ToolKeeper は `--include-pinned` を付けないので、pin した物は一覧に出ない。版を固定する手段を ToolKeeper 側に作らない
- D を更新しない理由: 管理者権限が要る。winget と二重に管理している物がある（gh・MarkText・OpenJDK 17 / 21 は両方の一覧に出る）。
  choco の `python` は 3.14.0 から 3.15.2 に系列ごと上げようとする。二重の物は choco から外して winget に寄せる（§10）
- E は winget の ID が系列ごとに分かれている（`OpenJS.NodeJS.20`、`Python.Python.3.14`）ので、`winget upgrade` では系列の中の更新しか出ない。
  系列の乗り換えは、使っている側（リポジトリ、PATH、venv）の都合があるので人が決める
- uv の Python、rustup のツールチェーン、npm の global、fvm は対象外。それぞれの道具に任せる

## 3. 調べ方と上げ方

### 3.1 winget（B・C、A の PHP と Cygwin Setup）

調べる: `winget upgrade --accept-source-agreements --disable-interactivity`

- JSON で出す手段が無いので、表を読む。PowerShell の `Microsoft.WinGet.Client` は入っておらず、足すと依存が増えるので使わない
- 出力は **UTF-8**（コンソールのコード ページが 932 でも、パイプに出すときは UTF-8 だった）
- 列は空白で揃えてあり、**全角を 2 桁として数える**（`unicodedata.east_asian_width` が W / F の文字）。
  見出しの文字は言語で変わる（日本語では「名前 / ID / バージョン / 利用可能 / ソース」）ので、文字では探さない。
  `-----` だけの行の 1 つ上を見出しとし、見出しの語の始まりの桁で列を切る
- 名前は長いと `…` で切られる。ID で照合するので困らない
- 表の後ろの「44 アップグレードを利用できます。」などの行は、列の数が合わないので捨てる。
  「pin があります」「版を判別できません」の行は件数だけを拾って画面に出す（言語に依らないよう、数字だけを見る）
- 先頭に進み具合の記号（`\r`、`-\|/`）が混じることがあるので、`\r` より前を捨てる
- winget が更新ありと出しても、版の書き方が違うだけで同じ物は `updatable` を `false` にし、`notes` に `same` を付ける。
  Microsoft.OpenJDK は入れたあとの版が `21.0.13.21`、winget の版が `21.0.13.1021` で、上げても更新ありのまま残る（2026-10-29、17 も同じ）。
  4 つの数のうち先頭 3 つが同じで、入っている版の最後の数が winget の最後の数の末尾と同じときだけ同じとみなす
  （`11.0.24.8` と `11.0.24.9` は違う物、`< 3.14.7` は版が分からないので違う物）
- **まとめての一覧では winget の物と結び付かない物がある。**NVM for Windows 1.1.12（入っている物の発行元は Ecor Ventures LLC、
  winget の 2.0 からは Author Software Inc.）は、`winget upgrade`・`winget list --source winget` に出ず、`winget list` では
  `ARP\Machine\X64\...` の行になる。`winget list --id AuthorSoftware.NVMWindows` と ID で絞ると結び付き、`1.1.12 → 2.0.1` が出る（2026-12-18）。
  そこで区分 B の ID のうち、`winget upgrade` にも `winget list --source winget` にも出なかった物だけを、
  `winget list --id <ID> --exact --source winget` で 1 件ずつ問う（1 件に 2〜3 秒。入っていなければ終了コード `0x8A150014`）。
  C の物は ID を知らないので問えない。名前の全体（`NVM for Windows 1.1.12`）で絞っても見つからない

上げる: `winget upgrade --id <ID> --exact --accept-package-agreements --accept-source-agreements --disable-interactivity`

- `--silent` は付けない。付けると MSI が `/quiet` になり、PC 全体に入れた古い版を消すとき（`msiexec /x`）に UAC の確認を出せず、
  1603 で失敗する（2026-10-29、OpenJDK 17・21 の `0x8A150030`）。付けなければ `/passive` になり、インストーラの進み具合の窓と UAC の確認が出て通る。
  古い版を消すときと新しい版を入れるときで、UAC の確認が 2 回出ることがある
- machine 範囲で入れた物は、インストーラが自分で UAC を出す。ToolKeeper は管理者として動かない
- 終了コードが 0 以外なら、出力の最後の 20 行を結果に残す

### 3.2 PHP

winget の `PHP.PHP.NTS.8.3`（portable の zip、8.3.36）に乗り換え、以後は §3.1 の B として扱う。乗り換えの手順は §7。

- zip は `%LOCALAPPDATA%\Microsoft\WinGet\Packages\PHP.PHP.NTS.8.3_Microsoft.Winget.Source_8wekyb3d8bbwe\` に展開される。フォルダ名に版が入らないので、更新でパスは変わらない
- 目録に `ArchiveBinariesDependOnPath: true` があるので、winget は Links に置かず、**展開したフォルダそのものをユーザーの PATH の末尾に足す**（DLL を一緒に読むため。2026-10-28 に確かめた）。
  前に入れた PHP が PATH にあると、そちらが先に使われる
- **`php.ini` は展開先に置かない。**更新で消える心配がある（未確認）。`C:\work\php-conf\php.ini` に置き、ユーザーの環境変数 `PHPRC` で指す
- `extension_dir` は展開先の `ext` を絶対パスで書く（相対で書くと、PHP は実行したときの作業フォルダから探す）
- `check` は、PATH の php が winget のフォルダの下にあれば winget の行に任せ、A の `php` の行を出さない

### 3.3 Ghostscript

本家（Artifex）は winget に出していない（2026-10-28 に `winget search ghostscript` で確かめた）。

調べる:

- 入っている版: レジストリ `HKLM\SOFTWARE\GPL Ghostscript\<版>`（版ごとにキーができる。複数あれば全部出す）
- 最新: `https://api.github.com/repos/ArtifexSoftware/ghostpdl-downloads/releases/latest`。トークンは使わない（1 時間に 60 回まで。週 1 回なら足りる）。
  タグ `gs10080` は 10.08.0、64 ビット版は `gs10080w64.exe`。API が資産ごとに `digest`（`sha256:...`）を返す

上げる:

1. `gs<N>w64.exe` を、ほかに何も無い `<data>/downloads/ghostscript/` に取る。`digest` の SHA-256 と合わなければ止める
   （GitHub が `digest` を返さなければ入れない）。前に取った物の SHA-256 が合えば取り直さない（65 MB。手元では 3〜7 分かかった）
2. Authenticode の状態が `Valid` で、署名者に `O="Artifex Software, Inc."` が無ければ止める。
   `Get-AuthenticodeSignature` を `powershell.exe`（5.1）で呼ぶときは `PSModulePath` を外す（PowerShell 7 から起動すると引き継がれ、全部失敗する。ProcCheck の件）。
   **Windows の Python の `os.environ` は名前を大文字（`PSMODULEPATH`）で持つ**ので、大文字小文字を区別せずに外す（2026-10-28、`pop("PSModulePath")` では消えずに失敗した）
3. `scripts/gs-install.ps1` を `Start-Process -Verb RunAs` で動かす（UAC が 1 回）。スクリプトの出力は見えないので、`<data>/downloads/ghostscript-install.log` に書かせて読む
   1. 入れる**前に**、古い版の bin の場所をレジストリ（`GS_DLL`）から読んでおく
   2. `gs<N>w64.exe /S` で入れる
   3. マシンとユーザーの PATH の古い bin を新しい bin に書き換える。インストーラが既に直していれば触らない。新しい行が既にあって古い行も残っていれば、古い行を消す。
      PATH はレジストリから展開せずに読み、`REG_EXPAND_SZ` のまま書く（`[Environment]::GetEnvironmentVariable` は `%SystemRoot%` を展開して返すので使わない）
4. 新しい版がレジストリに載ったことを確かめ、取ったインストーラを消す

10.05.1 → 10.08.0 で確かめたこと（2026-10-28）:

- `/S` で画面を出さずに入る。終了コードは 0
- **インストーラが古い版を自分で消す**（フォルダ・レジストリ・アンインストールの登録）。そのため「古い版を消す」は作らない（`old:` の印は、手で入れた古い版が残っているときだけ出る）
- **インストーラがマシンの PATH を自分で直す**（古い行を消し、新しい行を末尾に足す）。ほかの 36 行と `%...%` の 7 行は変わらなかった。
  ToolKeeper の書き換えは、インストーラがそうしない版に当たったときのための備え（HKCU の試験用のキーで、置き換え・重ならない・既に直っている・無い、の 4 つを確かめた）

### 3.4 Cygwin

調べる:

- 入っている物: `C:\cygwin64\etc\setup\installed.db`。1 行目は `INSTALLED.DB 3`、以後は `<名前> <ファイル名> 0`。
  版はファイル名から `<名前>-` と `.tar.*` を外して取る（`alternatives-1.31-1.tar.bz2` は 1.31-1）
- ミラー: `C:\cygwin64\etc\setup\setup.rc` の `last-mirror` の次の行（手元は `https://ftp.jaist.ac.jp/pub/cygwin/`）
- 最新: `<ミラー>/x86_64/setup.xz`（3.6 MB、展開すると 22 MB、jaist から 28 秒）を `lzma` で読む。
  `@ <名前>` の後の**最初の** `version:` が今の版。`[prev]` と `[test]` の後の `version:` は使わない
- `setup.xz` は 1 日に 1 回だけ取り直す

上げる:

1. Cygwin の中のプログラムが動いていれば止める（実行ファイルのパスが `C:\cygwin64\` で始まるプロセス。`EnumProcesses` と `QueryFullProcessImageNameW` を ctypes で呼ぶ）。
   **プロセスを勝手に終了しない**。名前を出して、閉じてもらう
2. Cygwin Setup は winget の `Cygwin.CygwinSetup`（portable、2.937）を使う。winget が SHA-256 を照合するので、自分では取らない。
   `%LOCALAPPDATA%\Microsoft\WinGet\Links\cygwinsetup.exe`（シンボリックリンク）に置かれる。無ければ `winget install` で入れる。
   Setup そのものの更新は B の `Cygwin.CygwinSetup` として winget の行で出る
3. `cygwinsetup.exe --quiet-mode --wait --upgrade-also --root C:\cygwin64 --site <ミラー> --only-site --local-package-dir <setup.rc の last-cache> --no-desktop --no-shortcuts --no-startmenu`
   - Setup は `asInvoker` で作られていて、管理者が要ると自分で UAC を出して上がる。`--wait` で、上がった子のプロセスが終わるまで待つ（PowerShell のスクリプトは挟まない）
   - `--only-site` はミラーの一覧を取らない
   - Setup の出力は見えないので、`<root>/var/log/setup.log` の最後の 20 行を読む（このファイルは前の回の分も残っている）
4. `installed.db` と `setup.xz` で古い物が残っていないか見る。残っていれば失敗にする

3.6.0-1 → 3.6.12-1（古いパッケージ 38 個）で確かめたこと（2026-10-28）: UAC は 1 回、124 秒、終了コード 0。新しく要るようになったパッケージが 3 個入り、77 個 → 80 個、古い物 0 個。

### 3.5 choco（D）

`choco outdated --limit-output` は `名前|今の版|最新|pin` の行を返す（管理者でなくても動く）。一覧に出すだけ。
winget の一覧にも同じ物があれば（名前の対応は設定 §6 の `choco_twins`）、「winget でも見えている」と印を付ける。

### 3.6 サポート終了（E）

endoflife.date の `https://endoflife.date/api/<製品>.json` で系列ごとのサポート終了日を見る。
winget の ID と系列の対応は設定 §6 の `eol` に正規表現で書く（最初の `()` が系列。例: `OpenJS\.NodeJS\.(\d+)` → `nodejs`、
`Python\.Python\.(\d+\.\d+)` → `python`、`PHP\.PHP\.(?:NTS\.)?(\d+\.\d+)` → `php`）。終わっていれば「サポート終了」、90 日以内なら「もうすぐ終了」。取ったものは 1 日置いておく。

- 更新の無い物も見るため、`winget list --source winget` の行を規則に当てる（`winget upgrade` には更新のある物しか出ない）。
  `winget list` は pin で止めた物の「利用可能」も出すので、更新の一覧には使わない
- サポート終了の物は区分を E にする。サポート中で更新も無い物は出さない
- 手で入れた PHP（§3.2 の乗り換え前）は、endoflife.date の系列の `latest` を最新とみなす

### 3.7 環境変数と PATH

道具を上げると、版の入ったフォルダの名前が変わることがある（Microsoft の OpenJDK は `C:\Program Files\Microsoft\jdk-21.0.9.10-hotspot`）。
そのフォルダを指す環境変数や PATH の行は、更新した時点で切れる。また、同じコマンドが PATH に 2 つあると、上げた方ではない方が使われる。
これらを `check` のたびに見て、`<data>/env.json` に書く。

**PATH と環境変数はレジストリから読む**（マシンは `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment`、ユーザーは `HKCU\Environment`）。
ToolKeeper のプロセスの環境は、起動した側が開いたときの古い値のことがある（§5 の末尾。2026-10-28、PHP の乗り換えのあとに古い PHP が出た）。
PATH はマシン → ユーザーの順に並べ、`%...%` を展開する。PHP の場所（§3.2）もこの PATH で探す。

見る物:

| 種類 | 中身 | 状態 |
|---|---|---|
| 変数 | 設定 `env_vars` の名前（`JAVA_HOME`・`PHPRC` など）がマシンかユーザーにあれば、値と、指す先があるか | 無い先を指していれば「切れている」。版の入ったフォルダ（`\d+\.\d+\.\d+` を含む）を指していれば「更新で切れうる」。ほかは「正しい」 |
| PATH の切れ | PATH の行のフォルダが無い | 切れている |
| PATH の重複 | 同じフォルダ（大文字小文字・末尾の `\`・`%SystemRoot%` を揃えて比べる）が 2 回ある。後ろの方を出す | 整理できる（後ろの方は使われないので害は無い。数えない） |
| PATH の版 | 版の入ったフォルダの行 | 更新で切れうる |
| 2 つある | 設定 `env_commands` のコマンドが PATH の 2 つ以上のフォルダにある。前の方が使われる | 注意 |

- Ghostscript の `gs<版>\bin` は、ToolKeeper の更新が PATH を書き換える（§3.3）ので「更新で切れうる」にしない
- PATH の重複の説明には、相手の行と、展開した値を書く。手元のマシンの PATH には `C:\Windows\system32` と `%SystemRoot%\system32` が両方あり、
  重複の行だけを出したら、末尾の違う `%SystemRoot%...` の行どうしが「重複していないのに重複と出ている」ように見えた（2026-10-29）
- 2 つあるの判定では、`%LOCALAPPDATA%\Microsoft\WindowsApps` の物（ストアのアプリの呼び出し口）は、先頭でなければ数えない
- 2026-10-29 の手元では、`cmake` は Strawberry Perl の `C:\Strawberry\c\bin` の物が Kitware の CMake より先に見つかり、
  ユーザーの PATH に `jdk-21.0.9.10-hotspot\bin` がマシンと重ねて書いてあり、`JAVA_HOME` が `jdk-21.0.9.10-hotspot` を指していた
- `check.json` にはパスを入れない（§9.1）ので、`summary.env` に「切れている」と注意の数だけを出す

直す（画面の「選んだものを直す」か、手で打った `toolkeeper env --fix <ID>...`。定期の実行では直さない、§4）:

**画面で直せるのは、設定 `env_fix` を `true` にしたときだけ。既定は見るだけ**（2026-10-29 に決めた）。
`%SystemRoot%` と `C:\Windows` が同じだと分からない人には、確かめの窓を見せても判断の材料にならない。
PATH を壊すと関係の無いアプリまで起動しなくなり、それが ToolKeeper のせいだと結び付かないので「戻す」にもたどり着けない。
直せる物の大半は害の無い重複の整理で、得るものも小さい。見るだけでも、2 つある物や更新で切れうる物が分かる価値は残る。
CLI の `--fix` / `--undo` は設定に関係なく使える（コマンドを打てる人向け）。

| 行 | 直し方 |
|---|---|
| 変数が無い版のフォルダを指す | 隣のフォルダから、名前の前・大きい版・後ろが同じで、いちばん新しい物に向け直す（`jdk-21.0.9.10-hotspot` → `jdk-21.0.13.11-hotspot`。版は数で比べる。大きい版は越えない）。見つからなければ直し方なし |
| PATH の切れ | 上と同じ向け直し先があれば置き換える。無ければ PATH から消す |
| PATH の重複 | 後ろの方を消す |
| そのほか（版のフォルダ・2 つある・`;` で並べた変数） | 直し方なし（どれを使うかは人が決める） |

- 直し方が決まっているのは、正しい値が 1 つに決まる物だけ。変数や値を新しく作ることはしない
- 選んだ物は変数ごとにまとめて 1 回で書く（マシンの PATH を 3 か所直しても UAC は 1 回）
- 書く前に、選んだときの値と今の値を比べ、違えば何も書かずに止める（ほかで書き換えられた）
- ユーザーの変数は Python から `HKCU\Environment` に書く。マシンの変数は `scripts/env-set.ps1` を管理者として動かして書く
  （値は `<data>/env-request.json` に `\uXXXX` で渡す。スクリプトは ASCII だけで書くため）。どちらも値の型（`REG_EXPAND_SZ` など）を変えない
- 書いたら `WM_SETTINGCHANGE`（`Environment`）を送る。エクスプローラーから新しく開くプログラムに届く。開いたままのプログラムには届かない
- 書いた物は `<data>/env-history.jsonl` に足す（`{at, scope, name, old, new, changes}`）。「最後の変更を戻す」（`toolkeeper env --undo`）は、
  まだ戻していないいちばん新しい書き込みを 1 つ戻す（今の値が書いたときの値と違えば止める。戻した書き込みには `undo_of` を付け、それ自体は戻さない）
- `env-set.ps1` は 2026-10-29 に、試験用の HKCU のキー（`-TestKey`）で確かめた: 1 件だけの配列を読める、1 つでも値が違えば何も書かない、
  `REG_EXPAND_SZ` と `%SystemRoot%` と日本語のパスを保つ、無い変数は書かない

### 3.8 更新版の公開日

「最新」の版がいつ出たかを `latest_date`（`YYYY-MM-DD`）に入れる。分からなければ `null`（画面は「-」）。取り方は取得元で違う:

| 取得元 | 取り方 |
|---|---|
| winget（B・E の更新できる物だけ） | まず §3.6 の endoflife.date の `latestReleaseDate`（その系列の最新版と、版の先頭 3 つの数が同じときだけ。`21.0.13.0.2` と `21.0.13.1021` は同じ）。無ければ `winget show --id <ID> --exact --version <最新>` |
| 手で入れた PHP | endoflife.date の `latestReleaseDate` |
| Ghostscript | GitHub の releases の `published_at` の日付 |
| Cygwin・choco・winget の C | 取らない（Cygwin の版の一覧と choco には日付が無い。C は数が多く、見るだけなので引かない） |

- `winget show` の「リリース日」は登録する人の任意の項目で、書いていない道具がある（2026-10-29 の時点で Microsoft.OpenJDK.21・OpenJS.NodeJS.20）
- 見出しの語は言語で変わる（「リリース日」「Release Date」）ので使わない。字下げの無い行で塊に分け、`SHA256` の行がある塊（インストーラー）の中の、
  値が日付だけの行を拾う。日付の行も字下げされている。リリースノートや説明の中の日付は拾わない
- `winget show` は 1 件に 1〜6 秒かかる。引いた結果は `<data>/cache/winget-dates.json`（`{"<ID>@<版>": "日付" か null}`）に残し、次からは新しい版だけを引く。
  載っていなかった（`null`）ことも残す。今回の照合で使わなかった組は消す
- 引けなかった（winget が失敗した）ときは `null` にするだけで、`failed` には入れない（照合の失敗にしない）。cache にも残さず、次の照合でもう一度引く

### 3.9 通信の許可（ファイアウォール）

道具を上げると、Windows ファイアウォールの規則と道具の場所がずれる。規則はプログラムのパスで決まるので、
版の入ったフォルダが変わると、古い場所の規則が残り、新しい場所には規則が無い（初めて外から接続を受けるときに、Windows がまた許可を聞いてくる）。
また、許可を聞かれたときに許可しなかった物にはブロックの規則ができ、開発サーバにスマホなどからつながらない原因になる。
2026-10-29 の手元では、プログラムを指す規則 152 件のうち 47 件が無いプログラムを指し（`jdk-21.0.9.10-hotspot`・`jdk-17.0.14.7-hotspot`・nvm の古い Node・
EdgeWebView の古い版）、上げた後の `jdk-21.0.13` の `java.exe` には規則が無く、使っている `node` v24.22.1 と `C:\python314\python.exe` はブロックだった。

**見るだけ。規則は書き換えない**（消すには管理者が要り、システムの設定を書き換えるため。§3.7 の `env_fix` と同じ考え）。
`check` では読まず、`check.json` にも入れない（パスを含むため。§9.1）。画面を開いたときと「読み直す」で読む。

- `netsh advfirewall firewall show rule name=all verbose` を読む（管理者は要らない。0.2 秒）。出力は UTF-8 として読み、
  読めなければ OEM のコード ページ（日本語の Windows では cp932）で読む。2026-10-29 の手元（Windows 11 26200、OEM は 932）では、コンソールからでも
  コンソールの無い pythonw からでも UTF-8 だった。古い Windows の netsh は OEM で書くことがあるので、OEM も読めるようにしておく
- 見出しは言語で変わる（「規則名」「Rule Name」）ので、使う見出し（規則名・有効・方向・プロファイル・プロトコル・プログラム・操作）は
  日本語と英語の両方を持つ。「規則名」の行から次の「規則名」の行までを 1 つの規則とする
- プログラムを指す規則だけを出す（「任意」「Any」は出さない。サービスやストアのアプリの規則は道具に関係しない）
- TCP と UDP で 2 つに分かれている規則は、規則名・プログラム・操作・方向・有効・プロファイルが同じなら 1 行にまとめ、プロトコルを並べる
- 道具の印: 設定 `env_commands` のコマンドを、レジストリの PATH で探した場所（§3.7。ストアのアプリの呼び出し口は除く）と比べる。
  同じなら「使っている」、ファイル名だけが同じなら「ほかの場所」。PATH で見つかった物がリンクなら先をたどる（規則には本当の場所が入る。
  nvm の `nvm\nodejs\node.exe` は `nvm\v24.22.1\node.exe`、winget の `Links\ffmpeg.exe` は `Packages\...\ffmpeg.exe` を指す。2026-10-29 に、たどらないと
  ブロックの `node` に印が付かず、「規則が無い」と誤って出た）

| 状態 | 中身 | 並び |
|---|---|---|
| ブロック | 有効で、操作がブロック | 1 |
| 規則が無い | 使っているコマンドの場所に規則が無いが、同じファイル名のほかの場所には規則がある（上げて場所が変わった）。規則の無いコマンドすべては出さない（`git` などは外から接続を受けない） | 2 |
| プログラムが無い | 指す先が無い。上げたか消した物の残りで、害は無い | 3 |
| 許可 | 有効で、操作が許可 | 4 |
| 無効 | 有効でない | 5 |

同じ状態の中では、道具の印がある物を先にする。

## 4. 守ること

- **定期の実行（タスク）は調べるだけで、何も入れない。**入れるのは、人が画面で押したときか、`toolkeeper update` を手で打ったときだけ
- 例外は掃除（§11）だけ。消すのは、取り直せるか作り直せる物（キャッシュ・一時ファイル）に限る。掃除のタスクは「ToolKeeper check」とは別に、人が登録したときだけ動く
- 外に出すのは道具の名前だけ（GitHub・endoflife.date・Cygwin のミラー。winget と choco は自分の取得元に問い合わせる）
- トークンを扱わない
- 自分で取ったファイルは、SHA-256 と署名を確かめてから実行する（§3.3）
- プロセスを勝手に終了しない（§3.4）
- 管理者として常駐しない。権限が要る所はその場で UAC を出す

## 5. 実行

```
toolkeeper check            # 全部を調べ、<data>/check.json に書く。前回から増えた更新を出す
toolkeeper list             # check.json を表で出す
toolkeeper update <キー>... # 選んだものを上げる（キーは winget:<ID>、php、ghostscript、cygwin）
toolkeeper env              # 環境変数と PATH を調べて出す（§3.7。ネットに出ない、何も書き換えない）
toolkeeper env --fix <ID>...  # 出した行のうち、直し方のある物を直す（マシンの分は UAC が 1 回）
toolkeeper env --undo       # 最後の変更を 1 つ戻す
toolkeeper firewall         # ファイアウォールの規則のうち、プログラムを指す物を出す（§3.9。見るだけ）
toolkeeper status --json    # 使える状態か（RepoTether の「確かめる」が呼ぶ、§9）
toolkeeper clean            # 掃除で消す物と大きさを出す（§11。何も消さない）
toolkeeper clean --apply    # 掃除する
toolkeeper gui              # 画面
```

- `check` は道具ごとに独立して動かす。1 つが失敗しても（ネットが無い、Cygwin が無いなど）残りは出し、失敗した物は理由を付けて出す
- `update` は 1 つずつ順に動かす（winget は並べて動かせない）。結果を `<data>/history.jsonl` に足す
  （`{at, key, from, to, ok, code, reason, env, tail}`。`code` は `0x8A15002B` の形、`tail` は失敗したときの出力の最後の 20 行）
  - `env` は、その 1 件の前と後で、レジストリの環境変数（設定の `env_vars`）と PATH（マシン・ユーザー）が変わった所。
    インストーラが自分向けに書き換えることがある（2026-10-29、OpenJDK 17 を上げたら `JAVA_HOME` が 21 から 17 になり、PATH の先頭に 17 が入った。
    古い版を上げただけで、普段使う版が変わった）。変数は `{scope, name, old, new}`、PATH は `{scope, name: "PATH", added, removed, moved, head}`。
    成功でも失敗でも、変わっていれば出力に「環境変数が変わりました」と出す。レジストリを読めなければ比べない（上げるのは止めない）
  - 画面から呼ばれて途中で画面を閉じられても、出力を書けないことでは止まらない（書けない出力は捨てて最後まで続ける。
    2026-10-29、画面を閉じたら OpenJDK 11 が `OSError: [Errno 22]` で落ちた）
  - `reason` は失敗の理由（成功は `null`。後から足したので、無い記録は `tail` の最後の行を使う）。winget は出力が進み具合と
    「…終了コードで失敗しました: 1603」だけで、なぜかが分からない（2026-10-29 OpenJDK 17）。そこで `winget error <コード>` で
    winget の終了コードの意味を引き、出力の最後の行の末尾に数（インストーラ自身の終了コード。文は言語で変わるので数だけ見る）があれば、
    それも `winget error` で引く。例: `winget: アンインストール コマンドの実行に失敗しました` / `インストーラの終了コード 1603: Fatal error during installation.`。
    winget 以外は `tail` の最後の行
  - winget が失敗したら、その 1 件を始めた時刻より後に Windows インストーラーが Application のログに書いたエラー
    （`wevtutil qe Application` で `Provider=MsiInstaller`・`Level=2`、XML で読む）を `reason` に足す（`Windows インストーラー: Error 1730. …`）。
    MSI の本当の理由は、winget には「1603」としか届かない（2026-10-29 Strawberry Perl: `Error 1730. You must be an Administrator to remove this application.`）。
    文は製品と MSI の物で、Windows の言語では変わらない。DTD が入っていれば読まない
  - そのエラーが 1730（管理者でないと消せない）か 1925（全員向けに入れる権限が無い）なら、記録に `admin: true` を付ける。
    この MSI は `--silent` を外しても UAC の確認を出さない（OpenJDK とは違う）ので、管理者のターミナルで上げてもらう（§8）
  - 上げてよいのは `check.json` で区分が A・B、`updatable` の物だけ。1 つでも外れた物を選んだら、どれも動かさずに理由を出して止める
  - 手で入れた PHP（`php`）は選べない。§7 の乗り換えを案内する
  - winget の `0x8A15002B`（上げる物が無い）は、`winget list --id <ID> --exact` で入っている版を問い直す。
    版が変わっていれば（ほかで先に上げた）失敗にしない。前のままなら失敗にし、「winget はこの PC に入れられないと判断した。手で上げる」と出す。
    winget は、入れた範囲（PC 全体・ユーザー）・インストーラーの種類・CPU が定義と合わない版には上げない。
    NVM for Windows 1.1.12 は PC 全体に入っていて、winget の 2.0.1 は `Scope: user` だけなので、この終了コードで止まった（2026-12-18）。
    問い直せなければ、前と同じく失敗にしない
  - その版は、次の `check` から `notes` に `noupgrade` を付け、更新のボタンを付けない（`summary.updatable` にも数えない）。
    印は履歴（`code` が `0x8A15002B` で、`from` が今の版、`to` が今の最新）から付けるので、新しい版が出るか手で上げれば消える。
    `ok` は見ない（0.5.1 までは「済み」と書いていた）
  - 1 つが失敗したらそこで止め、残りは動かさない（「残りの N 件は動かしていません: 名前」と出す。履歴にも足さない）。
    同じ理由で続けて失敗し、UAC の確認だけが続くことがある（2026-10-29、OpenJDK 17 が失敗したあとも 21 に進んだ）。
    終わったら `check` をもう一度流して `check.json` を今の状態にする（`--no-check` で流さない）
- `check` と `update` は `<data>/lock` で排他する。取れなければ終了コード 3
- 終了コード: 0 成功、2 使い方の誤り・上げられない物を選んだ、3 実行中、4 調べられなかった取得元がある（`check`）、5 上げられなかった物がある（`update`）
- タスクスケジューラ: `scripts/register-task.ps1` が「ToolKeeper check」を登録する（既定は毎週月曜 9:00。逃したら次に動ける時。ネットが無ければ動かない。30 分で打ち切り）。
  登録するのは `check` だけで、`update` は登録しない（§4）。窓を出さないよう、LockWatch と同じく本体の `pythonw.exe`（`scripts/find-pythonw.ps1` が探す）で
  `scripts/toolkeeper-launch.py --log check` を動かす。`--log` は出力を `<data>/last-run.log` に書く（`pythonw` では標準出力が捨てられる）
- タスクはレジストリから環境を組み立て直して動くので、PATH を変えたあとでも新しい値で調べる。手で開いたままのターミナルから `check` を流すと、
  開いたときの古い PATH で調べる（2026-10-28、PHP の乗り換えのあとに古い PHP が「手で入れた物」として出た）。
  そのため PATH はレジストリから読み直す（§3.7）

`check.json` の形は §9.1。

## 6. 設定（`<app>/toolkeeper.json`）

| キー | 既定 | 意味 |
|---|---|---|
| `data_dir` | `<app>/data` | 結果とキャッシュの置き場 |
| `winget_update` | §2 の B の ID | 更新のボタンを付ける winget の ID。無い物は C |
| `cygwin_root` | `C:\cygwin64` | 無ければ Cygwin は調べない |
| `ghostscript` | `true` | Ghostscript を調べるか |
| `choco` | `true` | choco を調べるか（入っていなければ調べない） |
| `eol` | §3.6 の 5 つ（Node.js・Python・PHP・Microsoft の OpenJDK・Temurin） | `{"id": 正規表現, "product": endoflife.date の製品}` の並び |
| `choco_twins` | gh・marktext・microsoft-openjdk17・microsoft-openjdk-21・python314・Temurin11・visualstudio2019buildtools | choco の名前 → winget の ID（版が一致した物を 2026-10-28 に確かめた） |
| `cache_hours` | `24` | `setup.xz`・endoflife.date・GitHub を取り直す間隔 |
| `env_vars` | `JAVA_HOME`・`JDK_HOME`・`JRE_HOME`・`PHPRC`・`GS_LIB`・`PYTHONHOME`・`PYTHONPATH`・`NODE_PATH`・`PERL5LIB` | 見る環境変数（§3.7） |
| `env_commands` | `php`・`java`・`javac`・`python`・`node`・`git`・`gh`・`perl`・`cmake`・`ffmpeg`・`gswin64c`・`7z` | PATH に 2 つあるかを見るコマンド（§3.7）。通信の許可の道具の印にも使う（§3.9）。`bash`・`tar` などは Windows の物が先にあるのが普通なので入れない |
| `env_fix` | `false` | 画面の環境変数のタブに、書き換え（「選んだものを直す」「最後の変更を戻す」）を出すか（§3.7・§8）。`false` では見るだけ |
| `clean` | §11.2 の 10 個 | 掃除の対象の並び（§11） |

ファイルに書いたキーだけ既定値を置き換える。並びや表は丸ごと置き換える（足し合わせない）。全部の既定値は `toolkeeper.sample.json`。

## 7. PHP の乗り換え（1 回だけ、手で）

1. 今の拡張と設定を控える: `php -m`、`php --ini`、`php.ini`（`php.ini-development` と比べて、変えてある行を見る）
2. `winget install --id PHP.PHP.NTS.8.3 --exact`
3. `php.ini` を `C:\work\php-conf\php.ini` に写し、`extension_dir` を新しい展開先の `ext` に直す。ユーザーの環境変数 `PHPRC=C:\work\php-conf`
4. ユーザーの PATH から古いフォルダを外す（レジストリから展開せずに読み、`REG_EXPAND_SZ` のまま書く）
5. 新しいターミナルで、`where php` が winget のフォルダの 1 つだけ、`php -v` が新しい版、`php --ini` が `C:\work\php-conf\php.ini`、`php -m` が 1 と同じことを確かめる
6. 古いフォルダを直に指している物（IDE の設定、`.bat`、Web サーバの設定、タスク）を探して直す
7. 古いフォルダは、しばらく残してから消す

2026-10-28 に 8.3.7 → 8.3.36 で通した。変えてあったのは `memory_limit = 1024M`、`extension_dir`、拡張 16 個だけ。拡張の一覧は前と同じになった。
古いフォルダを指していたのは VS Code のユーザー設定の `php.validate.executablePath` だけ（`C:\Repos` と `C:\work` の設定ファイル、タスク、環境変数、JetBrains の設定を探した）。
古い `C:\work\php-8.3.7-nts-Win32-vs16-x64` はまだ残してある。

## 8. 画面（`toolkeeper gui`）

tkinter。LockWatch と同じ決まり（絵文字を使わない、下のボタン行を先に `side=BOTTOM`、タブは `ensure_notebook_style`、重い仕事は別のプロセスで CLI を呼ぶ）。

開き方は `scripts\toolkeeper-gui.cmd`（本体の `pythonw.exe` で `toolkeeper-launch.py gui`。黒い窓が出ない）。タブは「道具」「環境変数」「通信の許可」「履歴」。

道具のタブ:

- 上のボタン: 「選んだものを更新」「調べ直す」「定期実行を登録」「定期実行を解除」「前回のログを開く」。右に「C・D も出す」
- その下に `check.json` のまとめ（調べた時刻・更新できる数・サポート終了・新しい・調べられなかった取得元）と、`status` の中身（定期実行・winget・choco・Cygwin・Ghostscript・データの場所）
- 1 つの表に並べる: 選ぶ・区分・名前・入っている版・最新・公開日（§3.8。分からなければ「-」）・注意（サポート終了、choco と二重、pin の件数、手で入れた PHP など）。既定では C・D を隠す（サポート終了の物は出す）
- 押せる行は、区分が A・B で新しい版がある物だけ（手で入れた PHP は §7 の乗り換えが先なので押せない）。
  押せる行には `[ ]` の札を付け、マウスを乗せると行の色が変わり、指のカーソルになる。押すと `[x]` になり、行を黄色で塗って太字にする。
  表の上に「選んでいる物（件数）: 名前、…」を出す（`[x]` の札だけでは、ほかの `[ ]` と見分けられず、何を選んだか分からなかった。2026-10-29）。
  押せない行は灰色の文字にし、札を付けない。表の上にも「A・B の行を押すと選べる」と文字で書く
- 「選んだものを更新」は青で塗り（主役）、ほかのボタンは塗らない（脇役）。乗せる・押すで色が濃くなる。
  何も選んでいなくても押せない状態にはせず、押したら選び方を出す（vista テーマの押せない ttk.Button は枠が消え、ただの文字に見えた。2026-10-28 に画面で確かめた）
- 押すと、Cygwin を選んでいてそのプログラムが動いていれば名前を出して止める。そうでなければ、上げる物の名前と「UAC が出たら『はい』」を出して確かめてから、
  `toolkeeper update <キー>...` を別のプロセスで呼ぶ
- 動かした仕事の出力は下の欄に流す。winget の進み具合（`\r` で上書きされる行）は下のステータス行に出す
- winget は出力の先がパイプだと取り込みの進み具合を出さない（FFmpeg の約 200 MB で、「ダウンロード中 <URL>」のあと 3 分なにも出ず、止まって見えた。2026-10-29）。
  取り込みは Delivery Optimization が自分の場所で行い、winget の作業フォルダも取り込み先も終わるまで大きくならないので、取った量は外から見えない。
  インストーラが動いている間も出ない（Rustup は winget の中の隠れたコンソールで、古い部品 5,895 個・583 MB を 15 分以上かけて消していた。2026-10-29）。
  そこで `update` は、winget の出力が行の終わりで止まっている間、2 秒ごとに `\r  2:10 経過（winget は取り込みとインストールの間、進み具合を出しません）` を書く（ステータス行に出る）。
  次に winget が書くときは前に `\r` を付けて上書きさせる。winget が行の途中（自分の進み具合）で止まっているときは書かない。経過は履歴の `tail` に入れない
- 仕事が動いている間は、ボタンを押せない状態にする
- 更新が失敗で終わったら、エラーの窓を出す: 上げられなかった物と終了コード、`reason`、止めたので動かしていない物の名前
  （出力の欄は winget の進み具合で流れ、失敗したことも理由も目に入らなかった。2026-10-29）
- 成功でも失敗でも、インストーラが環境変数を書き換えていれば（履歴の `env`）、窓にその中身と「環境変数のタブで確かめる」を出す
  （失敗があればエラーの窓、無ければ注意の窓）
- 仕事が動いている間に「閉じる」か窓の x を押したら、「閉じても仕事は裏で最後まで続くが、出力と終わったときの知らせは見えなくなる。
  結果は履歴のタブで見られる」と出して確かめる
- 失敗の記録に `admin: true`（§5）があれば、エラーの窓のあとに「管理者のターミナルを開いて `winget upgrade --id <ID> --exact` を動かすか」を聞く。
  「はい」で `Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoExit','-NoProfile','-Command','winget upgrade --id <ID> --exact'` を動かす
  （UAC の確認が出る。窓は閉じないので結果を本人が読み、そのあと「調べ直す」を押す。ToolKeeper が動かした物ではないので、履歴には残らない）。
  ToolKeeper が裏で管理者として動かさないのは、コマンドと出力を本人に見せるため。ID は英数字と `.` `-` `_` `+` だけを通す

環境変数のタブ（0.2.0 までは「環境」。何のタブか分かりにくかった）: §3.7 の結果を表に（選ぶ・状態・種類・範囲（マシン・ユーザー）・名前・値・説明・直し方）。開いたときと「読み直す」で、レジストリから読み直す（速いので CLI を挟まない）。

- どの行でも、右クリックで「コピー（値）」「コピー（説明）」「コピー（直し方）」「コピー（行全体）」を出し、クリップボードに写す（表の文字は選べないため。
  直し方を手で打ち直さずに済むように）。空の欄の項目は押せなくする。行全体は「見出し: 中身」を 1 行ずつ。写したら下の行に「コピーしました」と出す。
  表の上の件数の横に「右クリックでコピー」と書く。`env_fix` に関係なく出す（写すだけで何も書き換えない）

- 既定（`env_fix` が `false`）は見るだけ。「選ぶ」の列・`[ ]`・「選んだものを直す」「最後の変更を戻す」・出力の欄を出さず、ボタンは「読み直す」だけ。
  列の見出しは「直し方（参考）」。行は押せないので、乗せても色も指のカーソルも変えない（全文の行は出す）。
  上に「ここでは書き換えない。PATH を書き換えると関係の無いアプリまで起動しなくなることがある。分からないときは触らずに、詳しい人に見てもらう」と書く
- 以下は `env_fix` が `true` のとき

- 切れている物を先に、正しい変数を最後に並べる。切れている行は赤、注意の行は茶、正しい行は灰色
- 押せる行は直し方が決まっている物だけ。道具のタブと同じく `[ ]` の札・乗せたときの色・指のカーソルで見せ、押すと `[x]` になる
- 列は選ぶ・状態・種類・範囲・名前・値・説明・直し方。説明は表にも出す（重複の相手が乗せなくても読めるように）
- 値と説明は長いので、どの行でも、マウスを乗せると表の下に全文（値と説明）を出す
- ボタン: 「選んだものを直す」（青で塗った主役）、「最後の変更を戻す」「読み直す」。直す・戻すは、書き換えの中身（何をどう変えるか、UAC が出るか）を出して確かめてから、
  `toolkeeper env --fix` / `--undo` を別のプロセスで呼ぶ。出力はタブの下の欄に流す
- 上に「マシンの変数は UAC が出る。新しく開いたプログラムにだけ届く。開いたままのターミナルや VS Code は開き直す」と書く

通信の許可のタブ（環境と履歴の間）: §3.9 の結果を表に（状態・道具・規則名・方向・プロファイル・プロトコル・プログラム・説明）。
開いたときと「読み直す」で読み直す（netsh は速いので CLI を挟まないが、画面は止めない）。

- 見るだけ。行は押せないので、乗せても色も指のカーソルも変えない。乗せた行の全文（プログラムと説明）を表の下に出す
- ブロックの行は赤、規則が無い行は茶、プログラムが無い行は黒、許可と無効の行は灰色
- 上に「道具に関係する物だけ」のチェック（既定は外す。全部出す）と、ブロック・規則が無い・プログラムが無いの数
- 上に「ここでは書き換えない。直すときは『セキュリティが強化された Windows Defender ファイアウォール』（`wf.msc`）で」と書く

履歴のタブ: `history.jsonl` を新しい順に（時刻・キー・前・後・結果・終了コード・理由）。失敗した行は赤。理由の複数の行は ` / ` でつなぐ。

## 9. RepoTether との受け渡し

RepoTether（`../RepoTether`）の「脆弱性」タブの隣に「道具」タブを置き、ToolKeeper の結果を出す。LockWatch の組み込み方と同じ形にする。

- **RepoTether は見るだけ。**`check.json` を読み、`toolkeeper status --json` を呼ぶだけで、`update` は呼ばない。
  更新は「ToolKeeper を開く」で ToolKeeper の画面（`toolkeeper gui`）を出し、そこでする（UAC、数分かかる Cygwin、プロセスを閉じてもらう場面があるため）
- 脆弱性タブの中には混ぜない。脆弱性タブはプロジェクトごとの行の表で、ToolKeeper の結果は PC 全体で 1 つ
- ToolKeeper は RepoTether を呼ばない。RepoTether が無くても ToolKeeper は単独で動く
- RepoTether 側を作るのは、ToolKeeper の `check` が動いてから

「道具」タブの中身（RepoTether 側の案）:

| 部分 | 中身 |
|---|---|
| タブの数 | `summary.updatable`（A・B の更新できる件数）＋ `summary.eol`（サポート終了の件数） |
| 表 | 区分・名前・入っている版・最新・注意。重いもの（サポート終了 → A → B → C・D）の順 |
| ボタン | 「ToolKeeper を開く」「結果を読み直す」 |
| 下の欄 | ToolKeeper の場所、「確かめる」（`status --json` の中身を出す） |

### 9.1 `check.json`（ToolKeeper → RepoTether）

`<data>/check.json`。`check` のたびに丸ごと書き直す（一時ファイルに書いてから `os.replace`）。

```json
{
  "schema": 1,
  "toolkeeper": "0.1.0",
  "checked_at": "2026-10-28T10:00:00+09:00",
  "summary": {"updatable": 17, "eol": 2, "new": 3, "failed": 1},
  "items": [
    {"key": "winget:Gyan.FFmpeg", "tier": "B", "name": "FFmpeg", "installed": "8.1", "latest": "9.0.2",
     "updatable": true, "latest_date": "2026-09-20", "eol": null, "new": true, "notes": []},
    {"key": "winget:OpenJS.NodeJS.20", "tier": "E", "name": "Node.js", "installed": "20.9.0", "latest": "20.20.2",
     "updatable": true, "latest_date": "2026-03-24", "eol": {"product": "nodejs", "cycle": "20", "date": "2026-04-30", "state": "ended"}, "new": false, "notes": []},
    {"key": "cygwin", "tier": "A", "name": "Cygwin", "installed": "3.6.0-1", "latest": "3.6.12-1",
     "updatable": true, "eol": null, "new": false, "notes": ["running:mintty.exe"],
     "packages": {"installed": 77, "outdated": 38, "names": ["bash", "cygwin"]}},
    {"key": "choco:gh", "tier": "D", "name": "gh", "installed": "2.87.2", "latest": "2.103.3",
     "updatable": true, "eol": null, "new": false, "notes": ["twin:winget:GitHub.cli"]}
  ],
  "failed": [
    {"source": "ghostscript", "reason": "GitHub に接続できない"}
  ]
}
```

- `schema` は形の版。項目を足すだけなら上げない。名前や意味を変えたら上げ、RepoTether は知らない `schema` なら読まずに「ToolKeeper を更新してください」と出す
- `checked_at` が古ければ（8 日より前）、RepoTether は「定期実行が止まっている」と出す
- `tier` は `A`〜`E`。更新のボタンを付けてよいのは `A` と `B` だけ（RepoTether は付けないが、ToolKeeper の画面と同じ判断に使う）
- `updatable` は新しい版があるか。`summary.updatable` は `tier` が A・B で `updatable` の物の数。
  Cygwin は本体の版が同じでもパッケージが古ければ `true`（`packages` に数と、古い物の名前を 50 個まで）
- `installed`・`latest` は winget などが出したままの文字（`< 3.14.7`、`7.1.9 (48550)` もある）。大小は比べない
- `latest_date` は `latest` の版の公開日（§3.8）。分からなければ `null`。後から足したので、無ければ `null` とみなす
- `eol.state` は `ended`（終了）・`soon`（90 日以内）・`ok`。分からなければ `eol` が `null`
- `new` は前回の `check` に無かった更新（同じ `key` で `latest` が変わったものも含む）。初めての `check` では全部 `false`
- `notes` は短い印の並び: `twin:<key>`（choco と winget で二重）、`pinned`（choco の pin）、`pinned:<件数>`（winget の pin。`key` が `winget:(pinned)` の行）、
  `running:<名前>`（Cygwin のプロセスが動いている）、`manual`（手で入れた PHP。§7 の乗り換え）、`old:<版>`（Ghostscript の古い版も入っている）、
  `same`（winget は更新ありと出すが、版の書き方が違うだけで同じ物。§3.1。`updatable` は `false`）、
  `noupgrade`（winget がこの版をこの PC に入れられないと判断した。§4。`updatable` は `true` のまま、更新のボタンは付けない）
- `failed` は調べられなかった取得元と理由。1 つが失敗しても `items` は残りの分を出す
- `summary.env` は環境変数と PATH（§3.7）で「切れている」と注意の数（後から足したので、無ければ 0 とみなす）。中身は `<data>/env.json`（パスを含むので RepoTether には渡さない）
- 手元のパスは入れない（RepoTether が画面の画像を撮ることがあるため。場所は `status` で返す）

### 9.2 `toolkeeper status --json`

RepoTether の「確かめる」と、ToolKeeper の画面の上の欄が使う。速く返す（ネットに出ない、winget も呼ばない）。

```json
{
  "toolkeeper": "0.1.0",
  "schema": 1,
  "data_dir": "C:\\Repos\\mywork\\ToolKeeper\\data",
  "last_check": "2026-10-28T10:00:00+09:00",
  "task": {"registered": true},
  "sources": {"winget": "1.29.380", "choco": "2.5.1", "cygwin": "C:\\cygwin64", "ghostscript": true}
}
```

- `task` はタスクスケジューラの登録を `schtasks /query /tn "ToolKeeper check"` の終了コードで見る（登録は `scripts/register-task.ps1`）。
  次の実行時刻は出さない（`schtasks` の一覧の見出しが言語で変わるため）
- 道具が無ければ `sources` のその値を `null` にする（Cygwin を入れていない PC など）
- `clean` は掃除（§11）の状態: `{"registered": タスク「ToolKeeper clean」があるか, "last": 最後に掃除した時刻か null, "failed": その回に失敗した対象の数}`（0.5.0 で足した。無ければ掃除を使っていないとみなす）
- `winget --version` と `choco --version` だけは呼ぶ（どちらも 1 秒以内）

### 9.3 exe で配る（Python の要らない形）

RepoTether の「道具」から入れれば、Python も clone も無しで使えるようにする（2026-11-13、RepoTether の docs/tools-install.md。LockWatch の design.md §9.1 と同じ形）。
Release に `ToolKeeper-<版>-win-x64.zip` を付ける。中身は `ToolKeeper/` の 1 つのフォルダで、PyInstaller の onedir で固める（`scripts/build-exe.cmd`、`scripts/toolkeeper.spec`）。

| ファイル | 役目 |
|---|---|
| `toolkeeper.exe` | コンソール用。コマンドとして呼ぶ（RepoTether が `status --json` などの出力を読む。画面が `check` などを呼ぶのもこちら） |
| `toolkeeperw.exe` | 窓を出さない版（pythonw に当たる）。画面（`toolkeeperw.exe gui`）と定期実行（`--log check`）が使う |
| `_internal/` | 2 つの exe が共有する Python と ToolKeeper の中身 |
| `scripts/*.ps1` | 定期実行の登録（隣に `toolkeeperw.exe` があれば Python を探さずにそれを使う）、Ghostscript の入れ替え（§3.3）、マシンの環境変数（§3.7） |
| `toolkeeper.sample.json`・`README.md`・`LICENSE`・`CHANGELOG.md` | |

- 設定（`toolkeeper.json`）とデータ（`data/`）は exe の隣に置く（§6）。zip には入れない。
  **更新は zip の中身だけを入れ替え、`toolkeeper.json` と `data/` には触らない**（入れ替える側の約束。RepoTether の「道具」がこれを守る）
- 固めるのは Python 3.13（Tk 8.6）と PyInstaller 6.22.3 以上

## 10. 決めていないこと

- 新しい更新を知らせる手段（Windows の通知、Slack、画面を開いたときだけ、RepoTether の「道具」タブの数（§9））
- choco と二重の物の外し方（`choco uninstall <名前> -n` で choco の記録だけ消せるかを確かめる）。外し終われば `choco_twins` は要らなくなる
- FFmpeg のように大きい版が上がる物を B に置いたままにするか（2026-10-28 は B に置くと決めた）

## 11. 掃除（`toolkeeper clean`）

2026-12-02 に足した。開発の道具とエージェント（Claude Code）が置いて行く一時ファイルとキャッシュは、成功したらほぼ二度と使わないのに、消す仕組みが無くて溜まり続ける。
作者の PC（2026-12-01）では `%TEMP%` が 9.6GB（6,121 件のうち 4,624 件が 30 日より前）、そのうち Claude Code の scratchpad が 2.5GB（約 430 セッション分）、
`~/.claude/file-history` が 313MB、npm のキャッシュが 2.8GB、pip が 901MB、pnpm が 857MB、uv が 20.2GiB、Docker の仮想ディスクが 35.8GB だった。

### 11.1 決まり

- **消すのは、取り直せるか作り直せる物だけ。**消すと困るのは「次に使うときに取り直す時間」と「古い会話の一時ファイルや巻き戻しが使えなくなる」くらいの物に限る
- `toolkeeper clean` は消す物と大きさを出すだけで、何も消さない。`--apply` を付けたときだけ消す
- 定期の実行は `scripts\register-task.ps1 -Clean` で登録したときだけ（タスク「ToolKeeper clean」、`--log clean --apply`）。「ToolKeeper check」には混ぜない
- **使っている物は消さない。**フォルダは中のいちばん新しいファイルの時刻で古さを決める（使っているフォルダは中の何かが新しい）。
  消す前に名前を変えてみて、変えられなければ（中のファイルを開いているプロセスがある）その 1 つを飛ばす。名前を変えてから中を消すので、消しかけの物が元の名前で残らない
- リンク（シンボリックリンク・ジャンクション）はたどらない。リンクそのものだけを消す
- 中身は `\\?\` を付けた書き方で読み・消す。長いパスが有効でない Windows でも 260 文字を超える物を消せる
  （2026-12-02、試験が `%TEMP%` に残した 349 文字のパスが「パスが見つかりません」で消せなかった）
- 消し切れなかった物（2026-12-02 は、管理者で動いたインストーラが残した `is-*.tmp\_isetup` で、自分には読む権限しかなかった）は名前を元に戻し、
  「消せなかった」として数えて出力と履歴の `reason` に出す。対象の失敗にはしない（毎週同じ物で失敗が出続けると、本当の失敗が埋もれる）。
  名前を変えたまま止まった物（`.tk-clean-<番号>` が付いた物）は、次の回に元の名前として扱って消し直す。
  途中まで消すとフォルダの時刻が新しくなるので、印の付いた物は古さを見ない
- 根（ドライブの根・ホーム・Windows・Program Files）を対象にした設定は、その対象を失敗にして何も消さない
- 対象ごとに独立して動かす。1 つが失敗しても残りは動かす。結果は `<data>/clean-history.jsonl` に足す
  （`{at, name, ok, removed, bytes, kept, stuck, reason, tail}`。`kept` は使っていたので飛ばした数、`stuck` は消し切れなかった数、`tail` はコマンドの出力の最後の 5 行）
- 排他は `<data>/clean.lock`（`check` とは別。掃除が長くかかっても `check` を止めない）
- 終了コード: 0 済み、3 実行中、5 失敗した対象がある。出力は `--log` で `<data>/last-clean.log`（`check` の `last-run.log` とは別）

### 11.2 対象（設定 `clean`）

対象は 2 種類。フォルダの中の物を消すか、道具自身の掃除のコマンドを動かすか。

| キー | 意味 |
|---|---|
| `name` | 名前（出力と履歴に出す） |
| `enabled` | `false` なら動かさない（既定 `true`） |
| `path` | フォルダ。`%TEMP%`・`%LOCALAPPDATA%`・`%USERPROFILE%`・`~` を展開する。無ければ飛ばす |
| `glob` | `path` の中のどれを消すか（既定 `*`。`*/*-*-*-*-*` のように深さも書ける） |
| `exclude` | `glob` に当たっても消さない物（`path` からの相対パスの glob、大文字小文字は区別しない。`["claude"]`） |
| `older_than_days` | この日数より前から触っていない物だけ消す |
| `every_days` | この日数ごとに、`glob` に当たる物を古さに関係なく全部消す（前に済んだ時刻は `<data>/clean-state.json`）。`run` にも使う |
| `run` | フォルダの代わりに動かすコマンドの並び（`[["uv", "cache", "prune"]]`）。先頭のコマンドが PATH に無ければ飛ばす |
| `if` | `run` の前に動かすコマンド。0 以外で終われば飛ばす（Docker が動いていないなど） |

既定の 11 個（`config.py` の `DEFAULTS`）:

| 名前 | 中身 | 消し方 | 消して困ること |
|---|---|---|---|
| `temp` | `%TEMP%` の直下。`claude` は除く（`claude-scratchpad` に任せる） | 7 日より前 | ほぼ無い（Windows のディスク クリーンアップも 7 日より前の一時ファイルを消す） |
| `claude-scratchpad` | `%TEMP%\claude\<プロジェクト>\<セッション>` | 30 日より前 | 古い会話に出てくる一時ファイルが開けない |
| `claude-scratchpad-s` | `%TEMP%\claude\s\<番号>`（新しい Claude Code の scratchpad。名前に `-` が無く、上の glob に当たらない） | 30 日より前 | 同上 |
| `claude-file-history` | `~/.claude/file-history/<セッション>` | 30 日より前 | 30 日より前の会話を巻き戻せない |
| `npx` | `%LOCALAPPDATA%\npm-cache\_npx` | 30 日より前 | 次の npx で取り直す |
| `npm-cache` | `%LOCALAPPDATA%\npm-cache\_cacache` | 30 日ごとに全部 | 次の install で取り直す |
| `pip-cache` | `%LOCALAPPDATA%\pip\cache` | 30 日ごとに全部 | 同上 |
| `pnpm-cache` | `%LOCALAPPDATA%\pnpm-cache` | 30 日ごとに全部 | 同上（パッケージの目録） |
| `uv` | `uv cache prune` | 7 日ごと | 無い（どこからも辿れない物だけ消す） |
| `docker` | `docker builder prune -f --filter until=720h`、`docker image prune -f`、`docker container prune -f --filter until=720h`（`docker info` が通るときだけ） | 7 日ごと | build cache を作り直す。volume と、名前の付いたイメージは消さない |
| `playwright-mcp-profiles` | `%LOCALAPPDATA%\ms-playwright\mcp-chrome-*`（Playwright MCP のブラウザのプロファイル） | 60 日より前。**既定は `enabled: false`** | サイトのログインの状態が消える |

`temp` を 30 日でなく 7 日にした理由（2026-12-02 に `%TEMP%` を見た）: Visual Studio Installer が約 84MB の写し（`<8 文字>.<3 文字>\` に `vs_layout` など）を
ほぼ毎日 1 つ残し、30 日では 2.5GB ほど溜まり続ける。インストールの部品置き場（`tul0fiig\` に Android NDK・Windows SDK、4.3GB）も 30 日待つ理由が無い。
`claude` を除くのは、7 日 Claude を使わないだけで、続きを開ける会話の scratchpad まで丸ごと消えるため。
使っている物（WSL の `swap.vhdx`、VS Code の更新の途中の物）は名前を変えられないか、中が新しいので残る。

Claude Code の `cleanupPeriodDays` が既定の 30 日なら、`claude-scratchpad` と `claude-file-history` は Claude Code 自身が消す。
会話の記録を残すためにこの値を大きくすると、scratchpad（会話の記録と同じ寿命）と file-history も消えなくなるので、ToolKeeper で消す
（code.claude.com の claude-directory のページ、2026-12-01 に確かめた）。

入れていないもの（2026-12-01 に確かめた理由）:

- **uv のキャッシュを全部消す（`uv cache clean`）。**Windows の uv はキャッシュから `.venv` へハードリンクで置くので、20.2GiB のうち 16.1GiB は各プロジェクトの `.venv` と同じ実体で、
  キャッシュから消しても空かない。キャッシュにしか無いのは 4.1GiB で、消すと次の `uv sync` が取り直す
- **Playwright の古いブラウザ。**`ms-playwright` に版が 3〜4 つずつ残っていたが、どれも今あるプロジェクトの `node_modules`・`.venv`・uv のキャッシュの中の Playwright が
  使っている版だった（`.links` の先の `browsers.json` で確かめた）。Playwright は `playwright install` のたびに、どこからも使われなくなった版を自分で消す。最新だけ残すと、古い版を使うプロジェクトが毎回取り直す
- **Docker の仮想ディスクを縮める。**中で消しても `docker_data.vhdx` は小さくならない。縮めるには管理者で diskpart の compact が要るので、ToolKeeper はしない
- **会話の記録（`~/.claude/projects`）、`node_modules`・`target`・`.venv`。**消すと作り直せない物か、作り直しが重い物
