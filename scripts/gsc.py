"""Read-only Search Console CLI. Python 3.10+, standard library only."""
import argparse
import base64
import csv
from datetime import date, datetime, timedelta
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import Request, urlopen
import webbrowser
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
TOKEN = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/webmasters/v3"
CONFIG = Path.home() / ".gsc-audit" / "connection.json"


def request(url, *, token=None, payload=None, form=None):
    headers = {}
    body = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        body = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    if form is not None:
        body = urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    try:
        with urlopen(Request(url, body, headers), timeout=45) as response:
            return json.load(response)
    except HTTPError as error:
        if url == TOKEN:
            raise ValueError(f"Google OAuth returned HTTP {error.code}. Check OAuth configuration or reconnect.") from None
        raise ValueError(f"Search Console returned HTTP {error.code}. Check API enablement, property access and quota.") from None


def read_config():
    if not CONFIG.exists():
        raise ValueError("Run setup first or supply --csv.")
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def save_config(config):
    CONFIG.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG.parent, delete=False) as handle:
        path = Path(handle.name)
        try:
            with handle:
                json.dump(config, handle)
            path.replace(CONFIG)
        finally:
            path.unlink(missing_ok=True)


def consent(client):
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            path = urlsplit(self.path)
            query = parse_qs(path.query)
            valid = path.path == "/callback" and secrets.compare_digest(query.get("state", [""])[0], state)
            if valid:
                result.update(query)
            self.send_response(200 if valid else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Return to your terminal for the setup result." if valid else b"Invalid callback.")

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        server.timeout = 1
        redirect = f"http://127.0.0.1:{server.server_port}/callback"
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": client["client_id"], "response_type": "code", "scope": SCOPE,
            "redirect_uri": redirect, "state": state, "code_challenge": challenge,
            "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent",
        })
        from time import monotonic
        deadline = monotonic() + 180
        print("Open this link on the same machine and approve read-only access:\n" + url, file=sys.stderr, flush=True)
        webbrowser.open(url)
        while not result and monotonic() < deadline:
            server.handle_request()
    if "code" not in result:
        raise ValueError("Google consent was denied or timed out.")
    return request(TOKEN, form={**client, "grant_type": "authorization_code",
                                "code": result["code"][0], "redirect_uri": redirect, "code_verifier": verifier})


def refresh(config):
    return request(TOKEN, form={**config["client"], "grant_type": "refresh_token",
                                "refresh_token": config["refresh_token"]})["access_token"]


def site_url(property_id):
    return f"{API}/sites/{quote(property_id, safe='')}"


def dates(days, end=None):
    if end is None:
        try:
            today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
        except ZoneInfoNotFoundError:
            today = date.today()
        end = today - timedelta(days=3)
    return end - timedelta(days=days - 1), end


def analytics(token, property_id, window, dimensions, limit=25000, groups=None, search_type="web"):
    payload = {
        "startDate": str(window[0]), "endDate": str(window[1]), "dimensions": dimensions,
        "rowLimit": limit, "type": search_type, "dataState": "final",
        **({"dimensionFilterGroups": groups} if groups else {}),
    }
    rows = []
    while True:
        payload["startRow"] = len(rows)
        batch = request(site_url(property_id) + "/searchAnalytics/query", token=token, payload=payload).get("rows", [])
        rows.extend(batch)
        if limit < 25000 or len(batch) < limit:
            return rows


