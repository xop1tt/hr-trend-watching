# HR trend watching

Static site with the monthly HR trend watching digest («Тренды HR»), deployed on Netlify at https://hr-trend.netlify.app (Netlify project `hr-trend`, site id c8665c1f-6543-4804-b607-73b864d47e82). The site was renamed from hr-trend-watching on 2026-12-02 at the user's request: the old hr-trend-watching.netlify.app address no longer works, so always link https://hr-trend.netlify.app in notifications.

- `index.html` renders the issues; opens the newest issue; older issues via the «Календарь публикаций» and «Ранние публикации ›» buttons at the bottom.
- Look (since 2026-12-02): news-portal style — warm cream background with peach glow, Montserrat light headlines + Inter body, outline pill filters with terracotta accent, terracotta «Коротко о месяце» block, front page laid out like the reference: «Коротко о месяце» terracotta block at the top next to the month title (above the filters); then 3 columns (signals 2–3 left, signal 1 large in the centre, signals 4–5 right), the rest in a 3-column grid where titles, ✨ digests and dates line up row by row (CSS subgrid); cards without a photo get a placeholder with the signal number; cards show photo, title, ✨ digest and meta, and «Читать полностью» opens the fact, comments and sources. Sticky header shrinks on scroll; the home page shows the whole issue without filters; the «Категории» dropdown in the header opens a separate category page (`#/c/<all|rore|ru|ai>[/<topic>,<topic>]`, shareable link) where several topics can be selected at once (a card matches any selected topic); the background glow drifts slowly (off with reduced motion). Light and dark themes: defaults to the system setting; the sun/moon switch (no stars or cloud, per Макс) in the top bar saves the choice in localStorage (`theme`).
- Text length limits so cards line up (Макс, 2026-12-02): `title` ≤ 70 characters, `digest` ≤ 120, each `summary` item ≤ 120. `scripts/trends.py` trims automatic issues to these limits (`LIMITS`); keep them when writing issues by hand.
- `data/index.json` lists issue ids (`YYYY-MM`).
- `data/YYYY-MM.json` holds one issue: `summary`, `signals[]` (title, section, area, geo, date, sources[], fact, comment, comment_ad, digest, tags, image, cats), and an optional `company` block (title, about, channel, site, items[]) shown at the end of the issue as a separate category. `digest` is a one-sentence plain-language gist shown in a ✨ bubble right under the title of each card. International practices and the vacancies block were removed at the user's request (2026-12-01): only Russian-market signals.

## Automation (no AI, since 2026-12-02)

Issues are produced by GitHub Actions (`.github/workflows/trends.yml`) with a plain Python script, no language model and no Claude session (the user's decision on 2026-12-02):

- **Daily, 07:17 MSK** — `python scripts/trends.py collect`: reads the RSS feeds listed in `scripts/sources.json` and the public page https://t.me/s/roregroup, scores each item by HR keywords, and stores the relevant ones in `data/pool/YYYY-MM.json` (by publication month). The pool is committed to `main`; Netlify skips redeploys when only `data/pool` changed.
- **3rd of the month, 09:44 MSK** — `python scripts/trends.py build`: takes the previous month's pool, merges near-duplicate headlines, picks up to 10 items (max 3 per topic, at least 5 or nothing is published), and writes `data/YYYY-MM.json`:
  - `fact` = first paragraph of the source text, `digest` = its first sentence, `summary` = the top 3 headlines;
  - `cats`, `tags` (`ai`) and `geo` (Москва) by keyword rules; photos (feed image, og:image or Telegram photo) are downloaded into `images/YYYY-MM/`;
  - the «ГК Родная Речь» block from the channel's HR-related posts (vacancies, team, awards, appointments, office life), up to 5;
  - no analytic `comment` / `comment_ad` — they need a language model; the page hides them when empty and marks the issue as collected automatically.
- If the month is already in `data/index.json`, `build` does nothing. Both steps can be run by hand: Actions → «Тренды HR» → Run workflow (`task`: collect / build, optional `month`).
- On pull requests that touch `scripts/`, the workflow only does a dry run of the sources (no commit).

To tune what gets in, edit `scripts/sources.json`: `rss` feeds, `hr_keywords` (regex → weight), `min_score`, `exclude`, `categories` (regexes per topic, fixed list of 7), and the `company` block settings.

The November 2026 issue was written by hand (with comments); later issues are automatic.
