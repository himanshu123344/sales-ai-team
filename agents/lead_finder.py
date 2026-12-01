"""Free lead finder: OpenStreetMap (Nominatim + Overpass) for businesses, then scrape their site for an email."""
import re, time, requests
from urllib.parse import urlparse, urljoin, unquote
from bs4 import BeautifulSoup
from agents.filters import BLOCKED

UA = {"User-Agent": "SalesAITeam/1.0 (personal lead research)"}

NICHES = {
    "spa": ['["shop"="beauty"]', '["leisure"="spa"]', '["amenity"="spa"]', '["beauty"="spa"]'],
    "med spa": ['["shop"="beauty"]', '["healthcare"="aesthetic"]', '["beauty"="spa"]'],
    "salon": ['["shop"="hairdresser"]', '["shop"="beauty"]'],
    "dentist": ['["amenity"="dentist"]'],
    "real estate": ['["office"="estate_agent"]'],
    "restaurant": ['["amenity"="restaurant"]'],
    "cafe": ['["amenity"="cafe"]'],
    "gym": ['["leisure"="fitness_centre"]'],
    "lawyer": ['["office"="lawyer"]'],
    "logistics": ['["office"="logistics"]', '["industry"="logistics"]'],
    "hotel": ['["tourism"="hotel"]'],
    "clinic": ['["amenity"="clinic"]', '["amenity"="doctors"]'],
    "car repair": ['["shop"="car_repair"]'],
}
BAD_EMAIL_PARTS = ["noreply", "no-reply", "donotreply", "do-not-reply", "support@", "example.", "sentry", "wixpress",
                   "godaddy", "yourdomain", "email@", "name@", "user@", "privacy@", "abuse@", "unsubscribe"]
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9\-]+(?:\.[a-zA-Z0-9\-]+)*\.[a-zA-Z]{2,}")
GENERIC_WORDS = {"spa", "nails", "nail", "salon", "studio", "beauty", "massage", "clinic", "the", "and", "dental",
                 "dentistry", "med", "medical", "wellness", "body", "hair", "skin", "care", "center", "centre", "las", "vegas"}


def _bbox(city):
    r = requests.get("https://nominatim.openstreetmap.org/search",
                     params={"q": city, "format": "json", "limit": 1}, headers=UA, timeout=30).json()
    if not r:
        raise ValueError(f"City nahi mili: {city}")
    s, n, w, e = map(float, r[0]["boundingbox"])
    return s, w, n, e


def _overpass(q):
    servers = ("https://overpass-api.de/api/interpreter",
               "https://overpass.private.coffee/api/interpreter",
               "https://overpass.kumi.systems/api/interpreter")
    errors = []
    for attempt in range(2):
        for url in servers:
            try:
                r = requests.post(url, data={"data": q}, headers=UA, timeout=60)
                if r.status_code != 200:
                    errors.append(f"{url.split('/')[2]}: HTTP {r.status_code}")
                    continue
                return r.json()
            except Exception as ex:
                errors.append(f"{url.split('/')[2]}: {type(ex).__name__}")
        time.sleep(8)
    raise RuntimeError("Overpass servers ne jawab nahi diya. Details: " + " | ".join(errors[-3:]))


def _filters(niche):
    return NICHES.get(niche.lower().strip()) or [f'["name"~"{niche}",i]']


def find_businesses(niche, city, limit=50):
    s, w, n, e = _bbox(city)
    parts = "".join(f'nwr{f}["website"]({s},{w},{n},{e});' for f in _filters(niche))
    data = _overpass(f"[out:json][timeout:40];({parts});out tags center 200;")
    out, seen = [], set()
    for el in data.get("elements", []):
        t = el.get("tags", {})
        site = t.get("website") or t.get("contact:website") or t.get("url")
        name = t.get("name")
        if not site or not name:
            continue
        dom = urlparse(site if site.startswith("http") else "https://" + site).netloc.replace("www.", "")
        if dom in seen:
            continue
        seen.add(dom)
        out.append({"business": name, "website": site, "email": t.get("email") or t.get("contact:email") or "",
                    "niche": niche, "city": city})
        if len(out) >= limit:
            break
    return out


def find_no_website(niche, city, limit=30):
    """Businesses listed on the map with NO website tag. Returns name, phone, email (if tagged)."""
    s, w, n, e = _bbox(city)
    parts = "".join(f'nwr{f}["name"][!"website"][!"contact:website"][!"url"]({s},{w},{n},{e});' for f in _filters(niche))
    data = _overpass(f"[out:json][timeout:40];({parts});out tags center 200;")
    out, seen = [], set()
    for el in data.get("elements", []):
        t = el.get("tags", {})
        name = t.get("name")
        phone = t.get("phone") or t.get("contact:phone") or ""
        email = t.get("email") or t.get("contact:email") or ""
        if not name or name.lower() in seen or not (phone or email):
            continue
        seen.add(name.lower())
        out.append({"business": name, "email": email, "phone": phone, "niche": niche, "city": city})
        if len(out) >= limit:
            break
    return out


def has_website(name, city):
    """Quick DuckDuckGo check. True = site seems to exist, False = none found, None = could not verify."""
    tokens = [t for t in re.findall(r"[a-z0-9]+", name.lower()) if len(t) > 3 and t not in GENERIC_WORDS]
    if not tokens:
        return None
    try:
        r = requests.get("https://html.duckduckgo.com/html/", params={"q": f"{name} {city}"}, headers=UA, timeout=15)
        if r.status_code != 200:
            return None
        links = [a.get("href", "") for a in BeautifulSoup(r.text, "html.parser").select("a.result__a")]
        if not links:
            return None
        for l in links[:8]:
            m = re.search(r"uddg=([^&]+)", l)
            u = unquote(m.group(1)) if m else l
            host = urlparse(u).netloc.lower().replace("www.", "")
            label = host.split(".")[-2] if "." in host else host
            if label in BLOCKED:
                continue
            if any(t in host.replace("-", "") for t in tokens):
                return True
        return False
    except Exception:
        return None


def _clean(emails, domain):
    good = []
    for m in emails:
        m = m.lower().strip(".")
        if any(b in m for b in BAD_EMAIL_PARTS) or m.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")):
            continue
        good.append(m)
    good.sort(key=lambda m: (domain not in m, m.split("@")[0] in ("info", "contact", "hello", "admin", "office")))
    return good


def find_email(website):
    if not website.startswith("http"):
        website = "https://" + website
    domain = urlparse(website).netloc.replace("www.", "")
    found = []
    for path in ("", "/contact", "/contact-us", "/about", "/about-us"):
        try:
            r = requests.get(urljoin(website, path), headers=UA, timeout=10)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.select('a[href^="mailto:"]'):
                found.append(a["href"][7:].split("?")[0])
            found += EMAIL_RE.findall(soup.get_text(" "))
            if _clean(found, domain):
                break
        except Exception:
            continue
    c = _clean(found, domain)
    return c[0] if c else ""


def run(niche, city, limit=30, progress=lambda m: None):
    biz = find_businesses(niche, city, limit)
    progress(f"{len(biz)} businesses (website ke saath) mili, ab emails dhoondh rahe hain...")
    for i, b in enumerate(biz):
        if not b["email"]:
            b["email"] = find_email(b["website"])
        progress(f"{i+1}/{len(biz)}: {b['business']} -> {b['email'] or 'email nahi mili'}")
        time.sleep(0.5)
    return biz
