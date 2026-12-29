import csv
import io
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import requests
from config import CPT_TO_PROCEDURE, BASELINE_PUBLISHED

HOST = ".".join(["raw", "githubusercontent", "com"])
BASE = f"https://{HOST}/Moqri-Lab/hospitals/main/data"
MOQRI_CATALOG_URL = f"{BASE}/catalog.csv"
MOQRI_REGISTRY_URL = f"{BASE}/registry/hospitals.csv"
ZIP_GEO_URL = f"https://{HOST}/scpike/us-state-county-zip/master/geo-data.csv"

def download_csv(url):
    print(f"Fetching {url} ...")
    resp = requests.get(url, timeout=45)
    resp.raise_for_status()
    return list(csv.DictReader(io.StringIO(resp.text)))

def build_zip_lookup():
    zip_coords, city_coords = dict(), dict()
    try:
        for r in download_csv(ZIP_GEO_URL):
            z = (r.get("zipcode") or "").strip().zfill(5)
            city = (r.get("city") or "").strip().title()
            st = (r.get("state_abbr") or r.get("state") or "").strip().upper()
            lat, lng = r.get("latitude"), r.get("longitude")
            if lat and lng:
                try:
                    pt = [round(float(lat), 4), round(float(lng), 4)]
                    if z:
                        zip_coords[z] = pt
                    if city and st and f"{city}, {st}" not in city_coords:
                        city_coords[f"{city}, {st}"] = pt
                except ValueError:
                    pass
    except Exception as e:
        print("ZIP lookup warning:", e)
    return zip_coords, city_coords

def parse_price(val):
    if not val:
        return None
    cleaned = re.sub(r"[^0-9.]", "", str(val))
    try:
        num = float(cleaned)
        return round(num, 2) if 5.0 <= num <= 150000.0 else None
    except ValueError:
        return None

def extract_prices_from_csv_mrf(hosp, today_str):
    url = hosp["mrf_url"]
    if not url or not url.lower().endswith(".csv"):
        return list()
    found = list()
    try:
        with requests.get(url, stream=True, timeout=12, headers={"User-Agent": "FaircareBot/1.0"}) as r:
            if r.status_code != 200:
                return list()
            chunks, bytes_read = list(), 0
            for chunk in r.iter_content(chunk_size=65536, decode_unicode=True):
                if chunk:
                    chunks.append(chunk)
                    bytes_read += len(chunk)
                    if bytes_read > 12_000_000:
                        break
            lines = "".join(chunks).splitlines()
        header_idx = next((i for i, l in enumerate(lines[:5]) if "description" in l.lower() and ("code" in l.lower() or "standard_charge" in l.lower())), 0)
        seen_cpts = set()
        for row in csv.DictReader(lines[header_idx:]):
            if len(seen_cpts) >= len(CPT_TO_PROCEDURE):
                break
            code_val, cash_val = "", None
            for k, v in row.items():
                if not k or not v:
                    continue
                kl = k.lower().strip()
                if kl in ("code|1", "code", "cpt", "hcpcs", "billing_code") or kl.startswith("code|"):
                    if v.strip() in CPT_TO_PROCEDURE:
                        code_val = v.strip()
                elif "discounted_cash" in kl or "cash" in kl or "self_pay" in kl:
                    cash_val = parse_price(v) or cash_val
            if code_val and cash_val and code_val not in seen_cpts:
                seen_cpts.add(code_val)
                found.append({"procedure": CPT_TO_PROCEDURE[code_val], "city_state": hosp["city_state"], "offer": [cash_val, hosp["name"], url, f"Hospital MRF cash charge (CPT {code_val}); verify professional fees · synced {today_str}."]})
    except Exception:
        return list()
    return found

def main():
    today_str = datetime.now(timezone.utc).strftime("%b %d, %Y")
    zip_coords, city_coords = build_zip_lookup()
    registry_rows = download_csv(MOQRI_REGISTRY_URL)
    catalog_rows = download_csv(MOQRI_CATALOG_URL)

    mrf_by_ccn = dict()
    for row in catalog_rows:
        ccn = (row.get("ccn") or row.get("CCN") or "").strip()
        mrf_url = (row.get("mrf_url") or row.get("standard_charges_url") or row.get("url") or row.get("file_url") or "").strip()
        updated = (row.get("last_updated_on") or row.get("last_modified") or "").strip()
        if ccn and mrf_url:
            mrf_by_ccn.setdefault(ccn, list()).append({"mrf_url": mrf_url, "updated": updated})

    hospital_directory, csv_candidates = dict(), list()
    for row in registry_rows:
        ccn = (row.get("ccn") or row.get("CCN") or "").strip()
        name = (row.get("name") or row.get("hospital_name") or row.get("FAC_NAME") or "").strip()
        city = (row.get("city") or row.get("CITY") or "").strip().title()
        state = (row.get("state") or row.get("STATE") or "").strip().upper()
        z = (row.get("zip") or row.get("zip_code") or row.get("ZIP") or "").strip()[:5].zfill(5)
        if not (name and city and state):
            continue
        cs = f"{city}, {state}"
        pt = zip_coords.get(z) or city_coords.get(cs)
        if not pt:
            continue
        hospital_directory.setdefault(cs, {"coords": pt, "hospitals": list()})
        files = mrf_by_ccn.get(ccn, list())
        if files:
            h_obj = {"ccn": ccn, "name": name, "city_state": cs, "mrf_url": files[0]["mrf_url"], "updated": files[0]["updated"] or today_str}
            hospital_directory[cs]["hospitals"].append(h_obj)
            if h_obj["mrf_url"].lower().endswith(".csv"):
                csv_candidates.append(h_obj)

    published_merged = json.loads(json.dumps(BASELINE_PUBLISHED))
    extracted_count = 0
    with ThreadPoolExecutor(max_workers=16) as pool:
        for fut in as_completed([pool.submit(extract_prices_from_csv_mrf, h, today_str) for h in csv_candidates[:400]]):
            for item in fut.result():
                published_merged.setdefault(item["procedure"], dict()).setdefault(item["city_state"], list()).append(item["offer"])
                extracted_count += 1

    os.makedirs("data", exist_ok=True)
    with open("data/prices.json", "w", encoding="utf-8") as f:
        json.dump({"meta": {"last_synced": today_str, "source": "Moqri Lab Hospital Price Transparency Hub (MIT License) + CMS", "total_cities_geocoded": len(hospital_directory), "extracted_mrf_prices": extracted_count}, "published_by_city": published_merged, "national_hospitals": hospital_directory}, f, separators=(",", ":"))
    print(f"Done! Geocoded {len(hospital_directory)} cities and extracted {extracted_count} real hospital cash prices.")

main()
