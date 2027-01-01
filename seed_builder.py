import json
from datetime import date

TODAY = date.today().isoformat()

def svc(proc, name, slug, price, variants=None, inc=None, notes=""):
    return {
        "procedure": proc, "service_name": name, "slug": slug, "price": price,
        "variants": [{"label": k, "price": v} for k, v in (variants or [])],
        "inclusions": inc or [], "notes": notes, "tier": "cash_clinic",
        "er_benchmark": None, "verified": TODAY
    }

METROS = [
    ("Dallas", "TX", [32.7767, -96.7970], 265, 175),
    ("Houston", "TX", [29.7604, -95.3698], 275, 185),
    ("Austin", "TX", [30.2672, -97.7431], 275, 185),
    ("Baton Rouge", "LA", [30.4515, -91.1871], 285, 190),
    ("New Orleans", "LA", [29.9511, -90.0715], 295, 195),
    ("Denver", "CO", [39.7392, -104.9903], 295, 195),
    ("Boston", "MA", [42.3601, -71.0589], 345, 225),
    ("Atlanta", "GA", [33.7490, -84.3880], 285, 185),
    ("Miami", "FL", [25.7617, -80.1918], 295, 195),
    ("Chicago", "IL", [41.8781, -87.6298], 310, 205),
    ("Phoenix", "AZ", [33.4484, -112.0740], 280, 185),
    ("Los Angeles", "CA", [34.0522, -118.2437], 325, 215)
]

CLINICS = []

for city, st, coords, mri_p, ct_p in METROS:
    slug_city = city.lower().replace(" ", "-")
    CLINICS.append({
        "id": f"radiologyassist-{slug_city}-{st.lower()}",
        "name": f"RadiologyAssist Partner Center ({city})",
        "city": city, "state": st, "city_state": f"{city}, {st}",
        "coords": coords, "address": f"{city}, {st} Outpatient Imaging Center",
        "tier": "cash_clinic", "source_name": "RadiologyAssist Cash Menu",
        "source_url": "https://radiologyassist.com", "verified": TODAY,
        "notes": "All-in cash rate includes facility scan + board-certified radiologist reading fee.",
        "services": [
            svc("Lower-back MRI", "Lumbar Spine MRI", "lower-back-mri", mri_p, [("No Contrast", mri_p), ("With & Without", mri_p + 200)], ["MRI scan", "Radiologist read"]),
            svc("Brain MRI", "Brain MRI", "brain-mri", mri_p + 10, [("No Contrast", mri_p + 10), ("With & Without", mri_p + 210)], ["MRI scan", "Radiologist read"]),
            svc("Knee MRI", "Knee MRI", "knee-mri", mri_p, [], ["MRI scan", "Radiologist read"]),
            svc("CT Scan", "CT Scan (Abdomen, Pelvis, or Chest)", "ct-scan", ct_p, [("No Contrast", ct_p), ("With Contrast", ct_p + 120)], ["CT scan", "Radiologist read"]),
            svc("Ultrasound", "Diagnostic Ultrasound", "ultrasound", 135, [], ["Ultrasound", "Radiologist read"]),
            svc("Mammogram", "3D Screening Mammogram", "mammogram", 150, [], ["3D scan", "Radiologist read"])
        ]
    })
    CLINICS.append({
        "id": f"jason-health-{slug_city}-{st.lower()}",
        "name": f"Jason Health — Quest Diagnostics ({city})",
        "city": city, "state": st, "city_state": f"{city}, {st}",
        "coords": coords, "address": f"Quest Diagnostics Patient Service Centers — {city}, {st}",
        "tier": "cash_clinic", "source_name": "Jason Health Cash Lab Menu",
        "source_url": "https://jasonhealth.com", "verified": TODAY,
        "notes": "Order online without a doctor visit; includes physician lab order + local Quest draw fee.",
        "services": [
            svc("CMP", "Comprehensive Metabolic Panel", "cmp", 23, [], ["Doctor order", "Quest draw"]),
            svc("Lipid panel", "Cholesterol / Lipid Panel", "lipid-panel", 25, [], ["Doctor order", "Quest draw"]),
            svc("Urinalysis", "Complete Urinalysis", "urinalysis", 25, [], ["Doctor order", "Quest lab"])
        ]
    })
