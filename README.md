# Antigravity 日本語化ツール

Windows・macOS の **Antigravity デスクトップ版** と **Antigravity IDE** を自動検出し、それぞれの内部ファイルに日本語の表示処理を組み込んだコピーを作ります。2種類を同時に導入でき、どちらか一方だけインストールしている場合も使えます。

**[ツールをダウンロード（ZIP）](https://github.com/AncestorBird/Antigravity-Japanese/archive/refs/heads/main.zip)**

## 使い方

1. [Python 3.9以降](https://www.python.org/downloads/) を用意します。macOSで日本語版のアプリコピーを作る場合は、下記の署名用証明書も用意してください。
2. ZIPをすべて展開し、起動中のAntigravityとAntigravity IDEを終了します。両方のアプリをコピーできる空き容量が必要です。
3. **Windowsは `Japanese.cmd`、Macは `Japanese.command`** を開きます。メニューで **1** を選ぶと、見つかったアプリの日本語版を作ります。
4. IDEの「ファイル」「編集」などの標準メニューも日本語にするには、同じツールをもう一度開いて **4** を選びます。IDE自身の拡張機能ストアからMicrosoftの日本語言語パックを導入するため、この操作にはインターネット接続が必要です。
5. **2** でデスクトップ日本語版、**3** でIDE日本語版を起動します。IDEはこのメニューから開くと日本語ロケールで起動します。Finderなどから直接開く場合は、IDEのコマンドパレットで `Configure Display Language` → `日本語 (ja)` を選んで再起動してください。

### Macの署名

このツールは、元のGoogle署名を検証し、日本語版のコピーを**自分のMacの証明書**で署名します。キーチェーンに秘密鍵付きの **Apple Development** または **Developer ID Application** 証明書が必要です。

初めての場合は、Xcodeの「Settings」→「Accounts」でApple Accountを追加し、自分のチームの「Manage Certificates…」→「+」から「Apple Development」を作成します。ローカル開発には無料のPersonal Teamも使えます。署名時にmacOSから秘密鍵の利用許可を求められたら、ダイアログで対象を確認してください。[AppleのアカウントとPersonal Teamの説明](https://developer.apple.com/support/compare-memberships/)

有効な証明書が1つなら自動で選びます。複数ある場合は、メッセージに表示される証明書のSHA-1を環境変数 `AG_JAPANESE_SIGN_IDENTITY` に指定して起動してください。証明書の準備前でも **4** のIDE用言語パックは使えます。公式IDEで `Configure Display Language` を実行すると標準メニューに反映できます。

## 日本語になる範囲

| 対象 | 翻訳する部分 |
| --- | --- |
| デスクトップ版 | ホームやログイン画面、設定、ボタン、ツールチップなどのアプリ画面。「Google で続行」「ログインできませんか？」など |
| IDE独自画面 | ウェルカム画面、エージェント管理画面、Antigravityパネルの見出し・ボタン・ツールチップなど |
| IDE標準画面 | 日本語言語パックを追加すると、ファイル・編集・表示・実行などのメニューに反映 |

辞書には4,254件の固定対訳を収録しています。ファイル名、編集内容、入力値、会話本文は翻訳対象から外しています。IDEの別フレームで表示されるログイン・チャット画面、デスクトップ版のOSネイティブメニュー、一部の新しい文言には英語が残ります。

## 保存場所・更新・復元

メニューの **5** で、元のアプリと日本語版の場所を確認できます。日本語版のコピーは次の場所に保存されます。

| OS | 保存先 |
| --- | --- |
| Windows | `%LOCALAPPDATA%\Antigravity-Japanese\apps` |
| macOS | `~/Applications/Antigravity 日本語版` |

公式アプリを更新したら、すべて終了して **1** をもう一度実行してください。公式版のファイルからコピーを作り直します。通常は元のアプリと同じユーザープロファイルを使います。Macは署名元が変わるため、初回にアクセス許可や再ログインを求められることがあります。

公式版に戻すには、日本語版を終了して **6** を選び、元のアプリを開きます。別途導入したIDE言語パックと自分の表示言語設定はIDE側で管理できます。以前の言語を使うには `Configure Display Language` で選び、必要に応じて拡張機能欄から「Japanese Language Pack」を削除してください。

## インストール先を手動で指定する

展開したフォルダーで実行してください。macOSの例を示します。

```sh
python3 localize.py install --app "/Applications/Antigravity.app" --app "/Applications/Antigravity IDE.app"
python3 localize.py language-pack --app "/Applications/Antigravity IDE.app"
python3 localize.py open --target ide
```

Windowsの例です。

```powershell
py -3 localize.py install --app "D:\Apps\Antigravity" --app "D:\Apps\Antigravity IDE"
py -3 localize.py open --target desktop
```

片方だけ作成・復元したいときは、`install` または `restore` に `--target desktop` か `--target ide` を追加します。Macでランチャーの実行権限が展開時に失われた場合は、展開したフォルダーで `bash Japanese.command` を実行できます。

## 検証範囲

- Windowsデスクトップ版2.35.2とIDE 2.9.0の公式x64配布ファイルで、日本語版の同時作成と復元をLinux上で検証しました。全41,045ファイルを照合し、コピー内の差分はデスクトップ版の `app.asar`、IDEの `preload.js` とそのチェックサムを格納する `product.json` のみでした。Windows ARM64版2.35.2でもデスクトップ版のアーカイブを検証しました。
- macOS向けApple Silicon配布物（デスクトップ版2.35.2、IDE 2.9.0）で対象ファイル、署名対象、整合性情報を確認しました。Windows・macOS実機での起動と手元の証明書での署名は未検証です。
- 同じ版のLinux製品で画面を起動し、日本語表示を確認しました。Chromiumで動的表示・編集内容の除外も検証しています。テストは `python3 -m unittest discover -s tests -v` で実行できます。

非公式のコミュニティツールです。固定対訳の出典とMITライセンスは [辞書のライセンス](runtime/DICTIONARY-LICENSE.txt) に記載しています。
