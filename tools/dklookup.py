#!/usr/bin/env python3
"""Look up MPNs on the Digikey Product Information V4 API.

Reads DIGIKEY_CLIENT_ID / DIGIKEY_CLIENT_SECRET from the environment
(source ~/.config/secrets.env first). Prints one line per MPN with
stock, lifecycle and qty-1 price. Never prints credentials.

  python3 tools/dklookup.py MPN [MPN ...]
  python3 tools/dklookup.py --file mpns.txt
"""
import json, os, sys, time, urllib.request, urllib.error, urllib.parse

TOKEN_CACHE = "/tmp/dk_token.json"

def token():
    try:
        c = json.load(open(TOKEN_CACHE))
        if c["exp"] > time.time() + 30:
            return c["tok"]
    except Exception:
        pass
    cid = os.environ.get("DIGIKEY_CLIENT_ID", "")
    sec = os.environ.get("DIGIKEY_CLIENT_SECRET", "")
    if not cid or not sec:
        sys.exit("DIGIKEY_CLIENT_ID/SECRET not set; source ~/.config/secrets.env")
    body = urllib.parse.urlencode({
        "client_id": cid, "client_secret": sec,
        "grant_type": "client_credentials"}).encode()
    req = urllib.request.Request(
        "https://api.digikey.com/v1/oauth2/token", data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    json.dump({"tok": d["access_token"], "exp": time.time() + int(d["expires_in"])},
              open(TOKEN_CACHE, "w"))
    os.chmod(TOKEN_CACHE, 0o600)
    return d["access_token"]

def lookup(mpn):
    body = json.dumps({"Keywords": mpn, "Limit": 10, "Offset": 0}).encode()
    req = urllib.request.Request(
        "https://api.digikey.com/products/v4/search/keyword", data=body,
        headers={"Authorization": "Bearer " + token(),
                 "X-DIGIKEY-Client-Id": os.environ["DIGIKEY_CLIENT_ID"],
                 "X-DIGIKEY-Locale-Site": "US",
                 "X-DIGIKEY-Locale-Currency": "USD",
                 "Content-Type": "application/json"})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=40))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            return {"mpn": mpn, "status": "RATE-LIMITED",
                    "retry": e.headers.get("Retry-After")}
        return {"mpn": mpn, "status": f"HTTP {e.code}",
                "detail": e.read()[:160].decode("utf-8", "replace")}
    for p in d.get("Products", []):
        got = (p.get("ManufacturerProductNumber") or "").strip()
        if got.upper() != mpn.upper():
            continue
        price = None
        for v in p.get("ProductVariations", []):
            for b in v.get("StandardPricing", []):
                if b.get("BreakQuantity") == 1:
                    price = b.get("UnitPrice"); break
            if price: break
        if price is None:
            price = p.get("UnitPrice")
        marketplace = any(v.get("MarketPlace") for v in p.get("ProductVariations", []))
        return {"mpn": mpn, "status": "FOUND",
                "marketplace": marketplace,
                "mfr": (p.get("Manufacturer") or {}).get("Name"),
                "stock": p.get("QuantityAvailable"),
                "lifecycle": ((p.get("ProductStatus") or {}).get("Status")),
                "price1": price,
                "desc": ((p.get("Description") or {}).get("ProductDescription") or "")[:60],
                "datasheet": p.get("DatasheetUrl")}
    return {"mpn": mpn, "status": "NOT FOUND",
            "matches": d.get("ProductsCount", 0)}

if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--file":
        mpns = [l.strip() for l in open(args[1]) if l.strip() and not l.startswith("#")]
    else:
        mpns = args
    out = []
    for i, m in enumerate(mpns):
        r = lookup(m); out.append(r)
        if r["status"] == "FOUND":
            mk = " [MARKETPLACE]" if r.get("marketplace") else ""
            print(f"  {'OK ':4} {m:28} stock={r['stock'] or 0:>8}  {str(r['lifecycle'])[:10]:10} "
                  f"${r['price1']}  {r['mfr']}{mk}")
        else:
            print(f"  {'FAIL':4} {m:28} {r['status']} {r.get('detail','') or r.get('retry','')}")
        time.sleep(0.4)
    json.dump(out, open("/tmp/dk_results.json", "w"), indent=1)
