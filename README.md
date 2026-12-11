# スピードキューブ 全種目力ランキング

WCAの公開データから、十種競技型の採点表(パラメータは params.json に固定)で全選手の全種目力を計算し、世界・大陸別・国別のランキングをGitHub Pagesで公開します。データは毎週火曜日(UTC 3:00)に自動更新されます。

## 公開までの手順

1. GitHubで新しい公開リポジトリを作り、このフォルダの中身をすべてアップロードする(`.github` フォルダも含む)。
2. リポジトリの Settings → Pages を開き、Source を「GitHub Actions」にする。
3. Actions タブで「Weekly update」を選び、「Run workflow」で1回目を手動実行する。
4. 数分後、`https://<ユーザー名>.github.io/<リポジトリ名>/` で公開される。

## ファイル構成

- `params.json`:採点パラメータ(T1000、b、c)。週次更新では変更されない。
- `scripts/build.py`:WCAのエクスポートを取得し、`site/data/` にランキングのJSONを書き出す。
- `site/index.html`:ランキングの表示ページ。
- `.github/workflows/update.yml`:週次の自動実行とGitHub Pagesへの公開。

手元で試すには、エクスポートのTSVを展開したフォルダを指定して `python scripts/build.py --local フォルダ` を実行し、`site` フォルダで `python -m http.server` を起動します。

## 注意

- WCAのエクスポートの形式のメジャーバージョンが変わると、ビルドは安全のため停止します。その場合はWCAの変更点を確認してスクリプトを直してください。
- ページ下部の出典表記はWCAのエクスポート利用条件に基づくものです。公開前に https://www.worldcubeassociation.org/export/results の最新の条件と文言を確認してください。
- 大陸別ランキングには、エクスポートの countries と continents の表を使います。
