import asyncio
import json
import os
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from google import genai
from pydantic import BaseModel
from harvesters import TODAY, slugify, harvest_all_directories

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
BATCH_SIZE = 15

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

class ClinicExtraction(BaseModel):
    clinic_notes: str
    services: list[ServiceItem]

async def find_pricing_page(page, base_url: str) -> str:
    await page.goto(base_url, wait_until="domcontentloaded", timeout=15000)
    soup = BeautifulSoup(await page.content(), "html.parser")
    keywords = ["pricing", "prices", "fees", "membership", "cash-pay", "self-pay", "rates", "services"]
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
                print(f"Checking {clinic['name']} ({clinic['source_url']})...")
                pricing_url = await find_pricing_page(page, clinic["source_url"])
                if pricing_url != clinic["source_url"]:
                    await page.goto(pricing_url, wait_until="domcontentloaded", timeout=15000)
                await page.wait_for_timeout(1500)
                body_text = await page.inner_text("body")
                prompt = (
                    "Extract all published cash-pay medical services, surgical bundles, lab/imaging rates, "
                    "or direct primary care monthly membership fees from this webpage. "
                    "price must be a pure number in USD. slug must be lowercase-hyphenated. "
                    "Include sub-options in variants and included items in inclusions. "
                    "Summarize clinic-wide billing rules in clinic_notes. "
                    "If no concrete dollar prices appear, return an empty services list.\n"
                    f"Clinic: {clinic['name']} ({clinic['city_state']})\n"
                    f"Webpage Text:\n{body_text[:20000]}"
                )
                resp = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=prompt,
                    config={
                        "response_mime_type": "application/json",
                        "response_schema": ClinicExtraction,
                    },
                )
                parsed = json.loads(resp.text)
                clinic["source_url"] = pricing_url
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
                print(f"Processed {clinic['name']}: {len(formatted_services)} priced services found.")
            except Exception as e:
                print(f"Skipped {clinic['name']}: {e}")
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
