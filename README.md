# Screenshots for fix/layout-balance (never merge this branch)

Full-page screenshots of each changed page, logged in with the test account, reduced motion
(nothing waits on scroll), every `<details>` opened. Names: `<page>-<width>-<theme>.png`.

- `before/`: main at afc4f65. `after/`: fix/layout-balance.
- Pages: metodologjia, eksploro, institucioni, kompania, vleresimet, llogaria, rreth
  at 390, 1280, 1440, 1920 and 2560 px, light and dark. `kreu-390-*`: the opened table view
  no longer scrolls the page sideways on a phone.
- `scroll/`: Eksploro modelin in the viewport (900 px tall; the 1280 dark ones are 720 px),
  scrolled to 0, 600, 1500 and 2600 px, with the "Vetëm një ofertues" weight at 1,00 so the
  chart shows moves. `eksploro-bar-wrapped-1024.png`: the bar forced to wrap to three lines;
  the panel moves down with it.
