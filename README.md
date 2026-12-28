# Weighing the Evidence

Data dashboards and short posts on contested questions in theology, politics, health and money.
Built with [Quarto](https://quarto.org), published to GitHub Pages, with one data pipeline per dashboard.

## How it fits together

Every dashboard is built the same way:

```
pipelines/<name>/            ETL: extract raw data, clean and compute, write CSVs
   sources/                  hand-kept inputs (scored actions, VE estimates, …)
   pipeline.py or run.sh     the pipeline itself
dashboards/<name>/
   data/*.csv                the pipeline's output (committed, so every build is reproducible)
   data/_refresh.json        when it last ran and from what; shown on the page
   index.qmd                 the page: Python loads data/, Observable JS draws charts and controls
```

- **One technology for every page:** a Python cell reads the CSVs (`site_helpers.load`) and passes them to Observable JS with `ojs_define()`. Charts use Observable Plot; controls (fund pickers, filters, the trade planner's inputs) use Observable Inputs. Everything runs in the reader's browser, so there's no server to keep alive.
- **Heavy work lives in the pipelines, not the pages.** Pages only read small CSVs, so a site build takes seconds.
- **Every pipeline uses `pipelines/common.py`** to write its CSVs and record its refresh.

## Pipelines and schedules

| Dashboard | Pipeline | When it runs | Needs |
|---|---|---|---|
| Raw Materials of New Energy | `pipelines/minerals/run.sh`: `fetch.py` downloads USGS historical statistics (DS140), USGS Mineral Commodity Summaries releases, World Bank monthly metal prices and BLS CPI into `pipelines/minerals/raw/`; `pipeline.py` splices and deflates them and computes the group indexes | 8th of each month, and when `pipelines/minerals/` changes | Optional secret `FRED_API_KEY` adds the IMF uranium price |
| Copper, Uranium and Lithium ETF Tools | `pipelines/etf/run.sh`: Yahoo Finance prices, FRED and EIA demand data, volatility and driver models, trade planner | Weekdays 22:40 UTC (after the US close), and when `pipelines/etf/` changes | Secrets `FRED_API_KEY`, `EIA_API_KEY` |
| Flu vaccine | `pipelines/flu/pipeline.py`: VE estimates from `sources/seasons.csv`, weekly flu activity from CDC FluView, season-by-season burden from CDC's past-seasons CSV (falls back to `sources/burden.csv`) | Mondays, October–May, and when `pipelines/flu/` changes | — |
| Socialism | `pipelines/socialism/pipeline.py`: recomputes scores and summaries from `sources/actions.csv` | When `pipelines/socialism/` changes | — |
| Christian denominations | `pipelines/christian-denominations/pipeline.py`: checks the hand-kept scores, fills in every year 1950–2024, computes the three broad factors and the axis correlations | When `pipelines/christian-denominations/` changes | — |
| What Can We Know About God? | `pipelines/knowledge-and-god/pipeline.py`: checks the hand-kept positions, arguments, standards and survey figures, and computes the weight each argument has under each standard of evidence | When `pipelines/knowledge-and-god/` changes | — |

Each schedule lives in `.github/workflows/etl-<name>.yml` and calls the shared `etl.yml`, which runs the pipeline, commits new data to `main` if anything changed, and then runs `publish.yml` to rebuild the site. Any pipeline can also be run by hand from the **Actions** tab (**Run workflow**).

To change a schedule, edit the `cron` line in that dashboard's workflow (times are UTC).

## One-time setup

1. Create a **public** repository named `weighing-the-evidence` under your GitHub account (`nathanbarber213`), and push this folder to its `main` branch. (GitHub Pages on a private repository needs a paid plan.)
2. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
3. **Settings → Secrets and variables → Actions → New repository secret:** add `FRED_API_KEY` and `EIA_API_KEY` for the ETF pipeline. Use freshly generated keys.
4. **Settings → Actions → General → Workflow permissions:** choose **Read and write permissions** so pipelines can commit refreshed data.
5. Push, or run **Publish site** from the Actions tab. The site appears at `https://nathanbarber213.github.io/weighing-the-evidence`.
6. Run **Pipeline: ETF** once by hand to fill in the history charts.

## Day to day

```bash
pip install -r requirements.txt -r pipelines/requirements.txt
python pipelines/socialism/pipeline.py      # run any pipeline locally
quarto preview                             # live preview while you edit
git add . && git commit -m "Re-score two actions" && git push
```

- **Socialism:** edit or add rows in `pipelines/socialism/sources/actions.csv` and push. The pipeline recomputes scores and summaries and republishes.
- **Flu:** when CDC publishes new VE estimates (interim in Feb–Mar, final after the season), update `pipelines/flu/sources/seasons.csv` and push. Set `verified` to `yes` once a figure is checked against CDC's table.
  - **This season's burden so far** is only published as an interactive chart on [CDC's in-season page](https://www.cdc.gov/flu-burden/php/data-vis/inseason.html), so it is entered by hand: copy the illness, visit, hospitalization and death ranges and the "data through" date into `pipelines/flu/sources/burden_current.csv` and push. When CDC publishes a finished season, add it to `sources/burden.csv` (the pipeline also tries CDC's CSV automatically) and add its population to `sources/population.csv`.
- **Christian denominations:** edit `pipelines/christian-denominations/sources/` (`scores.csv` for the fixed axes, `history.csv` for openness, diffusion and Bible translation by anchor year, `diversity.csv` for the halo) and push. The pipeline stops with a clear message if a score is out of range or a name doesn't match.
- **What Can We Know About God?:** edit the CSVs in `pipelines/knowledge-and-god/sources/` and push. To change how an argument is weighed, edit its `support` tags in `arguments.csv` or a rule in `standards.csv` (2 = admitted, 1 = with caution, 0 = not); the weights are always recomputed. Keep the two sides equal in number. The reader survey's questions and wording are in `reader_survey.csv` and its scoring in `survey_rules.json`; the report itself is written by `assets/belief-survey.js`.
- **Raw Materials of New Energy:** runs by itself each month. To add a mineral, add its USGS slug to `DS140` in `fetch.py`, an entry to `MINERALS` in `pipeline.py`, and rows to `sources/tech_map.csv` (one per technology, with a source). USGS updates the historical workbooks every few years and the Mineral Commodity Summaries each February; add the new year's ScienceBase item to `SCIENCEBASE` in `fetch.py`.
- **ETF:** runs by itself. To change funds or models, edit the scripts in `pipelines/etf/`.

## Adding a dashboard

1. Copy the `pipelines/` and `dashboards/` folders of the dashboard closest to the new one (socialism is the simplest) to new folders with the new name.
2. Write the pipeline so it writes CSVs with `write_csv(df, NAME, "file.csv")` and ends with `record_refresh(...)`.
3. In the page, load the CSVs with `load(...)`, pass them to `ojs_define`, and draw with Plot and Inputs. Hover boxes come from the shared script in `assets/wte.js`; give `Plot.tip` the option `lineWidth: 999` so it keeps your line breaks.
4. Copy `.github/workflows/etl-socialism.yml`, rename it, and set a schedule if the data changes on its own.
5. Place the page under a topic in `topics.yml` (used by the home page and the Dashboards page) and in the matching group of the menu in `_quarto.yml`. A page left out of `topics.yml` still appears, under "More topics".

## Adding a post

Copy `posts/welcome/`, rename the folder, edit the front matter (`title`, `date`, `categories`) and remove `draft: true`.
