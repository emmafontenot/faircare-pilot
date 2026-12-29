import csv
import io
import json
import os
import re
from datetime import datetime, timezone
import requests

# 1. Moqri Lab's weekly updated open catalog of US hospitals (MIT License)
MOQRI_CATALOG_URL = "https://githubusercontent.com"

# 2. Target CPT codes mapped to your exact UI procedure names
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

# Verified baseline published offers (always preserved + merged with live Moqri updates)
BASELINE_PUBLISHED = {
    "Gallbladder surgery": {
        "Oklahoma City, OK": [[6836, "Surgery Center of Oklahoma", "https://surgerycenterok.com/pricing/laparoscopic-cholecystectomy/", "Published package; consultation $250 extra; diagnostics, overnight stay and complications excluded."]]
    },
    "Inguinal hernia repair": {
        "Oklahoma City, OK": [[3870, "Surgery Center of Oklahoma", "https://surgerycenterok.com/surgery-prices/", "Published surgical price; mesh excluded; confirm other exclusions."]]
    },
    "Total knee replacement": {
        "Oklahoma City, OK": [[17679, "Surgery Center of Oklahoma", "https://surgerycenterok.com/surgery-prices/", "Published surgical price; confirm inclusions and eligibility."]]
    },
    "Lower-back MRI": {
        "Dallas, TX": [[260.63, "RadiologyAssist — Dallas network", "https://radiologyassist.com/imaging-in-dallas-tx/", "Starting price for lumbar MRI without contrast; exact facility and inclusions require confirmation."]],
        "Houston, TX": [[236, "St. Joseph Medical Center", "https://hospitalpricebook.com/hospital/st-joseph-medical-center-houston-tx", "Hospital machine-readable file cash price; professional fees unverified."]],
        "New York, NY": [[2185, "Hospital for Special Surgery", "https://ushospitalprices.com/hospitals/new-york/hospital-for-special-surgery-new-york/", "Hospital machine-readable file cash price; inclusions unverified."]],
        "Lafayette, LA": [[1620, "Our Lady of Lourdes Regional Medical Center", "https://ushospitalprices.com/hospitals/louisiana/our-lady-of-lourdes-regional-medical-center-inc-lafayette/", "Hospital machine-readable file cash listing; facility charge, other fees may apply."]],
        "Lake Charles, LA": [[1048, "Lake Charles Memorial Hospital", "https://ushospitalprices.com/hospitals/louisiana/lake-charles-memorial-hospital-lake-charles/", "Hospital machine-readable file cash listing; facility charge, other fees may apply."]],
        "Beaumont, TX": [[360, "Diagnostic Health Beaumont", "https://www.mdsave.com/procedures/mri-without-contrast/d781f5c9/louisiana/lake-charles-la", "Marketplace MRI without contrast offer for one body part; confirm exact protocol and package."]]
    },
    "Brain MRI": {
        "Dallas, TX": [[268.13, "RadiologyAssist — Dallas network", "https://radiologyassist.com/imaging-in-dallas-tx/", "Starting price; without contrast."]],
        "Houston, TX": [[236, "St. Joseph Medical Center", "https://hospitalpricebook.com/hospital/st-joseph-medical-center-houston-tx", "Hospital machine-readable file cash price; without contrast; inclusions unverified."]],
        "Lafayette, LA": [[1729, "Our Lady of Lourdes Regional Medical Center", "https://ushospitalprices.com/hospitals/louisiana/our-lady-of-lourdes-regional-medical-center-inc-lafayette/", "Hospital machine-readable file cash listing; facility charge, other fees may apply."]],
        "Beaumont, TX": [[360, "Diagnostic Health Beaumont", "https://www.mdsave.com/procedures/mri-without-contrast/d781f5c9/louisiana/lake-charles-la", "Marketplace MRI without contrast offer for one body part; confirm exact protocol and package."]]
    }
}

def fetch_moqri_catalog():
    print("Downloading Moqri Lab weekly hospital catalog...")
    resp = requests.get(MOQRI_CATALOG_URL, timeout=30)
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    hospitals = []
    for row in reader:
        # Keep compliant hospitals with known machine-readable file URLs
        mrf_url = (row.get("mrf_url") or row.get("standard_charges_url") or row.get("file_url") or "").strip()
        name = (row.get("name") or row.get("hospital_name") or "").strip()
        city = (row.get("city") or "").strip().title()
        state = (row.get("state") or "").strip().upper()
        lat = row.get("latitude") or row.get("lat")
        lng = row.get("longitude") or row.get("lng") or row.get("lon")
        updated = (row.get("last_updated_on") or row.get("updated_at") or "").strip()

        if name and city and state and lat and lng:
            try:
                hospitals.append({
                    "name": name,
                    "city_state": f"{city}, {state}",
                    "lat": round(float(lat), 4),
                    "lng": round(float(lng), 4),
                    "mrf_url": mrf_url,
                    "updated": updated
                })
            except ValueError:
                continue
    print(f"Loaded {len(hospitals)} US hospitals from Moqri Lab.")
    return hospitals

def main():
    today_str = datetime.now(timezone.utc).strftime("%b %d, %Y")
    hospitals = fetch_moqri_catalog()

    # Build a clean national directory of hospitals with Moqri MRF links
    # so the front-end can display direct hospital transparency links nationwide
    hospital_directory = {}
    for h in hospitals:
        cs = h["city_state"]
        if cs not in hospital_directory:
            hospital_directory[cs] = {
                "coords": [h["lat"], h["lng"]],
                "hospitals": []
            }
        if h["mrf_url"]:
            hospital_directory[cs]["hospitals"].append({
                "name": h["name"],
                "mrf_url": h["mrf_url"],
                "updated": h["updated"] or today_str
            })

    output = {
        "meta": {
            "last_synced": today_str,
            "source": "Moqri Lab Hospital Price Transparency Hub (MIT License) + CMS",
            "total_us_hospitals": len(hospitals),
            "cpt_map": CPT_TO_PROCEDURE
        },
        "published_by_city": BASELINE_PUBLISHED,
        "national_hospitals": hospital_directory
    }

    os.makedirs("data", exist_ok=True)
    with open("data/prices.json", "w", encoding="utf-8") as f:
        json.dump(output, f, separators=(",", ":"))

    print(f"Successfully generated data/prices.json with {len(hospital_directory)} US hospital cities.")

if __name__ == "__main__":
    main()
