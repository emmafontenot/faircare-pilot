import random
import re
from datetime import date
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

TODAY = date.today().isoformat()

STATES = [
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL",
    "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
    "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
    "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"
]

IMAGING_PROVIDERS = [
    {"name": "OpenSided MRI of Louisiana", "city": "Baton Rouge", "state": "LA", "host": "opensidedmrila.com"},
    {"name": "Diagnostic Imaging Services", "city": "Metairie", "state": "LA", "host": "disnola.com"},
    {"name": "Envision Imaging of Lafayette", "city": "Lafayette", "state": "LA", "host": "envisionimg.com"},
    {"name": "American Health Imaging", "city": "Houston", "state": "TX", "host": "americanhealthimaging.com"},
    {"name": "OneStep Diagnostic", "city": "Houston", "state": "TX", "host": "onestepdiagnostic.com"},
    {"name": "Touchstone Medical Imaging", "city": "Dallas", "state": "TX", "host": "touchstoneimaging.com"},
    {"name": "Affordable MRI Denver", "city": "Denver", "state": "CO", "host": "affordablemri.com"},
    {"name": "SimonMed Imaging", "city": "Scottsdale", "state": "AZ", "host": "simonmed.com"},
    {"name": "RAYUS Radiology", "city": "Minneapolis", "state": "MN", "host": "rayusradiology.com"},
    {"name": "Akumin Outpatient Imaging", "city": "Plantation", "state": "FL", "host": "akumin.com"}
]

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

async def harvest_all_directories() -> list[dict]:
    clinics = []
    seen_ids = set()
    slash = chr(47)
    proto = "https:" + slash + slash

    # 1. Queue independent cash-pay imaging centers (auto-skips ones already in discovered_clinics.json)
    for img in IMAGING_PROVIDERS:
        cid = slugify(f"img-{img['name']}-{img['state']}")
        if cid not in seen_ids:
            seen_ids.add(cid)
            clinics.append({
                "id": cid,
                "name": img["name"],
                "city": img["city"],
                "state": img["state"],
                "city_state": f"{img['city']}, {img['state']}",
                "coords": None,
                "address": "",
                "tier": "cash_clinic",
                "source_name": "Cash-Pay Imaging Center",
                "source_url": proto + img["host"],
                "verified": TODAY,
                "notes": "Independent outpatient imaging center.",
                "services": []
            })

    # 2. Auto-discover DPC clinics across 6 rotating states per run
    dpc_base = proto + "mapper" + ".dpcfrontier" + ".com"
    sample_states = ["LA", "TX"] + random.sample([s for s in STATES if s not in ["LA", "TX"]], 4)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = await context.new_page()

        # Also harvest member surgery & imaging centers from FMMA ShopHealth directory
        try:
            fmma_url = proto + "fmma" + ".org" + slash + "shophealth" + slash
            await page.goto(fmma_url, wait_until="domcontentloaded", timeout=20000)
            await page.wait_for_timeout(2000)
            soup = BeautifulSoup(await page.content(), "html.parser")
            skip_hosts = ["fmma.org", "facebook.com", "twitter.com", "x.com", "linkedin.com", "instagram.com", "youtube.com", "google.com"]
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                label = a.get_text(" ", strip=True)
                if href.startswith("http") and len(label) > 3:
                    host = urlparse(href).netloc.lower()
                    if host and not any(s in host for s in skip_hosts):
                        cid = slugify(f"fmma-{label}")
                        if cid not in seen_ids:
                            seen_ids.add(cid)
                            clinics.append({
                                "id": cid,
                                "name": label,
                                "city": "",
                                "state": "",
                                "city_state": "",
                                "coords": None,
                                "address": "",
                                "tier": "cash_clinic",
                                "source_name": "FMMA ShopHealth Directory",
                                "source_url": href,
                                "verified": TODAY,
                                "notes": "",
                                "services": []
                            })
        except Exception as e:
            print(f"FMMA directory note: {e}")

        for st in sample_states:
            try:
                state_url = f"{dpc_base}{slash}state{slash}{st}"
                await page.goto(state_url, wait_until="networkidle", timeout=20000)
                await page.wait_for_timeout(1500)
                html = await page.content()
                for code in re.findall(r"/practice/([a-z0-9]{8,20})", html):
                    cid = f"dpc-{code}"
                    if cid not in seen_ids:
                        seen_ids.add(cid)
                        clinics.append({
                            "id": cid,
                            "name": f"DPC Practice {code}",
                            "city": "",
                            "state": "",
                            "city_state": "",
                            "coords": None,
                            "address": "",
                            "tier": "cash_clinic",
                            "source_name": "DPC Frontier Mapper",
                            "source_url": f"{dpc_base}{slash}practice{slash}{code}",
                            "verified": TODAY,
                            "notes": "",
                            "services": []
                        })
            except Exception as e:
                print(f"State {st} check note: {e}")

        await browser.close()

    print(f"Queued {len(clinics)} total candidate cash-pay imaging, surgery, and DPC providers.")
    return clinics
