[English](ACE.en.md) · [日本語](ACE.md) · [简体中文](ACE.zh-CN.md) · [繁體中文](ACE.zh-TW.md)

# ACE Music v1 Flash の構成

[setup_ace.py](setup_ace.py) が `%LOCALAPPDATA%\Cuelody\ace` に専用の環境を作ります。既存の Python やほかの ACE の環境は変更しません。

## 導入するもの

| 項目 | 版 | 取得元 |
|---|---|---|
| ACE Music のコード | [v0.4.4](https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/tag/v0.4.4)、コミット `bfce8631e4bb70566bf9a6b9f28dfa998af9cfde` | GitHub |
| 重み（lm、dit、decoder） | [`24af681c6be59f85cca8213a898de2e0b854ea04`](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/tree/24af681c6be59f85cca8213a898de2e0b854ea04)、17件、約10.6 GB | Hugging Face |
| Python | CPython 3.14.11 | uv |
| PyTorch | 2.14.0+rocm10.1.0 | [AMD](https://stable.repo.amd.com/rocm/whl-next/) |
| そのほかのパッケージ | [ace.lock](ace.lock) | PyPI、AMD |

配布ファイル、パッケージ、重みはすべて SHA-256 で照合します。GPU の種類を変えた場合だけ、パッケージの照合は版の一致までになります。

## 規約

ACE Music のコードは [Apache-2.0](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/v0.4.4/LICENSE) です。重みには別の [コミュニティーライセンス](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/24af681c6be59f85cca8213a898de2e0b854ea04/LICENSE) が適用されます。導入時に全文の場所を表示し、同意を確認します。全文は `ace\MODEL-LICENSE.txt` に保存します。ROCm の条件は [AMD のライセンス一覧](https://rocm.docs.amd.com/en/docs-10.1.0/about/license.html) を参照してください。

## 対応する GPU

動作を確認したのは Radeon RX 9070 GRE（`gfx1201`、12 GB）と Windows 11 の組み合わせだけです。ほかの Radeon は `--gpu-target gfx1100` のように種類を指定して導入できますが、動作は未確認です。NVIDIA の GPU と CPU だけでの生成には対応していません。

言語モデルは nanovllm の 4 ビット、音声側は PyTorch で動かします。最初の GPU（`cuda:0`）を使います。

## 再検査

v0.4.3 から更新する場合は、先に実行中の生成が終わるのを待ち、Editor を閉じて `cuelody stop --wait` でサービスを停止します。[更新手順](../docs/SETUP.md#7-更新)でエンジンと ACE を更新してください。既知の旧版 CLI のみを自動更新します。新しい ZIP と展開した実行ファイルを照合してから置き換えます。重みの版、Python と ROCm の依存関係は変わりません。

導入済みの環境で [setup_ace.py](setup_ace.py) をもう一度実行すると、重みを照合し、GPU で行列を計算して確かめます。推論中は `--skip-gpu-check` を付けてください。

~~~powershell
uv run engine/setup_ace.py
~~~

環境を作り直す場合は、`cuelody stop --wait` の後に `ace\rocm` と `ace\environment.json` を別の場所へ移して再実行します。重みはそのまま使われます。

ハードリンクで共有した重みは、どちらかの場所で上書きすると両方が変わります。別の版を試すときは別のフォルダーに置いてください。

## 動作

管理プロセスだけが ACE のサービスを起動します。空いているポートで `acemusic service start` を実行し、応答した版とモデルの構成を照合してから依頼します。自分で起動した ACE のサービスが動いている場合は、構成が合えば利用し、止めません。合わない場合は二重に起動せず待機します。

サービスがメモリ消費の少ない設定で再試行中の場合は、進捗に表示します。失敗した場合は ACE が返した原因を表示します。Editor の部分再生成は専用の Python プロセスで動き、サービスの自動再試行は使いません。

ログは `logs\ace.log`、`ace\config\acemusic\service.log`、`ace\songs\logs` にあります。ACE の内部の履歴は `ace\songs` に残ります。
