# How this repo works

This repo is both the GitHub profile README and the site at **www.thedubes.com** (GitHub Pages, custom domain via `CNAME`, `.nojekyll` so `index.html` is served as-is). Both are about the projects, and both are generated from the same data.

## Data flow

```
key-projects.json ──┐
                    ├─► .github/scripts/update_projects.py ─┬─► projects.json ─► index.html (fetched in the browser)
GitHub API ─────────┘                                       └─► README.md (sections between <!-- NAME:START/END --> markers)
```

`.github/workflows/update-projects.yml` runs the script daily at 9:00 UTC, on manual dispatch, and whenever `key-projects.json` or the script changes on `main`.

For each public, non-fork repo the script collects:

- the latest commit (message, sha, date) and commits per week for the last 12 weeks
- commits in the last 30 days, excluding bots
- the latest release, if any
- whether the repo has a `CLAUDE.md`, shown as "Built with Claude Code"
- stars, language, topics, description

It also builds the "Leader board" feed: each project's newest commit, one row per project, newest first, merge commits skipped.

## Automation

Everything runs on GitHub Actions with the built-in `GITHUB_TOKEN`; no extra secrets are needed except `CLAUDE_CODE_OAUTH_TOKEN` for the two Claude workflows. Run any of them by hand from the Actions tab (Run workflow).

| Workflow | When | What it does | A red run means |
|---|---|---|---|
| Update Projects | Daily 9:00 UTC, and on pushes that change the config or script | Validates `key-projects.json`, then regenerates `projects.json`, `weekly.json`, `metrics.json` and the README | The config is invalid (the log names the exact problem), or the GitHub API failed. The site keeps yesterday's data. |
| Site Health Check | Daily 15:00 UTC | Loads the live site; checks it's up, its data is under 48 hours old, and every repo link and screenshot loads | The site is down, the daily update has silently stopped, or a repo or screenshot link broke. |
| Weekly Recap | Mondays 12:00 UTC | Posts last week's recap (score, Claude share, top project, stars and followers gained, releases, 12-week trend) as an issue labelled `weekly-recap`, then closes it. Set `CLOSE_RECAP` to `"false"` in the workflow to leave them open. | Last week's numbers aren't final yet (re-run after the daily update) or `weekly.json` has no entry for that week. |
| Validate | On pull requests that touch the config, site, scripts or workflows | Checks `key-projects.json` against the GitHub API, runs the tests, and syntax-checks the page's JavaScript | The PR would break the site or the daily run. |
| Dependabot | Mondays 6:00 Eastern | Opens one grouped pull request bumping the pinned Action versions | Not a workflow; merge its PR when Validate is green. |
| Release | When a `vX.Y.Z` tag is pushed | Publishes a GitHub release with the notes from `versions.json` | The tag has no matching entry in `versions.json`. |
| Snake | Daily 6:00 UTC | Builds the contribution-snake SVGs for the README | |
| Claude Code, Claude Code Review | `@claude` mentions; pull requests | Claude answers issues and PRs. Review skips Dependabot and fork PRs, which can't read secrets. | |

Scripts live in `.github/scripts/` and their tests in `.github/scripts/tests/`. Run them locally with `python3 -m unittest discover -s .github/scripts/tests`.

## Weekly high score

