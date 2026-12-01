import re
from urllib.parse import urlparse, parse_qs, unquote

BLOCKED = {"yelp", "facebook", "instagram", "google", "tripadvisor", "groupon", "linkedin", "youtube",
           "booksy", "vagaro", "fresha", "mindbodyonline", "tiktok", "twitter", "x", "wikipedia"}
CHAINS = {"ulta", "sephora", "sallybeauty", "supercuts", "greatclips", "sportclips", "massageenvy", "hydrafacial",
          "elementsmassage", "handandstone", "europeanwax", "anytimefitness", "planetfitness", "orangetheory",
          "remax", "kw", "coldwellbanker", "century21", "compass", "marriott", "hilton", "hyatt", "mcdonalds",
          "starbucks", "subway", "walmart", "target", "cvs", "walgreens", "lifetime", "equinox", "regis",
          "drybar", "sephora", "bluemercury", "heyday", "restorationhardware", "smilebrands", "aspendental"}
EMAIL_OK = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")


def clean_website(url: str) -> str:
    """Unwrap Yelp redirect links and reduce to the site's homepage."""
    url = url.strip()
    if "biz_redir" in url:
        q = parse_qs(urlparse(url).query)
        if q.get("url"):
            url = unquote(q["url"][0])
    if not url.startswith("http"):
        url = "https://" + url
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def _label(url):
    host = urlparse(url).netloc.lower().replace("www.", "")
    parts = host.split(".")
    return parts[-2] if len(parts) >= 2 else host


def good_lead(lead: dict):
    site = clean_website(lead.get("website", ""))
    label = _label(site)
    if label in BLOCKED:
        return False, "directory/social link, asli website nahi"
    if label in CHAINS:
        return False, "badi chain hai"
    em = (lead.get("email") or "").strip()
    if not EMAIL_OK.match(em):
        return False, "email nahi mili"
    return True, ""
