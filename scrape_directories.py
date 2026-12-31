import asyncio
import json
import os
import time
from playwright.async_api import async_playwright
from google import genai
from pydantic import BaseModel
from harvesters import TODAY, slugify, harvest_all_directories

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
BATCH_SIZE = 40

class PriceVariant(BaseModel):
    label: str
    price: float

class ServiceItem(BaseModel):
    procedure: str
    service_name: str
    slug: str
    price: float
    variants: list[PriceVariant]
    inclusions: list[str]
    notes: str

class ClinicProfileExtraction(BaseModel):
    clinic_name: str
    address: str
    city: str
    state: str
    clinic_website: str
    clinic_notes: str
    services: list[ServiceItem]

def call_gemini_with_retry(prompt: str):
    for attempt in range(3):
        try:
            return client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": ClinicProfileExtraction,
                },
            )
        except Exception as e:
            if "503" in str(e) and attempt < 2:
                time.sleep(5)
                continue
            raise e

async def extract_clinic_prices(clinics_batch: list[dict]) -> list[dict]:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        page = await context.new_page()

        for clinic in clinics_batch:
            try:
                print(f"Reading {clinic['source_url']}...")
                await page.goto(clinic["source_url"], wait_until="domcontentloaded", timeout=20000)
                await page.wait_for_timeout(1500)
                body_text = await page.inner_text("body")

                prompt = (
                    "Extract the clinic's exact name, street address, city, two-letter state code, clinic website URL, "
                    "and all published cash-pay prices (monthly membership tiers, enrollment fees, per-visit fees, labs, imaging, or procedures) from this listing. "
                    "price must be a pure number in USD. slug must be lowercase-hyphenated. "
                    "Put age/tier sub-options in variants and included benefits in inclusions. "
                    "If no concrete dollar prices are listed, return an empty services list.\n"
                    f"Listing Text:\n{body_text[:15000]}"
                )

                resp = call_gemini_with_retry(prompt)
                parsed = json.loads(resp.text)

                if parsed.get("clinic_name"):
                    clinic["name"] = parsed["clinic_name"].strip()
                if parsed.get("address"):
                    clinic["address"] = parsed["address"].strip()
                if parsed.get("city"):
                    clinic["city"] = parsed["city"].strip()
                if parsed.get("state"):
                    clinic["state"] = parsed["state"].strip()
                if clinic["city"] and clinic["state"]:
                    clinic["city_state"] = f"{clinic['city']}, {clinic['state']}"
                if parsed.get("clinic_website") and parsed["clinic_website"].startswith("http"):
                    clinic["source_url"] = parsed["clinic_website"].strip()
                clinic["notes"] = parsed.get("clinic_notes", "")

                formatted_services = []
                for svc in parsed.get("services", []):
                    if svc.get("price", 0) > 0:
                        formatted_services.append({
                            "procedure": svc["procedure"],
                            "service_name": svc["service_name"],
                            "slug": slugify(svc["slug"] or svc["procedure"]),
                            "price": svc["price"],
                            "variants": svc.get("variants", []),
                            "inclusions": svc.get("inclusions", []),
                            "notes": svc.get("notes", ""),
                            "tier": "cash_clinic",
                            "er_benchmark": None,
                            "verified": TODAY
                        })
                clinic["services"] = formatted_services
                print(f"Processed {clinic['name']} ({clinic['city_state']}): {len(formatted_services)} priced services found.")
            except Exception as e:
                print(f"Skipped {clinic['id']}: {e}")

        await browser.close()
    return clinics_batch

async def main():
    output_file = "discovered_clinics.json"
    existing_clinics = []
    seen_ids = set()

    if os.path.exists(output_file):
        with open(output_file, "r", encoding="utf-8") as f:
            existing_data = json.load(f)
            existing_clinics = existing_data.get("clinics", [])
            seen_ids = {c["id"] for c in existing_clinics}

    all_candidates = await harvest_all_directories()
    new_candidates = []
    for c in all_candidates:
        if c["id"] not in seen_ids:
            seen_ids.add(c["id"])
            new_candidates.append(c)

    print(f"Total new unscraped clinics queued: {len(new_candidates)}. Scraping batch of {BATCH_SIZE}...")
    batch = new_candidates[:BATCH_SIZE]
    scraped_batch = await extract_clinic_prices(batch)

    priced_new = [c for c in scraped_batch if c.get("services")]
    combined_clinics = existing_clinics + priced_new

    final_payload = {
        "meta": {"schema_version": 1, "generated_at": TODAY},
        "clinics": combined_clinics
    }

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(final_payload, f, indent=2)
    print(f"Saved {len(combined_clinics)} total priced clinics to {output_file}.")

if __name__ == "__main__":
    asyncio.run(main())
