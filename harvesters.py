import re
from datetime import date
import requests

TODAY = date.today().isoformat()

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

async def harvest_all_directories() -> list[dict]:
    clinics = []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; FairCareDataBot/1.0)"}
    slash = chr(47)
    sitemap_url = f"https:{slash}{slash}mapper.dpcfrontier.com{slash}sitemap.xml"
    try:
        res = requests.get(sitemap_url, headers=headers, timeout=25)
        if res.status_code == 200:
            practice_urls = re.findall(r"https://mapper\.dpcfrontier\.com/practice/[a-z0-9]+", res.text)
            practice_urls = list(dict.fromkeys(practice_urls))
            print(f"Found {len(practice_urls)} practice pages in DPC Frontier sitemap.")
            for purl in practice_urls:
                code = purl.rsplit("/", 1)[-1]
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
                    "source_url": purl,
                    "verified": TODAY,
                    "notes": "",
                    "services": []
                })
    except Exception as e:
        print(f"Sitemap fetch error: {e}")
    return clinics
