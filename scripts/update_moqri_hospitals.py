import csv
import io
import json
import os
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import pgeocode
import requests
from config import CPT_TO_PROCEDURE, BASELINE_PUBLISHED

HOST = ".".join(["raw", "githubusercontent", "com"])
BASE = f"https://{HOST}/Moqri-Lab/hospitals/main/data"
MOQRI_CATALOG_URL = f"{BASE}/catalog.csv"
MOQRI_REGISTRY_URL = f"{BASE}/registry/hospitals.csv"

def download_csv(url):
    resp = requests.get(url, timeout=45)
    resp.raise_for_status()
    return list(csv.DictReader(io.StringIO(resp.text)))

def parse_price(val):
    if val is None:
        return None
    cleaned = re.sub(r"[^0-9.]", "", str(val))
    try:
        num = float(cleaned)
        return round(num, 2) if 10.0 <= num <= 150000.0 else None
    except ValueError:
        return None

def parse_csv_text(text, hosp, url, today_str):
    lines = text.splitlines()
    header_idx = next((i for i, l in enumerate(lines[:6]) if "description" in l.lower() and ("code" in l.lower() or "standard_charge" in l.lower())), 0)
    found, seen_cpts = list(), set()
    for row in csv.DictReader(lines[header_idx:]):
        if len(seen_cpts) >= len(CPT_TO_PROCEDURE):
            break
        code_val, cash_val = "", None
        for k, v in row.items():
            if not k or not v:
                continue
            kl = k.lower().strip()
            if kl in ("code|1", "code|2", "code", "cpt", "hcpcs", "billing_code") or kl.startswith("code|"):
                c_clean = v.strip().split()[0]
                if c_clean in CPT_TO_PROCEDURE:
                    code_val = c_clean
            elif "discounted_cash" in kl or "cash" in kl or "self_pay" in kl:
                cash_val = parse_price(v) or cash_val
        if code_val and cash_val and code_val not in seen_cpts:
            seen_cpts.add(code_val)
            found.append({"procedure": CPT_TO_PROCEDURE[code_val], "state": hosp["state"], "city_state": hosp["city_state"], "offer": [cash_val, hosp["name"], url, f"Hospital MRF cash charge (CPT {code_val}); verify professional fees · synced {today_str}."]})
    return found

def parse_json_text(text, hosp, url, today_str):
    found, seen = list(), set()
    try:
        data = json.loads(text)
        items = data.get("standard_charge_information", list()) if isinstance(data, dict) else (data if isinstance(data, list) else list())
        for item in items:
            if not isinstance(item, dict) or len(seen) >= len(CPT_TO_PROCEDURE):
                break
            matched_cpt = ""
            codes = item.get("code_information") or item.get("codes") or list()
            for c in (codes if isinstance(codes, list) else list()):
                code = str(c.get("code", "")).strip()
                if code in CPT_TO_PROCEDURE:
                    matched_cpt = code
                    break
            if not matched_cpt or matched_cpt in seen:
                continue
            for sc in item.get("standard_charges", list()):
                cash = parse_price(sc.get("discounted_cash") or sc.get("cash_price") or sc.get("self_pay"))
                if cash:
                    seen.add(matched_cpt)
                    found.append({"procedure": CPT_TO_PROCEDURE[matched_cpt], "state": hosp["state"], "city_state": hosp["city_state"], "offer": [cash, hosp["name"], url, f"Hospital JSON MRF cash charge (CPT {matched_cpt}); verify professional fees · synced {today_str}."]})
                    break
    except Exception:
        pass
    return found

def extract_prices_from_mrf(hosp, today_str):
    url = hosp["mrf_url"]
    if not url:
        return list()
    low_url = url.lower().split("?")[0]
    try:
        with requests.get(url, stream=True, timeout=10, headers={"User-Agent": "FaircareBot/1.0"}) as r:
            if r.status_code != 200:
                return list()
            raw_bytes = bytearray()
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    raw_bytes.extend(chunk)
                    if len(raw_bytes) > 22_000_000:
                        break
        if low_url.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                for inner in zf.namelist():
                    if inner.lower().endswith(".csv"):
                        return parse_csv_text(zf.read(inner)[:18_000_000].decode("utf-8", errors="ignore"), hosp, url, today_str)
                    if inner.lower().endswith(".json"):
                        return parse_json_text(zf.read(inner).decode("utf-8", errors="ignore"), hosp, url, today_str)
            return list()
        text = raw_bytes.decode("utf-8", errors="ignore")
        if low_url.endswith(".json") or text.lstrip().startswith("{"):
            return parse_json_text(text, hosp, url, today_str)
        return parse_csv_text(text, hosp, url, today_str)
    except Exception:
        return list()

