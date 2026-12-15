"""Weekly build: download WCA public export, score everyone with fixed params, write JSON for the site.
Usage: python scripts/build.py [--local DIR]   (DIR = folder with extracted WCA_export_*.tsv)"""
import argparse, glob, io, json, os, re, sys, urllib.request, zipfile
from datetime import datetime, timezone
import numpy as np, pandas as pd
np.seterr(divide="ignore", invalid="ignore")

API = "https://www.worldcubeassociation.org/api/v0/export/public"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "site", "data")
TOP_N = 5000  # rows kept per ranking file

def fetch_export(dest):
    meta = json.load(urllib.request.urlopen(API))
    url = meta.get("tsv_url") or meta.get("tsv")
    if not url:
        sys.exit(f"TSV download URL not found in API response. Keys: {list(meta)}")
    data = urllib.request.urlopen(url).read()
    zipfile.ZipFile(io.BytesIO(data)).extractall(dest)
    # The format version is documented in metadata.json inside the export; fall back to the API response.
    mf = glob.glob(os.path.join(dest, "**", "metadata.json"), recursive=True)
    md = json.load(open(mf[0], encoding="utf-8")) if mf else {}
    ver = str(md.get("export_format_version") or meta.get("export_version") or meta.get("export_format_version") or "")
    date = str(md.get("export_date") or meta.get("export_date") or "")
    if not ver.lstrip("vV").startswith("2."):  # e.g. "v2.0.2" or "2.0.2"
        sys.exit(f"Unsupported export format '{ver}'; review build.py. API keys: {list(meta)}, metadata keys: {list(md)}")
    return date, ver

def table(d, name):
    f = glob.glob(os.path.join(d, "**", f"*{name}.tsv"), recursive=True)
    return pd.read_csv(f[0], sep="\t", dtype=str, keep_default_na=False) if f else None

def col(df, *names):
    for n in names:
        if n in df.columns: return n
    raise KeyError(names)

def mbf_value(v):
    s = f"{int(v):09d}"
    t = int(s[2:7]); t = 3600 if t == 99999 else min(t, 3600)
    return (99 - int(s[:2])) + (3600 - t) / 3600

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--local"); a = ap.parse_args()
    if a.local: d, date, ver = a.local, "local", "local"
    else:
        d = "/tmp/wca"; date, ver = fetch_export(d)
    params = json.load(open(os.path.join(ROOT, "params.json")))
    rs, ra = table(d, "ranks_single"), table(d, "ranks_average")
    persons, countries, conts = table(d, "persons"), table(d, "countries"), table(d, "continents")

    pts = {}
    for ev in params["events"]:
        src = ra if ev["basis"] == "average" else rs
        x = src[src[col(src, "event_id", "eventId")] == ev["id"]]
        ids = x[col(x, "person_id", "personId")]
        best = x["best"].astype(np.int64)
        if ev["id"] == "333mbf": val = best.map(mbf_value).astype(float)
        else: val = best / 100.0  # centiseconds, or FMC mean x100
        val = pd.Series(val.values, index=ids.values)
        t, b = ev["T1000"], ev["b"]
        u = np.log(val / b) / np.log(t / b) if ev["higher_better"] else np.log(b / val) / np.log(b / t)
        pts[ev["id"]] = 1000 * np.clip(u, 0, None) ** ev["c"]
    P = pd.DataFrame(pts).fillna(0.0)
    P["total"] = P.sum(axis=1)

    pid = col(persons, "wca_id", "id")
    p1 = persons[persons[col(persons, "sub_id", "subid")] == "1"].set_index(pid)
    cid = col(p1, "country_id", "countryId")
    P = P.join(p1[["name", cid]].rename(columns={cid: "country"}), how="inner")
    cont_of, cont_names = {}, {}
    if countries is not None:
        cont_of = dict(zip(countries["id"], countries[col(countries, "continent_id", "continentId")]))
        if conts is not None: cont_names = dict(zip(conts["id"], conts["name"]))
    P["continent"] = P["country"].map(cont_of).fillna("")
    cname = {}
    if countries is not None:  # display name (e.g. id "USA" -> "United States"); falls back to the id
        ncol = next((c for c in ("name", "name_en") if c in countries.columns), None)
        if ncol: cname = dict(zip(countries["id"], countries[ncol]))
    P["country_name"] = P["country"].map(cname).fillna(P["country"])
    P = P.sort_values("total", ascending=False)
    P["wr"] = P["total"].rank(ascending=False, method="min").astype(int)
    P["cr"] = P.groupby("continent")["total"].rank(ascending=False, method="min").astype(int)
    P["nr"] = P.groupby("country")["total"].rank(ascending=False, method="min").astype(int)

    evs = [e["id"] for e in params["events"]]
    def rows(df, rk):
        return [[int(r[rk]), int(r.wr), i, r["name"], r.country_name, int(round(float(r.total))),
                 [int(round(r[e])) for e in evs]] for i, r in df.head(TOP_N).iterrows()]
    def dump(path, obj):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(obj, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    slug = lambda s: re.sub(r"[^A-Za-z0-9]+", "_", s)
    dump(f"{OUT}/world.json", rows(P, "wr"))
    for c, g in P[P.continent != ""].groupby("continent"): dump(f"{OUT}/continent/{slug(c)}.json", rows(g, "cr"))
    for c, g in P.groupby("country"): dump(f"{OUT}/country/{slug(c)}.json", rows(g, "nr"))
    dump(f"{OUT}/meta.json", {
        "export_date": date, "format_version": ver, "params_version": params["version"],
        "built_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "events": [e["name"] for e in params["events"]], "top_n": TOP_N,
        "continents": sorted([[slug(c), cont_names.get(c, c.strip("_"))] for c in P.continent.unique() if c], key=lambda x: x[1]),
        "countries": sorted([[slug(c), cname.get(c, c), int(n)] for c, n in P.country.value_counts().items()], key=lambda x: x[1])})
    print(f"built {len(P)} competitors from export {date}")

if __name__ == "__main__":
    main()