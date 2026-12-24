# BEVM logo

[main.blood](main.blood) path traces the ruby and draws the letters from distance fields. It uses only the Blood standard library, with no fonts, images or other packages, and is not part of the BEVM workspace.

`bevm-light.png` is for light pages and `bevm-dark.png` for dark ones. Both are 1440 by 400 RGBA with a transparent background. They share the same alpha and ruby pixels and differ only in the text colour, `#16191e` and `#f0f3f6`.

## Reproduce

You need [Blood 0.0.22](../build.md), Clang 18, libLLVM 20.1 and ImageMagick 6. Run this from `docs/art` in Bash. ImageMagick only encodes the PNGs.

```bash
work=$(mktemp -d)
blood check
blood lint
blood build --release -o "$work/ruby"
"$work/ruby" 1440 400 2500 "$work/bevm"
for theme in light dark; do
  convert "$work/bevm-$theme.pam" -strip -define png:exclude-chunks=date,time \
    -define png:compression-level=9 "PNG32:bevm-$theme.png"
done
git diff --stat -- .
```

An empty diff means both files match byte for byte. The renderer takes a width, a height, samples per pixel and an output name. Use `600 167 100` for a quick preview.

## Limits

Random seeds are fixed, so thread count does not change the image. The committed files came from Linux x86-64 with ImageMagick 6.9.12-98. Another processor, compiler or encoder version may change some bytes. The render takes about 30 seconds on 8 cores. The ruby refracts a virtual studio rather than the page behind it.

This work belongs to [issue 60](https://github.com/mazshakibaii/bevm/issues/60).
