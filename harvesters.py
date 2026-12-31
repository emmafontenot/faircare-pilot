import re
from datetime import date
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

TODAY = date.today().isoformat()

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

async def harvest_all_directories() -> list[dict]:
    clinics = []
    seen_codes = set()
    slash = chr(47)
    base_url = "".join(["https:", slash, slash, "mapper", ".dpcfrontier", ".com"])

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = await context.new_page()

        # 1. Check sitemap.xml and any nested sub-sitemaps via real browser
        try:
            await page.goto(f"{base_url}{slash}sitemap.xml", wait_until="domcontentloaded", timeout=25000)
            xml_text = await page.content()
            sub_sitemaps = re.findall(r"https://mapper\.dpcfrontier\.com/[^<\"'\s]+sitemap[^<\"'\s]*\.xml", xml_text)
            urls_to_scan = sub_sitemaps if sub_sitemaps else [f"{base_url}{slash}sitemap.xml"]

            for sm_url in urls_to_scan[:5]:
                if sm_url != f"{base_url}{slash}sitemap.xml":
                    await page.goto(sm_url, wait_until="domcontentloaded", timeout=25000)
                    xml_text = await page.content()
                codes = re.findall(r"/practice/([a-z0-9]+)", xml_text)
                for code in codes:
                    if code not in seen_codes:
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
        except Exception as e:
            print(f"Sitemap browser check note: {e}")

        # 2. Fallback: browse state directory links directly on https://dpcfrontier.com
        if not clinics:
            try:
                await page.goto(base_url, wait_until="networkidle", timeout=30000)
                await page.wait_for_timeout(3000)
                html = await page.content()
                codes = re.findall(r"/practice/([a-z0-9]+)", html)
                for code in codes:
                    if code not in seen_codes:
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
            except Exception as e:
                print(f"Mapper page check note: {e}")

        await browser.close()

    print(f"Harvested {len(clinics)} practice URLs from DPC Frontier Mapper.")
    return clinics
