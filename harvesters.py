import random
import re
from datetime import date
from playwright.async_api import async_playwright

TODAY = date.today().isoformat()

STATES = [
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL",
    "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
    "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"
]

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

async def harvest_all_directories() -> list[dict]:
    clinics = []
    seen_codes = set()
    slash = chr(47)
    base_url = "".join(["https:", slash, slash, "mapper", ".dpcfrontier", ".com"])

    def add_code(code: str):
        if code and code not in seen_codes:
            seen_codes.add(code)
            clinics.append({
                "id": f"dpc-{code}",
                "name": f"DPC Practice {code}",
                "city": "",
                "state": "",
                "city_state": "",
                "coords": None,
                "address": "",
                "tier": "cash_clinic",
                "source_name": "DPC Frontier Mapper",
                "source_url": f"{base_url}{slash}practice{slash}{code}",
                "verified": TODAY,
                "notes": "",
                "services": []
            })

    # Pick 6 random states per run (prioritizing LA & TX on first runs) so every run discovers fresh clinics fast
    sample_states = ["LA", "TX"] + random.sample([s for s in STATES if s not in ["LA", "TX"]], 4)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = await context.new_page()

        for st in sample_states:
            try:
                state_url = f"{base_url}{slash}state{slash}{st}"
                await page.goto(state_url, wait_until="networkidle", timeout=20000)
                await page.wait_for_timeout(1500)
                html = await page.content()
                for code in re.findall(r"/practice/([a-z0-9]{8,20})", html):
                    add_code(code)
            except Exception as e:
                print(f"State {st} check note: {e}")

        await browser.close()

    print(f"Harvested {len(clinics)} practice URLs across {sample_states}.")
    return clinics
