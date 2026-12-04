---
name: audit
description: Set up Google Search Console or run a CTR-first audit.
---

Read the user arguments: $ARGUMENTS.

If the first argument is setup, ask whether to use Google API or CSV export mode. Check Python 3.10+. In API mode, use the repository README to guide OAuth desktop client creation, API enablement, and test-user configuration. Ask for the local client JSON path and optionally a property ID. Never read the credentials into the conversation. Run the bundled script from the plugin root:
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gsc.py" setup --client CLIENT_PATH --property PROPERTY_ID`.
If the property is unknown, let the user run the same command without --property in their local interactive terminal and select from the list. With a saved API connection, rerun setup with --property to switch, or supply --client to reconnect. The user approves the read-only OAuth consent in their local browser. Shell commands may require ordinary Claude Code approval. Keep those controls in place.
For CSV, run the same setup command with --csv CSV_PATH. Verify its result and report the property or export mode and sample row count. An empty API sample means access was verified and CTR readiness remains unconfirmed.

Otherwise invoke the CTR skill. Use technical report skills only when evidence points to a blocker or the user asks for those checks. Lead with the three best actions and quantify the evidence. Ask about priority pages or business goals when they would materially change the ranking.

For demo, run the audit CLI with --demo. Label the report synthetic. For a connection check, rerun setup with the saved property, report OAuth refresh, accessible property, and sample rows as separate checks. If refresh fails, later checks are unverified. For CSV mode, verify the saved export by running audit. Offer a Markdown report with the three actions and their evidence.
