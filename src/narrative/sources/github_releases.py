"""Release notes for projects in the universe: symbol -> CoinGecko id -> GitHub repos -> dated releases.

Only releases are kept: each has a published_at. A README fetched today is today's text and would leak
later facts into a 2024 decision, so READMEs are not collected here.
CoinGecko is used for identity only (which coin a Binance symbol is, which repos it links).
A symbol is resolved in this order, and the mapping records which one was used:
  override        configs/sources.yaml github.coin_ids, for pairs Binance has delisted
  binance_ticker  CoinGecko's own table of Binance pairs
  market_cap_guess the highest current market cap among coins sharing the symbol. This one is wrong
                  for reused tickers (LIT, ONE, OM), so every guess should be checked and moved to an override.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import polars as pl

from narrative.sources.common import docs_frame, get_json

CG = "https://api.coingecko.com/api/v3"
PREFIX = re.compile(r"^(1000000|1000|1M)")


def base_asset(binance_symbol: str) -> str:
    return PREFIX.sub("", binance_symbol.removesuffix("USDT"))


def map_symbols(symbols: list[str], pause: float = 8.0) -> dict[str, dict]:
    """{BASE: {"coin_id", "name"}} picking the highest current market cap among coins sharing the symbol."""
    bases = sorted({base_asset(s).lower() for s in symbols})
    out: dict[str, dict] = {}
    for i in range(0, len(bases), 40):
        chunk = bases[i : i + 40]
        query = urllib.parse.urlencode({"vs_currency": "usd", "symbols": ",".join(chunk), "include_tokens": "all", "per_page": 250})
        rows = get_json(f"{CG}/coins/markets?{query}", backoff=30)
        for row in sorted(rows, key=lambda r: -(r.get("market_cap") or 0)):
            key = row["symbol"].upper()
            out.setdefault(key, {"coin_id": row["id"], "name": row["name"]})
        time.sleep(pause)
    return out


def binance_coin_ids(pause: float = 7.0) -> dict[str, str]:
    """{BASE: coin_id} from CoinGecko's table of pairs currently on Binance."""
    out: dict[str, str] = {}
    for page in range(1, 60):
        data = get_json(f"{CG}/exchanges/binance/tickers?page={page}&order=volume_desc", backoff=30)
        tickers = data.get("tickers") or []
        if not tickers:
            break
        for t in tickers:
            if t.get("coin_id"):
                out.setdefault(t["base"].upper(), t["coin_id"])
        time.sleep(pause)
    return out


def resolve(mapping: dict[str, dict], on_binance: dict[str, str], coin_ids: dict[str, str]) -> dict[str, dict]:
    """Apply the verified sources over the market-cap guess. Names are kept only when the id is unchanged."""
    out = {}
    for base, ident in mapping.items():
        chosen, how = ident["coin_id"], "market_cap_guess"
        if base in on_binance:
            chosen, how = on_binance[base], "binance_ticker"
        if base in coin_ids:
            chosen, how = coin_ids[base], "override"
        if chosen is None:
            continue  # override says CoinGecko has no entry for this token; no repo is better than a wrong one
        out[base] = {"coin_id": chosen, "name": ident["name"] if chosen == ident["coin_id"] else None, "how": how}
    return out


def coin_info(coin_id: str) -> dict:
    query = "localization=false&tickers=false&market_data=false&community_data=false&developer_data=false&sparkline=false"
    data = get_json(f"{CG}/coins/{coin_id}?{query}", backoff=30)
    return {
        "name": data.get("name"),
        "symbol": (data.get("symbol") or "").upper(),
        "links": [u for u in (data.get("links", {}).get("repos_url", {}).get("github") or []) if "github.com" in u],
    }


def github_links(coin_id: str) -> list[str]:
    query = "localization=false&tickers=false&market_data=false&community_data=false&developer_data=false&sparkline=false"
    data = get_json(f"{CG}/coins/{coin_id}?{query}", backoff=30)
    return [u for u in (data.get("links", {}).get("repos_url", {}).get("github") or []) if "github.com" in u]


def gh_api(path: str) -> list | dict | None:
    proc = subprocess.run(["gh", "api", "--paginate", path], capture_output=True, text=True)
    if proc.returncode != 0:
        if "Not Found" in proc.stderr or "404" in proc.stderr:
            return None
        raise RuntimeError(proc.stderr.strip()[:200])
    text = proc.stdout.strip()
    if not text:
        return []
    # --paginate concatenates JSON arrays: "][" between pages
    return json.loads("[" + text.replace("]\n[", ",").replace("][", ",").strip("[]") + "]") if text.startswith("[") else json.loads(text)


