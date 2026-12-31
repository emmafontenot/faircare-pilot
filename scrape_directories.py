import asyncio
import json
import os
import random
import time
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from google import genai
from pydantic import BaseModel
from harvesters import TODAY, slugify, harvest_all_directories

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
BATCH_SIZE = 25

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

async def find_pricing_subpage(page, base_url: str) -> str:
    soup = BeautifulSoup(await page.content(), "html.parser")
    keywords = ["pricing", "prices", "cash-pay", "self-pay", "rates", "fees", "membership", "cost", "transparent"]
    for a in soup.find_all("a", href=True):
        href = a["href"].lower()
        label = a.get_text().lower()
        if any(kw in href or kw in label for kw in keywords):
            full_url = urljoin(base_url, a["href"])
            if full_url.startswith("http"):
                return full_url
    return base_url

async def extract_clinic_prices(clinics_batch: list[dict]) -> list[dict]:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        page = await context.new_page()

        for clinic in clinics_batch:
            try:
                target_url = clinic["source_url"]
                await page.goto(target_url, wait_until="domcontentloaded", timeout=18000)
                await page.wait_for_timeout(1500)

                if "dpcfrontier" not in target_url:
                    sub_url = await find_pricing_subpage(page, target_url)
                    if sub_url != target_url:
                        await page.goto(sub_url, wait_until="domcontentloaded", timeout=18000)
                        await page.wait_for_timeout(1500)
                        clinic["source_url"] = sub_url

                page_text = await page.inner_text("body")

                prompt = (
                    "Extract the clinic's exact name, street address, city, two-letter state code, clinic website URL, "
                    "and all published cash-pay prices from this page. "
                    "CRITICAL STANDARDIZATION RULES:\n"
                    "1. Map lumbar/spine MRI to procedure='Lower-back MRI' (slug='lower-back-mri').\n"
                    "2. Map brain/head MRI to procedure='Brain MRI' (slug='brain-mri').\n"
                    "3. Map knee/joint MRI to procedure='Knee MRI' (slug='knee-mri').\n"
                    "4. Map CT scans to procedure='CT Scan' (slug='ct-scan').\n"
                    "5. Map ultrasounds to procedure='Ultrasound' (slug='ultrasound').\n"
                    "6. Map mammograms to procedure='Mammogram' (slug='mammogram').\n"
                    "7. Map X-rays to procedure='X-Ray' (slug='x-ray').\n"
                    "8. Map Direct Primary Care monthly/annual memberships to procedure='Direct Primary Care Membership' (slug='direct-primary-care-membership').\n"
                    "9. DO NOT output standalone 'Enrollment Fee', 'Registration Fee', 'Fee', or 'Test' as procedures—put enrollment fees inside clinic_notes instead.\n"
                    "10. price must be a pure number in USD. Put contrast/no-contrast or age tiers in variants.\n"
                    "If no concrete dollar prices appear on the page, return an empty services list.\n"
                    f"Clinic Hint: {clinic['name']} ({clinic['city_state']})\n"
                    f"Page Text:\n{page_text[:18000]}"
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
                if parsed.get("clinic_notes"):
                    clinic["notes"] = parsed["clinic_notes"]

                ext_site = parsed.get("clinic_website", "").strip()
                if not parsed.get("services") and ext_site.startswith("http") and "dpcfrontier" not in ext_site:
                    await page.goto(ext_site, wait_until="domcontentloaded", timeout=18000)
                    pricing_url = await find_pricing_subpage(page, ext_site)
                    if pricing_url != ext_site:
                        await page.goto(pricing_url, wait_until="domcontentloaded", timeout=18000)
                    await page.wait_for_timeout(1500)
                    site_text = await page.inner_text("body")
                    resp2 = call_gemini_with_retry(prompt.replace(page_text[:18000], site_text[:18000]))
                    parsed = json.loads(resp2.text)
                    clinic["source_url"] = pricing_url
                    if parsed.get("clinic_notes"):
                        clinic["notes"] = parsed["clinic_notes"]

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

    # Prioritize imaging & FMMA providers first, then shuffle remaining DPC clinics
    priority = [c for c in new_candidates if not c["id"].startswith("dpc-")]
    dpc_rest = [c for c in new_candidates if c["id"].startswith("dpc-")]
    random.shuffle(dpc_rest)
    ordered_queue = priority + dpc_rest

    print(f"Total unscraped providers queued: {len(ordered_queue)}. Scraping batch of {BATCH_SIZE}...")
    batch = ordered_queue[:BATCH_SIZE]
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
