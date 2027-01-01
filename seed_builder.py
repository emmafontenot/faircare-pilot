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

CLINICS = [
    {
        "id": "radiologyassist-nationwide", "name": "RadiologyAssist Network",
        "city": "Dallas", "state": "TX", "city_state": "Dallas, TX (Nationwide)",
        "coords": [32.7767, -96.797], "address": "Nationwide Outpatient Imaging",
        "tier": "cash_clinic", "source_name": "RadiologyAssist",
        "source_url": "https://radiologyassist.com", "verified": TODAY,
        "notes": "All-in cash rate includes scan + radiologist read across 40+ states.",
        "services": [
            svc("Lower-back MRI", "Lumbar Spine MRI", "lower-back-mri", 265, [("No Contrast", 265), ("With & Without", 475)], ["MRI scan", "Radiologist read"]),
            svc("Brain MRI", "Brain MRI", "brain-mri", 275, [("No Contrast", 275), ("With & Without", 485)], ["MRI scan", "Radiologist read"]),
            svc("Knee MRI", "Knee MRI", "knee-mri", 265, [], ["MRI scan", "Radiologist read"]),
            svc("CT Scan", "CT Scan", "ct-scan", 175, [("No Contrast", 175), ("With Contrast", 295)], ["CT scan", "Radiologist read"]),
            svc("Ultrasound", "Diagnostic Ultrasound", "ultrasound", 135, [], ["Ultrasound", "Radiologist read"]),
            svc("Mammogram", "3D Screening Mammogram", "mammogram", 150, [], ["3D scan", "Radiologist read"])
        ]
    },
    {
        "id": "green-imaging-houston", "name": "Green Imaging",
        "city": "Houston", "state": "TX", "city_state": "Houston, TX (TX & LA Sites)",
        "coords": [29.7604, -95.3698], "address": "Houston, Austin, Dallas & Baton Rouge Sites",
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
    },
    {
        "id": "jason-health-direct-labs", "name": "Jason Health (Quest Cash Labs)",
        "city": "Baton Rouge", "state": "LA", "city_state": "Baton Rouge, LA (2,000+ Quest Sites)",
        "coords": [30.4515, -91.1871], "address": "Quest Diagnostics Locations Nationwide",
        "tier": "cash_clinic", "source_name": "Jason Health",
        "source_url": "https://jasonhealth.com", "verified": TODAY,
        "notes": "Order online without a doctor visit; drawn at any Quest Diagnostics.",
        "services": [
            svc("CMP", "Comprehensive Metabolic Panel", "cmp", 23, [], ["Doctor order", "Quest draw"]),
            svc("Lipid panel", "Cholesterol / Lipid Panel", "lipid-panel", 25, [], ["Doctor order", "Quest draw"]),
            svc("Urinalysis", "Complete Urinalysis", "urinalysis", 25, [], ["Doctor order", "Quest lab"])
        ]
    }
]

with open("seed_providers.json", "w", encoding="utf-8") as f:
    json.dump({"meta": {"schema_version": 1, "generated_at": TODAY}, "clinics": CLINICS}, f, indent=2)
print(f"Generated seed_providers.json with {len(CLINICS)} clinics.")