The "High score" section is an arcade scoreboard computed by the same daily run from real commit data (no AI-written text, so it can't drift from the facts):

- **Score** is commits this week, one point each. Weeks run Monday to Sunday in the `timezone` set in `key-projects.json` (default `America/New_York`). Merge commits and bot commits don't count.
- **Profile README look**: GitHub strips CSS, fonts and scripts from READMEs, so the daily run draws the site's look as SVG cards in `assets/profile/` (top bar with the Pac-Man run, stats strip, headline, high-score board, pixel headings), each in a dark and a light version that `<picture>` swaps to follow the viewer's GitHub theme. The pixel fonts are OFL-licensed subsets embedded in each SVG. Links stay as plain markdown so they remain clickable. The code is `.github/scripts/profile_cards.py`; keep its colors in step with `index.html`.
- **Metrics strip** (between the Pac-Man lane and the headline, and the METRICS line at the top of the README): total stars, followers and forks across your public non-fork repos. Star gains come from GitHub's star timestamps, so they're exact from day one; follower changes come from the daily snapshots in `metrics.json` and appear once a snapshot 30 days old exists.
- **Repo views** need a `TRAFFIC_TOKEN` repo secret: a fine-grained token with read-only *Administration* access to your public repos (the built-in Actions token can't read traffic). Without it, views are left out. GitHub keeps only 14 days of traffic, so `metrics.json` keeps the daily totals.
- **Site visitors** use [GoatCounter](https://www.goatcounter.com) (free, open source, no cookies, so no consent banner). Sign up, pick a site code, turn on *Settings > Allow adding visitor counts on your website*, and put the code in `"goatcounter"` in `key-projects.json`. Empty turns it off.
- **HI-SCORE** is the best week on record. `weekly.json` stores one entry per week and is never trimmed, so the record outlives the 12-week window the API provides. A week is final once the following Monday's run has written it.
- **With Claude** is the share of commits carrying a Claude Code trailer (`Co-Authored-By: Claude`). It's a floor: commits made without the trailer count as unassisted.
- **Streak** is consecutive days with a commit, counting back from today (or yesterday if today has none).
- Only public repos that appear on the site are counted. To change the timezone, edit `timezone` in `key-projects.json`.

## Where do I edit...?

| I want to change | Edit |
|---|---|
| Which projects are spotlighted or featured, their order, taglines, screenshots | `key-projects.json` |
| A project's description in "Everything else" | The repo's description on GitHub |
| The intro paragraph | `.hero-about` in `index.html` and the blockquote in `README.md` (keep them in sync) |
| Layout, colors, copy around the lists | `index.html` |
| What data is collected, how the weekly score is computed, or how the README tables look | `.github/scripts/update_projects.py` |
| The wording and layout of the weekly recap issue | `.github/scripts/weekly_recap.py` |
| What the health check treats as a failure (for example the 48-hour limit) | `.github/scripts/health_check.py` |
| Fonts, colors, scanlines | The `<style>` block in `index.html` (palette tokens at the top, font tokens in `:root`) |
| Timezone for the weekly score | `timezone` in `key-projects.json` |
| Update schedule | `.github/workflows/update-projects.yml` |

Never hand-edit `projects.json` or the content between `<!-- NAME:START/END -->` markers in `README.md`; the daily run overwrites them. A featured repo that was renamed, made private or archived is dropped from the site, and the run logs a warning annotation naming it.

## Versions

The site has a version (shown in the footer, with a brief history) that is separate from the daily data. **Daily runs never change it.** It moves only when the site, scripts or config are changed by hand:

```bash
python3 .github/scripts/release.py minor "One or two lines on what changed."   # major | minor | patch
git add -A && git commit -m "..."
git tag -a v1.1.0 -m v1.1.0 && git push origin main --follow-tags
```

`release.py` writes the entry to `versions.json`; pushing the tag triggers the Release workflow, which creates the GitHub release from it. Major is a redesign or breaking config change, minor a new feature, patch a fix or copy tweak.

## The site's extras

- **Most active tiles**: the busiest projects of the last 30 days, ranked, with a 12-week activity strip. Chosen automatically (see `top_count`).
- **Pac-Man**: runs across the screen at random intervals, either chased by ghosts or chasing scared ones. Skipped for visitors who prefer reduced motion, and in print.
- **Sound**: off by default because browsers block audio until a visitor interacts. The "Sound" button in the nav turns on chiptune waka-waka and remembers the choice (`td-sound` in localStorage).

## Choosing what's featured

Edit `key-projects.json`:

| Field | Purpose |
|---|---|
| `featured` | Curated repos (title, tagline, platform, screenshot), listed under "More projects" in this order unless they make the top tiles. `title`, `tagline`, `platform` and `image` (a path inside that repo) are optional. |
| `top_count` | How many highlight tiles to show at the top (0 to 6, default 4). The daily run picks the repos with the most commits in the last 30 days; a quiet month shows fewer tiles. Nothing to maintain by hand. |
| `featured[].why` | One-line pitch shown on a repo's highlight tile when it makes the top (falls back to `tagline`). |
| `featured[].path` | Optional folder inside the repo (e.g. `spritemove`). The card links to that folder instead of the repo root. |
| `exclude` | Repos never shown. |
| `coop` | Other people's projects you contribute to (`repo` as `owner/name`), shown under "Co-op mode" with only your commits and merged PRs. A repo name listed in `pinned` also gets a top tile. Optional: `title`, `why` (tile pitch), `tagline`, `my_part`, `platform`, `image`, `image_ref` (branch or commit holding the image), `branch` (also count commits on an unreleased branch), `links`. These don't count toward the weekly score. |
| `include_forks` | Forks to treat as your own work (forks are hidden by default). |
| `activity_items` / `activity_weeks` | Rows on the leader board (one per project) and weeks in the activity strip. |

Every other public, non-fork repo appears automatically under "Everything else". Private and archived repos are never listed.

## Running locally

```bash
GITHUB_TOKEN=$(gh auth token) python3 .github/scripts/update_projects.py
python3 -m http.server 8000   # then open http://localhost:8000
```

`index.html` has to be served over HTTP (not opened as a file) because it fetches `projects.json`.

## Other workflows

- `snake.yml` builds the contribution-snake SVGs into the `output` branch (used in the README).
- `statusline/` is an unrelated backup of the Claude Code statusline config.
- `claude.yml` and `claude-code-review.yml` hook Claude Code into issues and PRs.