def setup(args):
    if args.csv:
        rows, dimensions = read_csv(args.csv)
        save_config({"mode": "csv", "csv": str(Path(args.csv).resolve())})
        return {"mode": "csv", "rows": len(rows), "dimensions": dimensions}
    existing = read_config() if CONFIG.exists() and not args.client else {}
    if args.client:
        desktop = json.loads(Path(args.client).read_text(encoding="utf-8")).get("installed")
        if not desktop:
            raise ValueError("Use a Google OAuth Desktop app client JSON.")
        client = {key: desktop[key] for key in ("client_id", "client_secret")}
        granted = consent(client)
        if granted.get("scope", "").split() != [SCOPE] or not granted.get("refresh_token"):
            raise ValueError("Google did not grant the required read-only offline access.")
        config = {"mode": "api", "client": client, "refresh_token": granted["refresh_token"]}
        token = granted["access_token"]
    elif existing.get("mode") == "api":
        config, token = existing, refresh(existing)
    else:
        raise ValueError("Supply --client with a Desktop OAuth JSON file or --csv with a performance export.")
    properties = [item["siteUrl"] for item in request(API + "/sites", token=token).get("siteEntry", [])
                  if item.get("permissionLevel") not in {"siteUnverifiedUser", None}]
    if not properties:
        raise ValueError("Your account has no verified Search Console properties.")
    selected = args.property or config.get("property")
    if not selected and len(properties) == 1:
        selected = properties[0]
    if not selected and sys.stdin.isatty():
        for number, item in enumerate(properties, 1):
            print(f"{number}. {item}", file=sys.stderr)
        number = int(input("Property number: "))
        if 1 <= number <= len(properties):
            selected = properties[number - 1]
    if selected not in properties:
        raise ValueError("Choose an accessible property with --property. Available: " + ", ".join(properties))
    sample = analytics(token, selected, dates(28), ["page", "query"], 5)
    config["property"] = selected
    save_config(config)
    return {"mode": "api", "property": selected, "sample_rows": len(sample),
            "sample_metrics": ["clicks", "impressions", "ctr", "position"] if sample else []}


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = {name.strip().lower(): name for name in (reader.fieldnames or [])}
        aliases = {"page": ("page", "top pages", "url"), "query": ("query", "top queries", "keyword"),
                   "country": ("country", "countries"), "device": ("device", "devices")}
        keys = {key: next((columns[name] for name in names if name in columns), None)
                for key, names in aliases.items()}
        dimensions = [key for key, column in keys.items() if column]
        if not ({"page", "query"} & set(dimensions)) or not {"clicks", "impressions", "position"} <= columns.keys():
            raise ValueError("Use a Search Console Pages or Queries CSV, or a combined CSV with page/query and clicks, impressions, position.")
        rows = []
        for row in reader:
            metrics = {key: float(row[columns[key]].strip().replace(",", ""))
                       for key in ("clicks", "impressions", "position")}
            rows.append({"keys": [row[keys[key]].strip() for key in dimensions], **metrics})
    return rows, dimensions


def score(rows, previous, dimensions, brand_terms, minimum):
    def segment(row):
        keys = dict(zip(dimensions, row["keys"]))
        query = keys.get("query", "").casefold()
        brand = any(term in query for term in brand_terms) if brand_terms and query else None
        return (int(row["position"]), keys.get("device"), keys.get("country"), brand)

    totals = {}
    prior = {tuple(row["keys"]): row for row in previous}
    for row in rows:
        if row["impressions"] <= 0 or not 0 <= row["clicks"] <= row["impressions"] or row["position"] < 1:
            continue
        bucket = totals.setdefault(segment(row), [0, 0, 0])
        bucket[0] += row["clicks"]
        bucket[1] += row["impressions"]
        bucket[2] += 1
    findings = []
    for row in rows:
        impressions, clicks, position = (row[key] for key in ("impressions", "clicks", "position"))
        if impressions < minimum or not 0 <= clicks <= impressions or not 1 <= position < 21:
            continue
        ctr = clicks / impressions
        old = prior.get(tuple(row["keys"]))
        stable_history = old and old["impressions"] >= minimum and abs(old["position"] - position) <= 0.5
        cohort_clicks, cohort_impressions, cohort_rows = totals[segment(row)]
        if stable_history:
            benchmark, source = old["clicks"] / old["impressions"], "prior period, similar average position"
        elif cohort_rows >= 6 and cohort_impressions - impressions >= 500:
            benchmark = (cohort_clicks - clicks) / (cohort_impressions - impressions)
            source = "other rows in the same average position, device, country and brand bucket where available"
        else:
            continue
        upside = round(impressions * (benchmark - ctr), 1)
        if upside <= 0:
            continue
        findings.append({**dict(zip(dimensions, row["keys"])), "clicks": clicks,
                         "impressions": impressions, "position": position, "ctr": ctr,
                         "benchmark_ctr": benchmark, "benchmark_source": source,
                         "confidence": "moderate" if stable_history and min(impressions, old["impressions"]) >= 1000 else "low",
                         "estimated_click_upside": upside,
                         "prior_position": old["position"] if old else None,
                         "prior_impressions": old["impressions"] if old else None,
                         "prior_ctr": old["clicks"] / old["impressions"] if old and old["impressions"] else None})
    return sorted(findings, key=lambda item: item["estimated_click_upside"], reverse=True)


