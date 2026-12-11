# Vendored fonts

## NotoSansTC-Regular.ttf

- Source: `notofonts/noto-cjk` — `Sans/Variable/TTF/Subset/NotoSansTC-VF.ttf`
- Build: instantiated at `wght=400` with `fontTools.varLib.instancer`
- License: SIL Open Font License 1.1 (see `OFL.txt`)
- SHA-256: `14ef3c1c296d527d42df5f717f12d42a7aa676ce24404e0f5b491726ec340158`
- Used by: `src/report/fonts.py` (ReportLab PDF subset embedding and matplotlib charts)

Why vendor it:

- ReportLab's built-in `UnicodeCIDFont("STSong-Light")` is not embedded and uses a
  Simplified Chinese CMap; some readers show blank CJK glyphs and Traditional
  characters may be substituted.
- System fonts (PingFang, Heiti, Microsoft JhengHei) are not available on every
  machine, so charts and PDFs would differ across platforms.

The font is committed so report generation is deterministic and does not need
network access. To regenerate the static instance:

```bash
curl -L -o /tmp/NotoSansTC-VF.ttf \
  https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/Variable/TTF/Subset/NotoSansTC-VF.ttf
uv run python - <<'PY'
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
font = TTFont("/tmp/NotoSansTC-VF.ttf")
instantiateVariableFont(font, {"wght": 400}, inplace=True, updateFontNames=True)
font.save("assets/fonts/NotoSansTC-Regular.ttf")
PY
shasum -a 256 assets/fonts/NotoSansTC-Regular.ttf
```
