# Statera Sigma daily Instagram posts

- `post_bank.json` — the posts (topic rotation: split → service → games → company). Headline words in *stars* are gold.
- `statera_post.py BANK ID OUT_DIR` — renders one post. `png` → 1080x1350 feed image. `anim` → 1080x1920 Reel MP4 (9 s) + GIF + cover PNG.
- `used.txt` — one line per posted item: `date | id | kind`. The daily job picks the first unused post in bank order.
- Rendered media go in `statera/posts/` (served raw from GitHub for Metricool).
