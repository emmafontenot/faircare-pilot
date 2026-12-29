import csv
import io
import json
import os
from datetime import datetime, timezone
import requests

# Construct URL cleanly from parts so nothing truncates it
HOST = ".".join(["raw", "githubusercontent", "com"])
BASE = f"https://{HOST}/Moqri-Lab/hospitals/main/data"
MOQRI_CATALOG_URL = f"{BASE}/catalog.csv"
MOQRI_REGISTRY_URL = f"{BASE}/registry/hospitals.csv"

CPT_TO_PROCEDURE = {
    "85025": "Complete blood count",
    "80053": "Comprehensive metabolic panel",
    "80061": "Lipid panel",
    "83036": "Hemoglobin A1c",
    "84443": "Thyroid TSH test",
    "72148": "Lower-back MRI",
    "70551": "Brain MRI",
    "73721": "Knee MRI",
    "74150": "CT scan (abdomen, without contrast)",
    "71046": "Chest X-ray",
    "77067": "Screening mammogram",
    "76700": "Abdominal ultrasound",
    "76856": "Pelvic ultrasound (transabdominal)",
    "76830": "Transvaginal + pelvic ultrasound",
    "88175": "Pap smear",
    "87624": "HPV test",
    "84153": "PSA blood test",
    "45378": "Colonoscopy",
    "47562": "Gallbladder surgery",
    "49505": "Inguinal hernia repair",
    "27447": "Total knee replacement"
}

BASELINE_PUBLISHED = {
    "Gallbladder surgery": {
        "Oklahoma City, OK": [[6836, "Surgery Center of Oklahoma", "https://surgerycenterok.com", "Published package; consultation $250 extra; diagnostics, overnight stay and complications excluded."]]
    },
    "Inguinal hernia repair": {
        "Oklahoma City, OK": [[3870, "Surgery Center of Oklahoma", "https://surgerycenterok.com", "Published surgical price; mesh excluded; confirm other exclusions."]]
    },
    "Total knee replacement": {
        "Oklahoma City, OK": [[17679, "Surgery Center of Oklahoma", "https://surgerycenterok.com", "Published surgical price; confirm inclusions and eligibility."]]
    },
    "Lower-back MRI": {
        "Dallas, TX": [[260.63, "RadiologyAssist — Dallas network", "https://radiologyassist.com", "Starting price for lumbar MRI without contrast; exact facility and inclusions require confirmation."]],
        "Houston, TX": [[236, "St. Joseph Medical Center", "https://hospitalpricebook.com", "Hospital machine-readable file cash price; professional fees unverified."]],
        "New York, NY": [[2185, "Hospital for Special Surgery", "https://ushospitalprices.com", "Hospital machine-readable file cash price; inclusions unverified."]],
        "Lafayette, LA": [[1620, "Our Lady of Lourdes Regional Medical Center", "https://ushospitalprices.com", "Hospital machine-readable file cash listing; facility charge, other fees may apply."]],
        "Lake Charles, LA": [[1048, "Lake Charles Memorial Hospital", "https://ushospitalprices.com", "Hospital machine-readable file cash listing; facility charge, other fees may apply."]],
        "Beaumont, TX": [[360, "Diagnostic Health Beaumont", "https://mdsave.com", "Marketplace MRI without contrast offer for one body part; confirm exact protocol and package."]]
    },
    "Brain MRI": {
        "Dallas, TX": [[268.13, "RadiologyAssist — Dallas network", "https://radiologyassist.com", "Starting price; without contrast."]],
        "Houston, TX": [[236, "St. Joseph Medical Center", "https://hospitalpricebook.com", "Hospital machine-readable file cash price; without contrast; inclusions unverified."]],
        "Lafayette, LA": [[1729, "Our Lady of Lourdes Regional Medical Center", "https://ushospitalprices.com", "Hospital machine-readable file cash listing; facility charge, other fees may apply."]],
        "Beaumont, TX": [[360, "Diagnostic Health Beaumont", "https://mdsave.com", "Marketplace MRI without contrast offer for one body part; confirm exact protocol and package."]]
    }
}

def download_csv(url):
    print(f"Fetching {url} ...")
    resp = requests.get(url, timeout=45)
    resp.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(resp.text)))
    if rows:
        print(f"Loaded {len(rows)} rows. Columns: {list(rows[0].keys())[:10]}")
    return rows

def main():
    today_str = datetime.now(timezone.utc).strftime("%b %d, %Y")
    registry_rows = download_csv(MOQRI_REGISTRY_URL)
    catalog_rows = download_csv(MOQRI_CATALOG_URL)

    mrf_by_ccn = {}
    for row in catalog_rows:
        ccn = (row.get("ccn") or row.get("CCN") or "").strip()
        mrf_url = (row.get("mrf_url") or row.get("standard_charges_url") or row.get("url") or row.get("file_url") or "").strip()
        updated = (row.get("last_updated_on") or row.get("last_modified") or "").strip()
        if ccn and mrf_url:
            mrf_by_ccn.setdefault(ccn, []).append({"mrf_url": mrf_url, "updated": updated})

    hospital_directory = {}
    matched_count = 0

    for row in registry_rows:
        ccn = (row.get("ccn") or row.get("CCN") or "").strip()
        name = (row.get("name") or row.get("hospital_name") or row.get("FAC_NAME") or "").strip()
        city = (row.get("city") or row.get("CITY") or "").strip().title()
        state = (row.get("state") or row.get("STATE") or "").strip().upper()
        lat = row.get("latitude") or row.get("lat") or row.get("LATITUDE")
        lng = row.get("longitude") or row.get("lng") or row.get("lon") or row.get("LONGITUDE")

        if not (name and city and state):
            continue

        cs = f"{city}, {state}"
        if cs not in hospital_directory:
            coords = None
            try:
                if lat and lng:
                    coords = [round(float(lat), 4), round(float(lng), 4)]
            except ValueError:
                coords = None
            hospital_directory[cs] = {"coords": coords, "hospitals": []}

        files = mrf_by_ccn.get(ccn, [])
        if files:
            matched_count += 1
            hospital_directory[cs]["hospitals"].append({
                "ccn": ccn,
                "name": name,
                "mrf_url": files[0]["mrf_url"],
                "updated": files[0]["updated"] or today_str
            })

    output = {
        "meta": {
            "last_synced": today_str,
            "source": "Moqri Lab Hospital Price Transparency Hub (MIT License) + CMS",
            "total_registry_hospitals": len(registry_rows),
            "hospitals_with_mrf": matched_count,
            "cpt_map": CPT_TO_PROCEDURE
        },
        "published_by_city": BASELINE_PUBLISHED,
        "national_hospitals": hospital_directory
    }

    os.makedirs("data", exist_ok=True)
    with open("data/prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, separators=(",", ":"))

    print(f"Done! Saved data/prices.json ({len(hospital_directory)} cities, {matched_count} hospitals with MRF links).")

if __name__ == "__main__":
    main()