def audit(args):
    if args.demo:
        examples = Path(__file__).resolve().parents[1] / "examples"
        args.csv = examples / "current.csv"
        args.previous_csv = examples / "previous.csv"
    config = {} if args.csv else read_config()
    brand = [term.strip().casefold() for term in args.brand if term.strip()]
    if args.csv or config.get("mode") == "csv":
        rows, dimensions = read_csv(args.csv or config["csv"])
        previous = []
        if args.previous_csv:
            previous, old_dimensions = read_csv(args.previous_csv)
            if dimensions != old_dimensions:
                raise ValueError("Both CSV files must have the same dimensions.")
        metadata = {"mode": "csv", "limitations": "Supply date ranges, property and export filters to establish comparability."}
    else:
        property_id = args.property or config["property"]
        token = refresh(config)
        current_window = dates(args.days, args.end)
        previous_window = dates(args.days, current_window[0] - timedelta(days=1))
        dimensions = ["page", "query", "device", "country"]
        filters = [{"dimension": key, "operator": "equals", "expression": getattr(args, key)}
                   for key in ("page", "query") if getattr(args, key)]
        groups = [{"filters": filters}] if filters else None
        rows = analytics(token, property_id, current_window, dimensions, groups=groups, search_type=args.type)
        previous = analytics(token, property_id, previous_window, dimensions, groups=groups, search_type=args.type)
        metadata = {"mode": "api", "property": property_id, "search_type": args.type,
                    "current": [str(value) for value in current_window],
                    "previous": [str(value) for value in previous_window],
                    "limitations": "Search Console returns top rows and may omit queries. Cohorts are heuristic and click upside is a scenario."}
    if metadata["mode"] == "api":
        totals = analytics(token, property_id, current_window, ["page"], groups=groups, search_type=args.type)
        denominator = sum(row["impressions"] for row in totals)
        metadata["retrieved_query_impressions_share_of_page_rows"] = sum(row["impressions"] for row in rows) / denominator if denominator else None
    findings = score(rows, previous, dimensions, brand, args.minimum)
    findings = [row for row in findings if all(not getattr(args, key) or row.get(key) == getattr(args, key)
                                               for key in ("page", "query"))]
    return {**metadata, "dimensions": dimensions, "rows": len(rows), "previous_rows": len(previous),
            "brand_terms_provided": bool(brand), "opportunities": findings[:args.limit]}


def technical(args):
    config = read_config()
    if config.get("mode") != "api":
        raise ValueError("This operation requires API setup.")
    token = refresh(config)
    property_id = args.property or config["property"]
    if args.command == "sitemaps":
        return request(site_url(property_id) + "/sitemaps", token=token)
    return request("https://searchconsole.googleapis.com/v1/urlInspection/index:inspect", token=token,
                   payload={"inspectionUrl": args.url, "siteUrl": property_id})


def positive(value):
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return parsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    wizard = commands.add_parser("setup")
    source = wizard.add_mutually_exclusive_group()
    source.add_argument("--client")
    source.add_argument("--csv")
    wizard.add_argument("--property")
    wizard.set_defaults(run=setup)
    report = commands.add_parser("audit")
    for key in ("csv", "previous-csv", "page", "query", "property"):
        report.add_argument("--" + key)
    report.add_argument("--demo", action="store_true")
    report.add_argument("--brand", action="append", default=[])
    report.add_argument("--days", type=positive, default=28)
    report.add_argument("--end", type=date.fromisoformat)
    report.add_argument("--type", choices=["web", "image", "video", "news"], default="web")
    report.add_argument("--minimum", type=positive, default=100)
    report.add_argument("--limit", type=positive, default=20)
    report.set_defaults(run=audit)
    for name in ("sitemaps", "inspect"):
        command = commands.add_parser(name)
        command.add_argument("--property")
        if name == "inspect":
            command.add_argument("url")
        command.set_defaults(run=technical)
    args = parser.parse_args()
    try:
        print(json.dumps(args.run(args), ensure_ascii=True, indent=2, allow_nan=False))
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"gsc-audit: {error}\n")


if __name__ == "__main__":
    main()
