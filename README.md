# HR trend watching

Static site with the monthly HR trend watching digest, deployed on Netlify.

- `index.html` renders the issues; newest issue on top, archive in the dropdown.
- `data/index.json` lists issue ids (`YYYY-MM`).
- `data/YYYY-MM.json` holds one issue: `summary`, `signals[]` (title, section, area, geo, date, sources[], fact, comment, digest, tags). `digest` is a one-sentence plain-language gist shown in a ✨ bubble right under the title of each card. International practices and the vacancies block were removed at the user's request (2026-12-01): only Russian-market signals.

A new issue for the previous month is added automatically each month (by the 15th): add `data/YYYY-MM.json`, append its id to `data/index.json`, commit to `main`. Netlify redeploys on push.

Rules for the monthly run:
- Every signal must have a non-empty `digest`: one plain-language sentence (about 15–30 words) with the gist of `fact` and `comment`, no recommendations.
- If `data/index.json` already lists the previous month's issue, do not recreate or overwrite it.
