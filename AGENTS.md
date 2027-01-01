# Cuelody の開発から本番反映まで

Codex と Claude Code の共通ルール。手順を変更するときはこのファイルを更新する。導入コマンドは [docs/SETUP.md](docs/SETUP.md)、ACE Music の固定バージョンは [engine/ACE.md](engine/ACE.md) を参照する。

## 作業範囲

| 段階 | 対象 | 完了条件 |
|---|---|---|
| 開発（dev） | 変更ごとの短期ブランチ `feature/<内容>` | 実装、検証、差分の確認 |
| 統合 | `main` | 検証済みの変更を統合し、GitHub の `origin/main` と照合 |
| 版の確定 | `vX.Y.Z` の注釈付きタグ | GitHub 上のタグが検証済みのコミットを指すことを確認 |
| 本番（prd） | 指定した安定版タグから導入したアプリ | 実際の起動と動作、導入した版を確認 |

- 常設の `dev`・`prd` ブランチは作らない。開発依頼では開発と検証まで進める。
- 「main に反映」は対象のコミット、統合、GitHub への反映まで。「タグを付ける」「導入済みアプリに反映」「GitHub Release や配布 ZIP を公開」はそれぞれ依頼された範囲で行う。まとめて依頼された場合は同じ確認を繰り返さない。
- `main` の更新やタグ作成だけで、導入済みアプリ、ACE Music、ファイル関連付けを変更しない。

## 1. 開発環境を分ける

1. `git status -sb` と現在のブランチを確認する。新規作業は最新の `main` を起点にし、継続作業は対応するブランチを使う。既存の変更や未追跡ファイルを保護する。
2. 実装とテストは開発用の作業フォルダーで行う。検証用の曲は複製し、試聴 WAV、測定記録、ログは `checks/` など Git 管理外に置く。モデル、個人設定、ビルド成果物もコミットに含めない。
3. エンジンや ACE の導入検証は、別の Windows ユーザーまたは隔離したプロセス環境で行う。`LOCALAPPDATA`、`APPDATA`、`USERPROFILE` と実際の書き込み先を確認する。`CUELODY_HOME` は Editor のエンジン選択用で、導入先は分離しない。`setup.py --agents none` でもエンジンとランチャーは更新される。
4. 開発中は本番の `.aim` 関連付けを維持する。検証用 Editor で `Register.cmd` を実行しない。

## 2. 検証して main へ統合する

コード変更に対応するテストを追加・更新する。統合前に開発環境のリポジトリ直下から次を実行する。文書だけの変更では差分、参照先、記載したコマンドを確認する。

```powershell
& "$env:LOCALAPPDATA\Cuelody\env\Scripts\python.exe" -B -X utf8 -m unittest discover -s engine
if ($LASTEXITCODE -ne 0) { throw 'エンジンのテストに失敗しました' }
Push-Location -LiteralPath editor -ErrorAction Stop
try {
    npm.cmd test
    if ($LASTEXITCODE -ne 0) { throw 'Editor のテストに失敗しました' }
} finally {
    Pop-Location
}
```

- `npm.cmd test` は型検査、ビルド、編集ロジックと画面のテストを含む。
- 生成処理や ACE の変更は、対象機能を実機でも確認する。部分再生成はビルド後に `editor` で `.\node_modules\.bin\electron.cmd test/smoke.cjs --ace-take` を実行する。保存した曲を開き直し、履歴の選択範囲と、範囲外のマスターが元の波形と一致することを確認する。音質の比較では指示とシードをそろえ、試聴用 WAV を残す。
- `git diff --check` とステージした差分を確認し、対象の変更だけを統合する。統合時に内容が変わった場合は影響するテストを再実行する。検証の失敗や未確認事項は明示し、失敗した内容を本番に進めない。
- `main` への反映後は `git ls-remote origin refs/heads/main` とローカルの `main` のコミット ID を照合する。共有履歴を強制更新しない。

## 3. バージョンとタグを確定する

1. `v2.2.0` を起点にすると、互換性のある不具合修正はパッチ `v2.2.1`、機能追加はマイナー `v2.3.0`、互換性を壊す変更はメジャー `v3.0.0`。リリース候補には `v2.3.0-rc.1` のように接尾辞を付ける。
2. Cuelody の版を `engine/mm_util.py` の `VERSION`、`editor/package.json`、`editor/package-lock.json` でそろえる。管理用 Python で `tools/build_composition_api.py` を実行し、生成された OpenAPI、README、導入手順の版とパスを確認する。ACE Music の版と `.aim` の形式は独立して管理する。
3. 版番号の変更も通常の開発ブランチで行い、テストして `main` に統合する。タグの対象コミットで `editor` の `npm.cmd run dist` を実行し、EXE と ZIP の内容、版番号を確認する。
4. ローカルとリモートの既存タグを確認する。検証済みの `main` 上のコミット ID を明示して `git tag -a` でタグを作る。対象のタグだけを push し、`git ls-remote --tags origin` の `^{}` が対象コミットと一致することを確認する。公開済みタグは付け替えず、修正は新しい版にする。

## 4. 指定された安定版を本番へ反映する

1. 安定版タグとコミット ID を確認し、作業中の変更が混ざらない別のクリーンな作業フォルダーでその版を使う。開発用の環境変数が残っていないことを確認する。
2. `cuelody status` で実行中のジョブがないことを確認する。編集中のデータを保護して Editor を閉じ、待機中のサービスは `cuelody stop --wait` で停止する。旧版、設定、登録先を記録し、変更対象を復旧できるように退避する。
3. `uv run engine/setup.py` でエンジンを更新する。ACE の版も変わる場合は `uv run engine/setup_ace.py` を実行し、CLI と Python パッケージの版、重みの照合、GPU 検査を確認する。新しい利用規約への同意は本人に委ねる。
4. 同じタグからビルドした ZIP をリポジトリ外の `%LOCALAPPDATA%\Cuelody\Editor\Cuelody <版番号>` に展開する。`CUELODY_HOME` を未設定にして、そのフォルダーの `Register.cmd` で `.aim` の起動先を更新する。既存の曲や設定、別アプリの関連付けを保護する。
5. `cuelody --version` と `cuelody doctor` を確認する。本番用 EXE で既存曲のコピーを開き、導入先のエンジンが使われることと変更した機能を確認する。失敗時は以降の反映を止め、影響を確認して退避した版と登録先から復旧する。

完了時は、実際に反映した範囲、該当するコミット・タグ、導入した版、検証結果、残る問題を報告する。
