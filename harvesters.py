import re
from datetime import date
import requests
from bs4 import BeautifulSoup

TODAY = date.today().isoformat()

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

def harvest_dpc_frontier() -> list[dict]:
    clinics = []
    base = "https://dpcfrontier.com"
    urls = [base + "/api/practices", base + "/data/practices.json"]
    headers = {"User-Agent": "Mozilla/5.0 (compatible; FairCareDataBot/1.0)"}
    for url in urls:
        try:
            res = requests.get(url, headers=headers, timeout=20)
            if res.status_code == 200:
                data = res.json()
                items = data if isinstance(data, list) else data.get("practices", data.get("features", []))
                for item in items:
                    props = item.get("properties", item)
                    geom = item.get("geometry", {})
                    coords_raw = geom.get("coordinates", [])
                    lat = props.get("lat") or props.get("latitude") or (coords_raw[1] if len(coords_raw) >= 2 else None)
                    lng = props.get("lng") or props.get("longitude") or (coords_raw[0] if len(coords_raw) >= 2 else None)
                    name = props.get("name") or props.get("practice_name")
                    website = props.get("website") or props.get("url")
                    city = props.get("city", "")
                    state = props.get("state", "")
                    address = props.get("address") or f"{props.get('street', '')}, {city}, {state} {props.get('zip', '')}".strip(", ")
                    if name and website and website.startswith("http"):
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
                if clinics:
                    print(f"Harvested {len(clinics)} clinics from DPC Frontier.")
                    return clinics
        except Exception as e:
            print(f"DPC Frontier endpoint {url} note: {e}")
    return clinics

def harvest_fmma_shophealth() -> list[dict]:
    clinics = []
    url = "https://fmma.org" + "/shophealth/"
    headers = {"User-Agent": "Mozilla/5.0 (compatible; FairCareDataBot/1.0)"}
    try:
        res = requests.get(url, headers=headers, timeout=20)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                text = a.get_text(" ", strip=True)
                if href.startswith("http") and "fmma.org" not in href and len(text) > 3:
                    if not any(s in href.lower() for s in ["facebook.com", "twitter.com", "x.com", "linkedin.com", "instagram.com", "youtube.com"]):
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
            print(f"Harvested {len(clinics)} external provider links from FMMA ShopHealth.")
    except Exception as e:
        print(f"FMMA harvest error: {e}")
    return clinics