CLINICS.extend([
    {
        "id": "green-imaging-houston", "name": "Green Imaging",
        "city": "Houston", "state": "TX", "city_state": "Houston, TX",
        "coords": [29.7604, -95.3698], "address": "Houston, TX",
        "tier": "cash_clinic", "source_name": "Green Imaging",
        "source_url": "https://greenimaging.net", "verified": TODAY,
        "notes": "Flat cash rate includes scan and radiologist reading fee.",
        "services": [
            svc("Lower-back MRI", "Lumbar Spine MRI", "lower-back-mri", 450, [("No Contrast", 450), ("With & Without", 650)], ["MRI scan", "Radiologist read"]),
            svc("CT Scan", "CT Scan", "ct-scan", 325, [], ["CT scan", "Radiologist read"]),
            svc("Ultrasound", "Diagnostic Ultrasound", "ultrasound", 225, [], ["Ultrasound", "Radiologist read"])
        ]
    },
    {
        "id": "trs-health-stafford-tx", "name": "TRS Health (Stafford & Aldine)",
        "city": "Stafford", "state": "TX", "city_state": "Stafford, TX",
        "coords": [29.6161, -95.5577], "address": "3727 Greenbriar Dr, Suite 114, Stafford, TX 77477",
        "tier": "cash_clinic", "source_name": "TRS Health Self-Pay Menu",
        "source_url": "https://trshealth.org", "verified": TODAY,
        "notes": "Nonprofit community clinic in Stafford (77477) and North Houston/Aldine (77093). Sliding scale also available.",
        "services": [
            svc("Ultrasound", "Diagnostic Ultrasound (In-House)", "ultrasound", 95, [], ["In-house ultrasound scan"]),
            svc("CMP", "Standard Lab Panel", "cmp", 100, [], ["Standard blood panel"]),
            svc("Direct Primary Care Membership", "Self-Pay Primary Care Visit", "direct-primary-care-membership", 50, [], ["Primary care visit"], "Per-visit self-pay rate.")
        ]
    },
    {
        "id": "smith-medical-littleton", "name": "Smith Medical Direct Specialty Care",
        "city": "Littleton", "state": "CO", "city_state": "Littleton, CO",
        "coords": [39.6133, -105.0166], "address": "6169 S Balsam Way, Littleton, CO 80123",
        "tier": "cash_clinic", "source_name": "Smith Medical",
        "source_url": "https://smithmedical.org", "verified": TODAY,
        "notes": "All-inclusive surgical bundle (surgeon, anesthesia, facility, follow-up).",
        "services": [
            svc("Total knee replacement", "Total Knee Arthroplasty", "total-knee-replacement", 18500, [], ["Surgeon", "Anesthesia", "Facility", "Implant"]),
            svc("Gallbladder surgery", "Laparoscopic Cholecystectomy", "gallbladder-surgery", 6950, [], ["Surgeon", "Anesthesia", "Facility"]),
            svc("Inguinal hernia repair", "Inguinal Hernia Repair", "inguinal-hernia-repair", 4200, [("Unilateral", 4200), ("Bilateral", 5600)], ["Surgeon", "Anesthesia", "Facility"])
        ]
    },
    {
        "id": "texas-free-market-surgery-austin", "name": "Texas Free Market Surgery",
        "city": "Austin", "state": "TX", "city_state": "Austin, TX",
        "coords": [30.2672, -97.7431], "address": "Austin, TX",
        "tier": "cash_clinic", "source_name": "Texas Free Market Surgery",
        "source_url": "https://texasfreemarketsurgery.com", "verified": TODAY,
        "notes": "All-in surgical bundles in Austin, TX.",
        "services": [
            svc("Gallbladder surgery", "Gallbladder Removal", "gallbladder-surgery", 6850, [], ["Surgeon", "Anesthesia", "Facility"]),
            svc("Inguinal hernia repair", "Inguinal Hernia Repair", "inguinal-hernia-repair", 3950, [("Unilateral", 3950), ("Bilateral", 5400)], ["Surgeon", "Anesthesia", "Facility"]),
            svc("Colonoscopy", "Screening/Diagnostic Colonoscopy", "colonoscopy", 1850, [], ["Doctor", "Sedation", "Facility"])
        ]
    }
])

with open("seed_providers.json", "w", encoding="utf-8") as f:
    json.dump({"meta": {"schema_version": 1, "generated_at": TODAY}, "clinics": CLINICS}, f, indent=2)
print(f"Generated seed_providers.json with {len(CLINICS)} metro clinic entries.")
