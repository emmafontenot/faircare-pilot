import re
from datetime import date
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

TODAY = date.today().isoformat()

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

async def harvest_all_directories() -> list[dict]:
    clinics = []
    seen_urls = set()
    skip_domains = [
        "fmma.org", "facebook.com", "twitter.com", "x.com",
        "linkedin.com", "instagram.com", "youtube.com", "google.com",
        "apple.com", "dpcfrontier.com", "vimeo.com"
    ]

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = await context.new_page()

        # 1. Harvest FMMA ShopHealth after full JS render
        try:
            fmma_url = "https://fmma.org" + "/shophealth/"
            await page.goto(fmma_url, wait_until="networkidle", timeout=30000)
            await page.wait_for_timeout(3000)
            soup = BeautifulSoup(await page.content(), "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                text = a.get_text(" ", strip=True)
                if href.startswith("http") and len(text) > 3:
                    if not any(d in href.lower() for d in skip_domains) and href not in seen_urls:
                        seen_urls.add(href)
                        clinics.append({
                            "id": slugify(text),
                            "name": text,
                            "city": "",
                            "state": "",
                            "city_state": "",
                            "coords": None,
                            "address": "",
                            "tier": "cash_clinic",
                            "source_name": "FMMA ShopHealth directory",
                            "source_url": href,
                            "verified": TODAY,
                            "notes": "",
                            "services": []
                        })
            print(f"Harvested {len(clinics)} provider websites from FMMA ShopHealth.")
        except Exception as e:
            print(f"FMMA harvest note: {e}")

        # 2. Harvest DPC Frontier Mapper network/JSON payload
        dpc_count_before = len(clinics)
        try:
            dpc_url = "https://dpcfrontier.com"
            captured_practices = []

            async def handle_response(response):
                if "json" in response.headers.get("content-type", ""):
                    try:
                        data = await response.json()
                        items = data if isinstance(data, list) else data.get("practices", data.get("features", []))
                        if isinstance(items, list) and len(items) > 10:
                            captured_practices.extend(items)
                    except Exception:
                        pass

            page.on("response", handle_response)
            await page.goto(dpc_url, wait_until="networkidle", timeout=30000)
            await page.wait_for_timeout(4000)

            for item in captured_practices:
                props = item.get("properties", item) if isinstance(item, dict) else {}
                geom = item.get("geometry", {}) if isinstance(item, dict) else {}
                coords_raw = geom.get("coordinates", [])
                lat = props.get("lat") or props.get("latitude") or (coords_raw[1] if len(coords_raw) >= 2 else None)
                lng = props.get("lng") or props.get("longitude") or (coords_raw[0] if len(coords_raw) >= 2 else None)
                name = props.get("name") or props.get("practice_name")
                website = props.get("website") or props.get("url")
                city = props.get("city", "")
                state = props.get("state", "")
                address = props.get("address") or f"{props.get('street', '')}, {city}, {state} {props.get('zip', '')}".strip(", ")

                if name and website and website.startswith("http") and website not in seen_urls:
                    seen_urls.add(website)
                    clinics.append({
                        "id": slugify(f"{name}-{city}-{state}"),
                        "name": name.strip(),
                        "city": city.strip(),
                        "state": state.strip(),
                        "city_state": f"{city.strip()}, {state.strip()}".strip(", "),
                        "coords": [float(lat), float(lng)] if lat and lng else None,
                        "address": address,
                        "tier": "cash_clinic",
                        "source_name": "DPC Frontier Mapper directory",
                        "source_url": website.strip(),
                        "verified": TODAY,
                        "notes": "",
                        "services": []
                    })
            print(f"Harvested {len(clinics) - dpc_count_before} clinics from DPC Frontier Mapper.")
        except Exception as e:
            print(f"DPC Frontier harvest note: {e}")

        await browser.close()
    return clinics
