# GSC Audit for Claude Code

Find the Google Search results with the most realistic room to gain clicks. Start with the three highest-priority opportunities, see the evidence, and measure the impact after updating your pages.

## Install

In Claude Code:

```text
/plugin marketplace add samarth0211/gsc-audit
/plugin install gsc-audit@gsc-audit-marketplace
```

Reload plugins or restart Claude Code, then run:

```text
/gsc-audit:audit setup
/gsc-audit:audit
/gsc-audit:ctr https://example.com/page
```

Claude Code namespaces installed plugin skills with the plugin name. Python 3.10 or newer is required. Use `python` or `py -3` on Windows if `python3` is unavailable.

## Connect Search Console

For API mode, enable the [Search Console API](https://console.cloud.google.com/apis/library/searchconsole.googleapis.com) in a Google Cloud project, configure the OAuth consent screen and add your Google account as a test user if the app is in testing. Create a **Desktop app** OAuth client and download its JSON outside the repository. The setup command asks for its path and guides you through the local browser consent and property selection. Search Console property access must already be granted by the owner.

For CSV mode, export the Search results Performance report as CSV, unzip the download, and give setup a path to the Pages or Queries CSV. A standard export exposes each dimension separately. For page–query recommendations, provide a combined extract with `page,query,clicks,impressions,position` and optional `device,country` columns. Two matching periods support historical comparison.

The CLI stores configuration and the refresh token in a user-local file at `~/.gsc-audit/connection.json`. The directory and file are owner-only on Unix. Windows relies on the user profile's filesystem permissions. Revoke access from your Google account when disconnecting. The CLI sends data directly to Google for API calls and feeds selected audit data to Claude when you run a skill. Use export mode for remote hosts that cannot receive a callback in your local browser.

## Audit method

Uses clicks divided by impressions, 28-day finalized reporting periods by default, and a prior period or a comparable in-property cohort. Add explicit brand terms when available. Potential clicks equal impressions multiplied by the positive difference between benchmark and observed CTR. Estimates are scenarios. The audit checks changes in rank and slice composition before proposing title or description changes, and calls out data gaps such as anonymized queries and top-row limits.

```bash
python3 scripts/gsc.py audit --csv examples/current.csv --previous-csv examples/previous.csv
```

The sample's desk page earned 80 clicks from 4,000 impressions (2% CTR), versus 4% at similar average position previously. Returning to 4% at 4,000 impressions would yield about 80 additional clicks. Review the live result and page before proposing a snippet change.

## Coverage

| Report | Input |
| --- | --- |
| Search results and CTR | API or CSV |
| Discover and Google News | Matching Performance exports |
| Sitemaps and URL Inspection | API or report evidence |
| Page indexing, video indexing, Core Web Vitals, HTTPS and rich results | Search Console exports or screenshots |
| Links, crawl stats, removals, manual actions and security issues | Search Console exports or screenshots |

Official references: [Search Analytics](https://developers.google.com/webmaster-tools/v1/searchanalytics/query), [read-only OAuth](https://developers.google.com/webmaster-tools/v1/how-tos/authorizing), [Claude Code plugins](https://code.claude.com/docs/en/plugins-reference).

Try the offline sample with `/gsc-audit:audit demo`. Use `/gsc-audit:measure` to record a change and review its outcome.
