# Branding / integration icon

`dtsu666_meter.svg` is an **original mark** (a neutral energy-meter motif). It
is intentionally **not** the CHINT corporate logo, which is CHINT's trademark.

Home Assistant 2026.3 and newer reads the icon from the integration itself:

```
custom_components/dtsu666_meter/brand/
  icon.png      # 256 x 256, transparent background
  icon@2x.png   # 512 x 512
```

Both files are rendered from the SVG. Render them again when the SVG changes.
Older Home Assistant versions show a generic placeholder.
