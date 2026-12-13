# Syphon

The website for Syphon, a sampling app for Mac, iPhone and iPad. [misery.co/syphon](https://misery.co/syphon/)

## Run locally

Use Node.js 24 and npm. A fresh checkout needs the licensed VC Henrietta Regular webfont at `assets/fonts/henrietta.woff2`. To make the website subset from the installed font on a Mac, use FontTools with WOFF2 support.

```sh
pyftsubset "$HOME/Library/Fonts/VCHenrietta-Regular.otf" --flavor=woff2 \
  --unicodes=U+0000-00FF,U+2000-206F,U+2190-21FF,U+2212 \
  '--layout-features=*' --output-file=assets/fonts/henrietta.woff2
npm ci
npm run dev
```

Run `npm run build` and `npm run preview` to serve the production build on localhost. The footer links to Changelog, Compatibility, Guides, Community presets, Support and Privacy.

The directory at `/syphon/guides/` links to a static how-to at `/syphon/export-formats/<slug>/` for each bundled format. To add one, enter its name, title and summary in `export-formats/catalogue.js` and write the instructions in `export-formats/<slug>/index.html`. Vite wraps the instructions in the shared guide layout and includes the page in the production sitemap.

## Community presets

The download page is in `community-presets/index.html`. The files under `public/presets/` are portable Syphon capture settings. Omit hardware device IDs, destination paths and bookmarks from contributed files.

For the TENORI-ON set, rileyjshaw recorded all 239 normal voices at MIDI note 60 and velocity 100, with a ten-second hold. Each WAV includes release time. The split uses stereo RMS over 9.75–10.00 seconds after subtracting each channel’s mean. The lower quartile across recordings measured −86.88 dBFS (interface noise). Signals at least twice that RMS (−80.86 dBFS) went into Pads, including long decays still above the threshold. The remaining voices went into Plucks. The [Yamaha voice list](https://jp.yamaha.com/files/download/other_assets/4/314164/tnrw_tnro_en_om_a0.pdf#page=119) gives the separate kit and user program addresses.

## Link previews

The build adds the tags in `shared/share-card.html` to every page in the sitemap, filled from the page’s own title, description and canonical URL. Their image is `public/art/share-card.png`. Its source, `scripts/share-card.html`, lays out the cover at 1200 × 630 with the site’s stylesheets and artwork. Render it again with Google Chrome after a change to the cover:

```sh
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --user-data-dir="$(mktemp -d)" \
  --hide-scrollbars --force-color-profile=srgb --window-size=1200,630 \
  --screenshot="$PWD/public/art/share-card.png" "file://$PWD/scripts/share-card.html"
```

LinkedIn caches previews. After publishing a change, run the page through [Post Inspector](https://www.linkedin.com/post-inspector/) to refresh it for new posts and messages.

## Publish

A push to `main` in `miseryco/syphon` triggers GitHub Actions. The Pages workflow decrypts `assets/fonts/fonts.tar.gpg` with the repository secret `FONT_ARCHIVE_PASSPHRASE`, builds with Vite, and uploads `dist/`. The archive contains the Henrietta webfont subset. Git ignores the local WOFF2 file. The organization’s Pages domain supplies the project URL.

At release, upload the signed, versioned DMG as a release asset in `miseryco/syphon`, then copy the matching signed `appcast.xml` from the app’s release staging directory to `public/appcast.xml`. Preserve the feed bytes. The build uses Python 3 to read its highest stable Mac build and renders the same DMG URL in the existing-customer link on the home page. Sparkle reads the published feed at `https://misery.co/syphon/appcast.xml`. Future releases use the same sequence.

The old download page redirects existing links to the installer on the home page. An existing `VITE_DOWNLOAD_URL` can supply a fallback link until the first feed ships. The default mount point is `/syphon/`. Use `VITE_BASE_PATH` for a different mount point. Local builds read both settings from `.env.local`.

## Refresh the artwork

The site builds from the checked-in WebP images, PNG favicons and silent MP4s. Run `uv run --with pillow python scripts/prepare-art.py --brand-only` to refresh just the app icons and favicons. This uses Icon Composer from Xcode 27 or later to export the macOS Default and Dark renditions of `../sample-syphon/App/AppIcon.icon`. Set `DEVELOPER_DIR` for an alternate Xcode installation, or pass `--icon-document` to use the same document from another checkout.

To refresh the animated source icons, put Blender and FFmpeg with libx264 on your path. The script renders the light-edition scenes from the sibling `sample-syphon/` app checkout with the same Blender recipe as the native app. Each glass vessel holds its own amber current. The MIDI cable’s current follows its curved bore. Each WebP poster supplies the silhouette for its video. To reuse native light frames, pass `--frames /path/to/light/Frames`. To refresh individual sources, pass `--icon Plugin`, `--icon MIDI-Device` or `--icon Audio-File`. The option is repeatable.

The current Mac, iPhone and iPad captures are in the app checkout’s `build/store-screenshots/selected/raw/`. The mobile lightbox sources are `iphone-notes.png`, `iphone-format-menu.png` and `ipad-plugin.png`. The capture script generates the inline Mac images and the full-size lightbox views for all three platforms. Mac window captures carry the display’s colour profile, so the script converts them to sRGB. The MIDI patches image is cut 14 px inside the popover, clear of its rounded corners. The inline iPhone and iPad images come from transparent Mockuuups Studio exports. The script resizes the exports, saved beside the captures as `iphone-notes-framed.png`, `iphone-format-menu-framed.png` and `ipad-plugin-framed.png`. Its WebP files are lossless, except for the detailed synth panel on the iPad, which it saves at quality 90. Pass `--workspace /path/to/build` to use another copy of the app’s build directory.

For an iPhone image, search Mockuuups Studio for “front view iPhone 18 Pro”, import the 1206 × 2622 capture and export a PNG at its original size, 1066 × 2198. Export again whenever a capture changes. A new capture pasted into an old export leaves rough edges at the screen’s rounded corners. The export format image shows the Format menu page of the iPhone app’s settings with every format switched on. `iphone-format-menu-test.patch` beside that capture holds the UI test that took it. Apply it in a temporary worktree of the app, and set the simulator’s clock to 9:41 first.

For the iPad image, open “Transparent iPad Pro 11″ Mockup” under Personal in Mockuuups Studio, import the capture and export a PNG at its original size, 1865 × 2582. The frame’s screen is 1668 × 2388, the same as the 11-inch iPad Pro (2nd generation) that took this capture.

```sh
uv run --with pillow python scripts/prepare-art.py
uv run --with pillow python scripts/prepare-captures.py
```
