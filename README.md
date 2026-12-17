# Customer Migration Intelligence

![Version 1.6.0](https://img.shields.io/badge/Version-1.6.0-1b7a5e?style=flat-square&labelColor=183032)
![Python 3.13](https://img.shields.io/badge/Python-3.13-1b7a5e?style=flat-square&labelColor=183032)
[![License Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-5c7080?style=flat-square&labelColor=183032)](LICENSE)
![Windows PowerShell Local](https://img.shields.io/badge/Windows-PowerShell%20%C2%B7%20Local-5c7080?style=flat-square&labelColor=183032)

> [!WARNING]
> **Experimental software under active development.** Segment counts, transitions, cohort rates, 60-day inactivity forecasts, and AI commentary can be incomplete or wrong. Independently verify source transaction records, coverage dates, thresholds, and calculations before any commercial, retention, or customer-policy decision. Never rely on a forecast or AI response alone.

![Customer Migration Intelligence cover with blue segment transition bands](docs/cmi-cover.png)

**How many inactive customers returned last month? How many others stopped buying?**

Customer Migration Intelligence (CMI) turns transaction histories into monthly customer segments. Follow movement between segments, compare repeat purchases across cohorts, and test 60-day inactivity forecasts against later purchases. Each dashboard connects the headline number to the customer counts behind it.

[Install with an agent](#install-with-an-agent) · [Türkçe kurulum](#install-with-an-agent) · [Manual setup](#manual-setup) · [AI report](#ai-report) · [Explore the demo](#explore-the-demo) · [Model evaluation](#model-evaluation) · [Bring your own data](#bring-your-own-data) · [Architecture & harness](#architecture-and-safety-harness) · [License](#license)

## What a net change of 188 hides

In the bundled **Online Retail II** example, the inactive group shrank by 188 customers between 1 November and 1 December 2011. The transition matrix shows two flows in opposite directions.

| Movement | Customers | What happened |
|---|---:|---|
| Inactive on 1 November | 3,179 | No purchase in the previous 90 days |
| Became inactive | +229 | Customers in the cooling segment crossed the 90-day threshold |
| Returned to activity | −417 | 402 moved to active and 15 to highly active |
| **Inactive on 1 December** | **2,991** | **3,179 + 229 − 417** |

The **reactivation rate was 13.12%** (417 of 3,179). A team tracking only the net change would miss 229 customers who just crossed the inactivity threshold. CMI lets analysts examine that group separately from the returning customers. Measuring whether a campaign caused the returns would require a separate study.

## AI report

Open **AI report** below **Experiments**. Use **Time view** to select a month, an inclusive range of months, or the full dataset period. The page shows current and prior segment counts, the transition matrix, reactivation and its denominator, and the available experiment evidence. In the bundled December 2011 card example, 77 customers became dormant and 82 reactivated. The reactivation rate uses the 165 previously dormant customers who could be matched across snapshots.

Use **Request AI report** to ask the connected model for an executive summary, findings, recommended actions and conditions to check. CMI adds a calculated action table with suggested roles and measures. Review the proposal with your team before taking action. A connected loopback model can review imported data. External providers receive only the bundled examples and require approval before each request.

In a range, the stock chart shows monthly counts and compares the first and last covered snapshots. Movement totals sum comparable adjacent-month links. A customer may contribute to several links, so those totals measure transitions. The reactivation rate divides the summed returns by the summed matched dormant customer-months. Cohorts and experiment charts honor the selected months. The model comparison table continues to describe the original validation and test periods.

**Excel** downloads a formatted workbook with the selected evidence and available commentary. If the provider reaches its output limit, CMI can show the completed report passages alongside the same calculated evidence. **Print / PDF** opens the print dialog with a report layout. In chat, drag the separator on the left edge of the Analyst panel to change its width. A focused separator also accepts the arrow keys.

![AI report showing the synthetic portfolio metrics and example commentary](docs/ai-decision-report.png)

*Running application with the bundled synthetic portfolio and simulated model commentary for the illustration.*

## Install with an agent

Give this prompt to a coding agent with terminal access and permission to read this private repository. The [installation instructions](AGENTS.md) cover missing prerequisites, existing environments, startup, and verification.

```text
Install and launch Customer Migration Intelligence on this computer.
Use the current checkout if present. Otherwise use my authorized GitHub access to clone
https://github.com/canyrtcn/customer-migration-intelligence
Follow AGENTS.md for my operating system. Install the required dependencies, verify the
installed app with the bundled demo, and open it. Leave paid services and live AI calls off.
Tell me what passed and give me the exact commands to start and stop it again.
```

<details>
<summary><strong>Türkçe kurulum komutu ve ilk kullanım</strong></summary>

Aşağıdaki metni, bilgisayarınızdaki terminale ve özel depoya erişebilen ajana gönderin.

```text
Customer Migration Intelligence uygulamasını bu bilgisayara kur ve çalıştır.
Proje zaten açıksa mevcut klasörü kullan. Yoksa GitHub erişimimle şu depoyu klonla.
https://github.com/canyrtcn/customer-migration-intelligence
AGENTS.md dosyasını izle. İşletim sistemime uygun eksik araçları ve bağımlılıkları kur.
Örnek verilerle kurulumu doğrula ve uygulamayı tarayıcıda aç. Ücretli servisleri veya
canlı AI çağrılarını etkinleştirme. Test sonucunu, yeniden açma ve kapatma komutlarını yaz.
```

Türkçe arayüz için üst çubuktan **TR** seçin. Sağ üstten **UCI Online Retail II** örneğini seçip onaylayın. **Geçiş matrisi** ekranında 1 Aralık 2011 tarihini açın. D satırında H ve A sütunlarına dönen 15 ve 402 müşteri, toplam 417 geri dönüşü verir. **Kohortlar** bölümünde tekrar alışverişi, **Deneyler** bölümünde tahmin hatalarını inceleyebilirsiniz.

</details>

## Manual setup

The app uses **Python 3.13** and ships with a compiled web interface, a synthetic card portfolio, and aggregate results from Online Retail II. You can explore both examples without a model account, Node.js, or a raw data download.

From a fresh checkout, use [uv](https://docs.astral.sh/uv/getting-started/installation/) to create an isolated environment. [uv can provision Python 3.13](https://docs.astral.sh/uv/concepts/python-versions/) if needed. The first installation may require internet access.

```sh
git clone https://github.com/canyrtcn/customer-migration-intelligence.git
cd customer-migration-intelligence
uv venv --python 3.13 .venv
uv pip install --no-cache --python .venv .
uv pip check --python .venv
```

If you already have the source, start in the project root and skip the clone. For an existing environment or a pip-only installation, follow [AGENTS.md](AGENTS.md).

| Platform | Verify the installation | Start the app |
|---|---|---|
| Windows PowerShell | `.\.venv\Scripts\python.exe tests\installed.py` | `.\Start-CMI.cmd` |
| macOS or Linux | `.venv/bin/python tests/installed.py` | `CMI_HOME="${CMI_HOME:-$PWD/.local}" .venv/bin/python -m cmi.server` |

The app opens in your browser. Keep the terminal open and press **Ctrl+C** to stop the server. If no browser opens, append `--no-browser` to the start command and open the one-time link yourself. Keep that link private.

## Explore the demo

The interface opens in English. The **EN / TR** selector remembers the language for this workspace. Use the **?** beside a result to see its meaning and calculation. Select **UCI Online Retail II** in the upper-right data selector, confirm the switch, and choose **1 December 2011**.

| Question | Where to look | What to check |
|---|---|---|
| How did the portfolio change? | **Portfolio flow** | Follow a Sankey link. The 191 first observations are counted separately from existing customers. |
| Where did inactive customers go? | **Transition matrix** | Select D → A. The cell shows 402 people. The denominator stays at 3,179 even after filtering. |
| When did a cohort buy again? | **Cohorts** | Of 951 customers first observed in December 2009, 333 purchased in January. Each later month uses the same starting group. |
| Can we trust the forecast? | **Experiments** | Compare validation and test errors, then inspect predicted and observed rates within each risk band. |
| How can others review the result? | **Executive report** and **BI** | Save a report view, print it, or export the aggregate tables with a manifest. |

### How to read the segments

At each month boundary, CMI uses purchases known before that date. **R** is days since the last purchase, **F** counts distinct purchase invoices in the previous 90 days, and **M** is the net amount over that window, including refunds.

| Code | Segment | Default rule |
|---|---|---|
| H | Highly active · Yüksek aktif | R ≤ 45 and both F and M reach their thresholds |
| A | Active · Aktif | R ≤ 45 and at least one H threshold is missed |
| C | Cooling · Soğuyan | R is 46–90 days |
| D | Inactive · Hareketsiz | R > 90 days |

CMI learns the F and M thresholds from active customers at the first complete snapshot and holds them fixed. At the default 75th percentile, the UCI thresholds are **2 invoices** and **£927.35**. Each transition rate uses customers in the starting segment observed at both dates. A gap in coverage is tracked separately from a month with no purchases.

## Model evaluation

CMI chooses models on validation months and evaluates them on later, held-out months. The packaged UCI study starts validation in January 2011 and testing in June 2011. Monthly losses receive equal weight. **Lower is better** in both rows.

| Forecast | Metric | Candidate | Reference selected on validation | Months won |
|---|---|---:|---:|---:|
| Next month's segment mix for the same customers | Sum of squared segment-share errors | Calendar-aware transitions · 0.001012 | Unchanged mix · 0.001475 | 6 of 6 |
| No purchase in the next 60 days | Mean Brier score | RFM+ logistic regression · 0.214915 | Recency alone · 0.243992 | 5 of 5 |

A candidate must beat every baseline on both validation and test averages. It must also beat the selected reference in at least four of six months for segment mix or three of five months for inactivity.

**A useful failure case.** On the synthetic portfolio, RFM+ had a slightly lower average test error than the recency-band baseline, yet won only **two of five** months. CMI flags the result as insufficient evidence. You can inspect this example by switching back to **Synthetic cards**.

<details>
<summary>Eligibility, time boundaries, and interpretation</summary>

- The segment forecast evaluates the same starting customers one month later. The calendar model accounts for how far each customer's last purchase will age by the next cutoff.
- The inactivity model covers customers with a purchase in the previous 90 days and at least 30 days of observed history. Training excludes outcomes whose 60-day follow-up was incomplete at fit time.
- Model evaluation needs at least 21 monthly snapshots and sufficient support. Late records or declared coverage gaps disable forecasting. Experiments on reused test periods are exploratory.
- A 60-day pause in purchases can be temporary. These results measure performance on one historical period. Revalidate on a later period before changing a retention policy.

See the [snapshot and flow calculations](cmi/analytics.py) and [model selection and scoring](cmi/models.py).

</details>

## Bring your own data

Open **Data sources** and choose a CSV or XLSX file. CMI suggests matches for the customer, invoice, date and amount columns. Review the choices, select a worksheet for multi-sheet Excel files, and confirm the currency and number format where needed. Enter the period the file covers. **Review quality** shows what would be imported before you approve the new version. The uploaded source file and previous CMI dataset stay intact. For this example use **2024-01-01** as the inclusive start and **2024-07-01** as the exclusive end. The short sample exercises segmentation and includes a refund.

```csv
event_id,customer,invoice,at,kind,amount,currency,available
e1,u1,i1,2024-01-02,purchase,120.50,TRY,
e2,u2,i2,2024-02-16,purchase,80,TRY,
e3,u1,r1,2024-03-02,refund,-20,TRY,
e4,u1,i3,2024-05-04,purchase,140,TRY,
```

![Guided import with suggested column matches on a sample transaction file](docs/guided-import.png)

<details>
<summary>File limits, event semantics, SQLite, and REST</summary>

- **Files** · Upload a UTF-8 CSV with a comma or semicolon delimiter, or an XLSX worksheet without formulas. Files may contain up to 100,000 data rows and 12 MB.
- **Identity** · Map a unique event ID when your source provides one. Guided import can generate per-row IDs when no source ID is available. Exact duplicate handling requires a source event ID. Line items on a purchase invoice must share a customer and timestamp. Missing customer IDs are excluded. Conflicting event IDs stop the import.
- **Money** · Use one currency per dataset (GBP, TRY, EUR, or USD). Purchases are positive, refunds negative. Map the type column if the file contains pending, declined or closure events. Those events are excluded from purchase activity. If no type column is mapped, CMI uses the amount sign to distinguish purchases and refunds.
- **Time** · Use local ISO timestamps without timezone offsets. `available` records when the event became known. Leave it empty to use `at`. Declare gaps in coverage.
- **SQLite** · In **Settings → Integrations**, enter the path to a database with a `cmi_events` table or view exposing the eight event columns. CMI opens it read-only (`mode=ro`, `query_only=on`). `CMI_SQLITE` also works for operator setup.
- **FastAPI / REST** · In **Settings → Integrations**, enter an HTTPS or loopback HTTP (`127.0.0.1` / `::1`) GET endpoint. Choose **FastAPI / JSON array** for a plain JSON list `[...]` or a nested list under an optional **JSON list path** (such as `items` or `data.events`; `available` is optional and extra keys are ignored), or **Paginated CMI stream** for `{"events":[...],"next":null}` with a stable `snapshot` and `cursor` across pages. Authenticate with an optional **Bearer** token or an **`X-API-Key`** header. Operators can also configure `CMI_REST`, `CMI_REST_TOKEN`, `CMI_REST_FORMAT`, `CMI_REST_ROWS_PATH`, and `CMI_REST_AUTH`. Limits are 50 pages, 12 MB total, and 100,000 events.

Use **Check connection** to validate the SQLite schema, FastAPI JSON array, or first REST page. Save the connection for this session, then review and approve its import under **Data sources**.

See [input validation](cmi/ingest.py) and the [source connectors](cmi/connectors.py).

</details>

## AI and integration boundaries

Try **Analyst → `D → A transition matrix` → Open action** with built-in explanations. On the synthetic portfolio, try `Set threshold to 40 days` to preview a different activity threshold. Approval creates a separate analysis version. **Activity log** lets you return to an earlier version.

Open **AI settings** to choose the response source and chart model. The app starts with built-in explanations and requires confirmation for each external message.

- **ChatGPT · Codex** uses the signed-in client. Choose **List models** to read the client's catalog and the selected model's reasoning options. Automatic follows the client defaults. [Codex App Server](https://learn.chatgpt.com/docs/app-server)
- **OpenCode Go** loads the current text model catalog when opened. Enter a Go API key and select a model. The request uses the catalog's recommended API for Muse Ember, DeepSeek and Messages models. Go supplies the commentary, while CMI supplies the calculated evidence. A conversation-specific `x-opencode-session` header is reused for follow-up questions. Connection checks cover quota and catalog membership. Generation access depends on workspace permissions, subscription and region. Review the provider's paid overage settings before generating. [OpenCode Go](https://opencode.ai/docs/console/go/)
- **OpenAI API** lists models for the supplied key. Choose a text model that supports structured Responses. For a **local model**, enter the loopback server port and list its models. Local chat requires tool calling.
- **Chart suggestions** use the selected chat model by default. You can also list and select the models available through the signed-in **Antigravity** CLI for chart suggestions.
- **Privacy** · External explanations are available only for the two bundled examples. The approved request includes the current question, aggregate evidence and up to three previous exchanges for that selection. Changing settings resets the context. Use **Clear chat** to discard the current conversation. Keep personal details out of prompts. External providers apply their own retention policies. The model can quote supported figures, while CMI shows the calculated result separately. Unsupported statements are filtered without discarding a usable explanation.

- **Remember keys** · Select **Remember this key on this computer** in AI settings. On Windows, the current Windows account protects the stored Go or OpenAI profile with DPAPI. On macOS and Linux, the optional `secure-store` extra uses the system Keychain or Secret Service when available. With secure storage unavailable, the key stays in memory. Use **Forget saved key** to remove it. [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) · [System keyring support](https://keyring.readthedocs.io/en/latest/)
- **Analysis** · Python and DuckDB compute the metrics. The assistant maps requests to a bounded set of operations. A change requires an explicit, single-use approval tied to the current data version.
- **Request limits** · An optional session cap applies to chat and chart generation together. An explicit `CMI_LIVE_REQUESTS` sets the operator ceiling. Zero disables external generation. With both limits unset the selected provider's own quotas apply. A failed request or exhausted limit leaves the chosen provider in place.
- **MCP** · Choose a bundled demo, an operator-approved local stdio server, or a Streamable HTTP endpoint in **Settings → Integrations**. CMI checks and pins the named read-only tool schema before fetching the four aggregate segment counts in `structuredContent.stock`. HTTP supports an optional bearer token. `cmi-mcp demo` and `cmi-mcp uci` expose read-only `snapshot`, `migration` and `evaluation` tools over stdio. [MCP transport specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)
- **BI** · The ZIP contains eight CSV tables covering segment definitions, counts, transitions, flows, cohorts, forecasts, actuals, and evaluation. `manifest.json` records the run, policy, row counts, and SHA-256 digests. Import the CSVs into Power BI or another BI tool.

The application serves a single user on loopback. The start commands above use `.local` unless `CMI_HOME` is set. Approved imports and SQLite history persist there without application-level encryption. Use de-identified data and protect the workspace.

**Updates** · The **Updates** screen checks [private GitHub releases](https://github.com/canyrtcn/customer-migration-intelligence/releases) through an authenticated GitHub CLI. After your approval, the updater verifies the package and activates it on restart. You can switch back to the previous application version.

## Architecture and safety harness

CMI runs as a single-user loopback application with strict separation between read-only data ingestion, deterministic local analytics, explicit user approvals, and optional AI commentary.

![Customer Migration Intelligence local execution, data integration and AI safety harness](docs/cmi-harness.png)

- **Same-origin loopback guard** · Each launch mints a single-use `/unlock` secret and binds an `HttpOnly; SameSite=Strict` session cookie. State-changing routes enforce `Host`, `Origin`, `x-cmi: 1`, strict CSP, and payload caps.
- **Plan → Preview → Confirm** · Imports, parameter edits, version switches, and saved views stage a 10-minute single-use plan with a SHA-256 fingerprint before mutating the versioned SQLite workspace.
- **Fail-closed AI & credential hygiene** · Every model call (chat, chart suggestion, AI report) requires explicit per-request consent and a matching settings revision. Active AI keys, REST/MCP tokens, and local file paths are blocked from prompts, surfaced errors, and generated commentary. Ungrounded numbers are filtered out before display.
- **Continuous verification** · The test suite covers core accounting, temporal holdouts, FastAPI/REST/SQLite/MCP contracts, repository secret and personal-path hygiene (`tests/test_repo_hygiene.py`), isolated wheel smoke tests (`tests/installed.py`), and headless Chrome end-to-end checks.

## Engineering and reproducibility

| Component | Implementation |
|---|---|
| Data quality and customer history | [DuckDB and Python](cmi/analytics.py) |
| Forecast evaluation | [NumPy and scikit-learn](cmi/models.py) |
| Versioned operations and audit history | [FastAPI](cmi/server.py) and [SQLite](cmi/workspace.py) |
| Interactive dashboards and Settings hub | [Svelte, TypeScript, and Apache ECharts](web/src) |
| External connectors, AI harness, and BI | [Connectors](cmi/connectors.py), [Integrations](cmi/integrations.py), [Assistant](cmi/assistant.py), [MCP](cmi/mcp.py), and [exports](cmi/export.py) |

Run `python -m unittest discover -s tests` with the project environment active. For changes to the web interface, use Node.js 24 and run `npm ci`, `npm run check`, and `npm run build` inside `web/`. See the [verification workflow](.github/workflows/verify.yml) for installed-package and browser checks.

<details>
<summary>Reproduce the Online Retail II study</summary>

The repository contains [aggregate results](cmi/data/uci.json). To rebuild them, use a separate working copy. Place the original [UCI archive](https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip) at `.local/uci.zip`. From the repository root run `python -m cmi.ingest` and then `python -m cmi.study` with the project environment active.

The importer verifies the archive hash and accounts for 22,523 overlapping rows across two sheets. Generated artifacts stay under `.local/`. Recalculating UCI experiments requires the matching `orders.parquet` in the workspace. Viewing the bundled results requires no raw files.

</details>

## License

Copyright 2026 [@canyrtcn](https://github.com/canyrtcn). Licensed under the [Apache License, Version 2.0](LICENSE) (`Apache-2.0`).

**Data credit** · Daqing Chen, [Online Retail II](https://doi.org/10.24432/C5CG6D), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). CMI filters the source records and distributes derived aggregates, cohorts, and evaluation metrics. [Third-party notices](cmi/THIRD_PARTY.txt).
