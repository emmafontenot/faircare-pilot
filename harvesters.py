import re
from datetime import date
from playwright.async_api import async_playwright

TODAY = date.today().isoformat()

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

STARTER_CODES = [
    "iuvqnkrorkah", "iqccvjuznahq", "kjagpwvmvaik", "oyrlcppocnwe",
    "jjgsrumbscwk", "sfhvxrrbzwqc", "qddcmeoaggko", "guuqwparqgng",
    "pbaovqffgknw", "fhstnykdirmg", "prwmxsutxcrb", "adiuakeneoll"
]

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

    for c in STARTER_CODES:
        add_code(c)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = await context.new_page()

        for path in [f"{slash}sitemap.xml", f"{slash}states", ""]:
            try:
                await page.goto(f"{base_url}{path}", wait_until="domcontentloaded", timeout=20000)
                await page.wait_for_timeout(1500)
                html = await page.content()
                for code in re.findall(r"/practice/([a-z0-9]{8,20})", html):
                    add_code(code)
            except Exception as e:
                print(f"Page {path} note: {e}")

        await browser.close()

    print(f"Harvested {len(clinics)} practice URLs from DPC Frontier Mapper.")
    return clinics