def repos_for(url: str, per_org: int = 5) -> list[str]:
    parts = urllib.parse.urlparse(url).path.strip("/").split("/")
    if len(parts) >= 2 and parts[1]:
        return [f"{parts[0]}/{parts[1].removesuffix('.git')}"]
    if not parts or not parts[0]:
        return []
    owner = parts[0]
    listing = gh_api(f"/users/{owner}/repos?per_page=100&type=owner") or []
    listing = [r for r in listing if not r.get("fork") and not r.get("archived")]
    listing.sort(key=lambda r: -(r.get("stargazers_count") or 0))
    return [r["full_name"] for r in listing[:per_org]]


def releases(repo: str, coin_id: str, retrieved_at: datetime) -> list[dict]:
    items = gh_api(f"/repos/{repo}/releases?per_page=100") or []
    rows = []
    for rel in items:
        if rel.get("draft") or not rel.get("published_at"):
            continue
        rows.append(
            {
                "doc_id": f"github:{repo}#{rel['id']}",
                "source": "github",
                "subsource": f"{coin_id}|{repo}",
                "published_at": datetime.fromisoformat(rel["published_at"].replace("Z", "+00:00")),
                "title": f"{repo} {rel.get('tag_name') or ''} {rel.get('name') or ''}".strip(),
                "text": (rel.get("body") or "")[:20000],
                "url": rel.get("html_url"),
                "author": (rel.get("author") or {}).get("login"),
                "retrieved_at": retrieved_at,
            }
        )
    return rows


def collect(
    symbols: list[str], out_dir: Path, log, cg_pause: float = 8.0, overrides: dict | None = None, coin_ids: dict | None = None
) -> pl.DataFrame:
    out_dir.mkdir(parents=True, exist_ok=True)
    mapping_path = out_dir / "symbol_map.json"
    mapping = json.loads(mapping_path.read_text()) if mapping_path.exists() else {}
    missing = [s for s in symbols if base_asset(s) not in mapping]
    if missing:
        mapping.update(map_symbols(missing))
    tickers_path = out_dir / "binance_coin_ids.json"
    if not tickers_path.exists():
        tickers_path.write_text(json.dumps(binance_coin_ids(), indent=1))
    mapping = resolve(mapping, json.loads(tickers_path.read_text()), {k.upper(): v for k, v in (coin_ids or {}).items()})
    mapping_path.write_text(json.dumps(mapping, indent=1))
    links_path = out_dir / "github_links.json"
    links = json.loads(links_path.read_text()) if links_path.exists() else {}
    for coin_id, urls in (overrides or {}).items():
        if not links.get(coin_id):
            links[coin_id] = list(urls)
    now = datetime.now(timezone.utc)
    for base in sorted({base_asset(s) for s in symbols}):
        ident = mapping.get(base)
        if not ident or ident["coin_id"] in links:
            continue
        try:
            info = coin_info(ident["coin_id"])
            links[ident["coin_id"]] = info["links"]
            if not ident.get("name"):
                ident["name"] = info["name"]
                mapping_path.write_text(json.dumps(mapping, indent=1))
            if info["symbol"] != base:
                log({"source": "github", "item": f"links/{ident['coin_id']}", "status": "check", "detail": f"CoinGecko symbol {info['symbol']} != Binance {base}"})
        except Exception as exc:
            log({"source": "github", "item": f"links/{ident['coin_id']}", "status": "error", "detail": str(exc)[:200]})
            continue
        links_path.write_text(json.dumps(links, indent=1))
        time.sleep(cg_pause)
    rows = []
    wanted = {mapping[base_asset(s)]["coin_id"] for s in symbols if base_asset(s) in mapping}
    for stale in (out_dir / "releases").glob("*.parquet"):
        if stale.stem not in wanted:
            stale.unlink()  # a coin the mapping no longer points at
    for coin_id, urls in sorted(links.items()):
        if coin_id not in wanted:
            continue
        dest = out_dir / "releases" / f"{coin_id}.parquet"
        if dest.exists():
            continue
        coin_rows = []
        try:
            repos = sorted({r for u in urls for r in repos_for(u)})
            for repo in repos:
                coin_rows += releases(repo, coin_id, now)
            dest.parent.mkdir(parents=True, exist_ok=True)
            docs_frame(coin_rows).write_parquet(dest)
            log({"source": "github", "item": coin_id, "status": "ok", "rows": len(coin_rows), "repos": len(repos)})
        except Exception as exc:
            log({"source": "github", "item": coin_id, "status": "error", "detail": str(exc)[:200]})
        rows += coin_rows
    return docs_frame(rows)