def main():
    today_str = datetime.now(timezone.utc).strftime("%b %d, %Y")
    nomi = pgeocode.Nominatim("us")
    registry_rows = download_csv(MOQRI_REGISTRY_URL)
    catalog_rows = download_csv(MOQRI_CATALOG_URL)

    mrf_by_ccn = dict()
    for row in catalog_rows:
        ccn = (row.get("ccn") or row.get("CCN") or row.get("provider_id") or "").strip().zfill(6)
        mrf_url = (row.get("mrf_url") or row.get("standard_charges_url") or row.get("url") or row.get("file_url") or "").strip()
        updated = (row.get("last_updated_on") or row.get("last_modified") or "").strip()
        if ccn and mrf_url:
            mrf_by_ccn.setdefault(ccn, list()).append({"mrf_url": mrf_url, "updated": updated})

    hospital_directory, candidates = dict(), list()
    for row in registry_rows:
        ccn = (row.get("ccn") or row.get("CCN") or row.get("provider_id") or "").strip().zfill(6)
        name = (row.get("name") or row.get("hospital_name") or row.get("FAC_NAME") or "").strip()
        city = (row.get("city") or row.get("CITY") or "").strip().title()
        state = (row.get("state") or row.get("STATE") or "").strip().upper()
        z = re.sub(r"[^0-9]", "", (row.get("zip") or row.get("zip_code") or row.get("ZIP") or ""))[:5].zfill(5)
        if not (name and city and state and len(z) == 5):
            continue
        geo = nomi.query_postal_code(z)
        if geo is None or str(geo.latitude) == "nan" or str(geo.longitude) == "nan":
            continue
        cs = f"{city}, {state}"
        pt = [round(float(geo.latitude), 4), round(float(geo.longitude), 4)]
        hospital_directory.setdefault(cs, {"state": state, "coords": pt, "hospitals": list()})
        files = mrf_by_ccn.get(ccn, list())
        if files:
            h_obj = {"ccn": ccn, "name": name, "state": state, "city_state": cs, "mrf_url": files[0]["mrf_url"], "updated": files[0]["updated"] or today_str}
            hospital_directory[cs]["hospitals"].append(h_obj)
            candidates.append(h_obj)

    by_state = dict()
    for proc, city_map in BASELINE_PUBLISHED.items():
        for cs, offers in city_map.items():
            st = cs.split(",")[-1].strip()
            by_state.setdefault(st, dict()).setdefault(proc, dict())[cs] = list(offers)

    extracted_count = 0
    with ThreadPoolExecutor(max_workers=32) as pool:
        for fut in as_completed([pool.submit(extract_prices_from_mrf, h, today_str) for h in candidates]):
            for item in fut.result():
                by_state.setdefault(item["state"], dict()).setdefault(item["procedure"], dict()).setdefault(item["city_state"], list()).append(item["offer"])
                extracted_count += 1

    os.makedirs("data/states", exist_ok=True)
    for st, proc_map in by_state.items():
        with open(f"data/states/{st}.json", "w", encoding="utf-8") as f:
            json.dump(proc_map, f, separators=(",", ":"))

    # Also build combined prices.json + master hospital index so all reporting hospitals are searchable
    merged_all = dict()
    for st, proc_map in by_state.items():
        for proc, cmap in proc_map.items():
            merged_all.setdefault(proc, dict()).update(cmap)

    with open("data/prices.json", "w", encoding="utf-8") as f:
        json.dump({"meta": {"last_synced": today_str, "source": "Moqri Lab Hospital Price Transparency Hub (MIT License) + CMS", "reporting_hospitals": len(candidates), "total_cities_geocoded": len(hospital_directory), "extracted_mrf_prices": extracted_count}, "published_by_city": merged_all, "national_hospitals": hospital_directory}, f, separators=(",", ":"))
    print(f"Done! {len(candidates)} reporting hospitals across {len(hospital_directory)} cities; {extracted_count} CPT cash prices extracted across {len(by_state)} states.")

main()
