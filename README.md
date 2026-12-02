# HR trend watching

Static site with the monthly HR trend watching digest («Тренды HR»), deployed on Netlify at https://hr-trend.netlify.app (Netlify project `hr-trend`, site id c8665c1f-6543-4804-b607-73b864d47e82). The site was renamed from hr-trend-watching on 2026-12-02 at the user's request: the old hr-trend-watching.netlify.app address no longer works, so always link https://hr-trend.netlify.app in notifications.

- `index.html` renders the issues; opens the newest issue; older issues via the «Календарь публикаций» and «Ранние публикации ›» buttons at the bottom.
- `data/index.json` lists issue ids (`YYYY-MM`).
- `data/YYYY-MM.json` holds one issue: `summary`, `signals[]` (title, section, area, geo, date, sources[], fact, comment, digest, tags, image, cats), and an optional `company` block (title, about, channel, site, items[]) shown at the end of the issue as a separate category. `digest` is a one-sentence plain-language gist shown in a ✨ bubble right under the title of each card. International practices and the vacancies block were removed at the user's request (2026-12-01): only Russian-market signals.

A new issue for the previous month is added automatically each month (by the 15th): add `data/YYYY-MM.json`, append its id to `data/index.json`, commit to `main`. Netlify redeploys on push.

Rules for the monthly run:
- Every signal must have a non-empty `digest`: one plain-language sentence (about 15–30 words) with the gist of `fact` and `comment`, no recommendations.
- Every signal and every `company` item should have `image`: the URL of the main preview photo of the source news (its og:image / twitter:image, or the photo of the Telegram post). Use an image specific to that news, never a site logo or generic placeholder; if there is none, omit `image` (the card then shows without a photo). On phones the photo is a small preview at the top of the card; on desktop it is the card background fading from the photo on the left into a muted tone of the photo on the right.
- Every signal and every `company` item must have `cats`: 1–2 topics from this fixed list only (they drive the sub-filters under each top filter): «Рынок труда и подбор», «Зарплаты и льготы», «Право и регулирование», «Обучение и удержание», «HR-бренд и культура», «ИИ и технологии», «Оргструктура и управление». Put the main topic first; do not invent new topics.
- If `data/index.json` already lists the previous month's issue, do not recreate or overwrite it.
- Every issue includes the `company` block «ГК Родная Речь» (advertising holding RoRe Group; added at the user's request on 2026-12-02). Sources: Telegram channel https://t.me/roregroup (readable at https://t.me/s/roregroup or per post at tg.me/roregroup/<id>) and the holding's site https://rore.group/. Press (Sostav, AdIndex, AKAR) and the holding's vacancies on hh.ru may confirm or add facts. Take only items dated in the issue month.
  - Keep `title` "ГК Родная Речь", `channel` "https://t.me/roregroup", `site` "https://rore.group/" and a one-sentence `about`.
  - `items[]`: 3–6 items in the same card format as signals (title, area, date, fact, comment, digest, sources[]). Each item needs a non-empty `digest`, same rule as signals.
  - What counts: HR-relevant news of the holding: hiring and «Вакансии месяца» posts, management and structure changes, employer brand (awards, rankings, messages to teams), corporate culture and internal events, internships and training. Merge the month's award posts into one item. Skip pure client-case posts, webinars and voting calls unless they say something about people or teams.
  - These items are not counted in the 7–10 signals and do not go into `summary`. If the month had nothing HR-relevant, omit `company`; the page then hides the block.
