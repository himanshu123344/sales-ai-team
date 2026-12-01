import os, re, requests
from datetime import date
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

UA = {"User-Agent": "Mozilla/5.0 (compatible; SiteCheck/1.0)"}
FREE_BUILDERS = ("weebly.com", "wixsite.com", "business.site", "godaddysites.com", "webflow.io",
                 "wordpress.com", "blogspot.com", "mystrikingly.com", "squarespace.com")
SOCIAL = ("facebook.", "instagram.", "twitter.", "x.com", "linkedin.", "youtube.", "tiktok.", "pinterest.", "yelp.", "google.")
BOOK_WORDS = ["book now", "book online", "book an appointment", "book appointment", "schedule", "reserve",
              "get a quote", "request a quote", "free consultation", "make an appointment"]


def analyze_html(html: str, url: str):
    """Static checks on the page HTML. Returns list of (severity_weight, text). No network."""
    soup = BeautifulSoup(html, "html.parser")
    f, flags = [], []
    def add(w, t, flag=None):
        f.append((w, t))
        if flag:
            flags.append(flag)
    host = urlparse(url).netloc.lower()
    if not url.startswith("https"):
        add(9, "Site HTTPS par nahi hai, browser 'Not secure' warning dikhata hai", "no_https")
    if any(host.endswith(b) for b in FREE_BUILDERS):
        add(7, f"Site free builder address ({host}) par hai, apna custom domain nahi, isse trust kam hota hai", "free_builder")
    if not soup.find("meta", attrs={"name": "viewport"}):
        add(9, "Mobile viewport setting missing hai, phone par site sahi se fit nahi hoti", "no_mobile")
    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    if not title:
        add(7, "Page title missing hai, Google par naam sahi nahi dikhta")
    elif len(title) > 65:
        add(3, f"Page title {len(title)} characters ka hai, Google use beech mein kaat deta hai")
    elif len(title) < 15:
        add(3, "Page title bahut chhota hai, keywords ka fayda nahi milta")
    md = soup.find("meta", attrs={"name": "description"})
    if not md or not (md.get("content") or "").strip():
        add(6, "Meta description missing hai, Google search result mein koi pitch line nahi dikhti")
    h1 = len(soup.find_all("h1"))
    if h1 == 0:
        add(5, "Page par H1 heading hai hi nahi (SEO ke liye zaroori)")
    elif h1 > 1:
        add(3, f"Page par {h1} H1 headings hain, sirf 1 honi chahiye")
    imgs = soup.find_all("img")
    noalt = [i for i in imgs if not (i.get("alt") or "").strip()]
    if len(noalt) >= 3:
        add(4, f"{len(noalt)} images par alt text nahi hai (SEO aur accessibility dono ke liye kharab)")
    if not soup.select('a[href^="tel:"]'):
        add(5, "Phone number click-to-call nahi hai, mobile visitor ek tap mein call nahi kar sakta")
    text = soup.get_text(" ").lower()
    if not any(w in text for w in BOOK_WORDS):
        add(6, "Homepage par clear Book Now / Get a Quote button nahi dikhta")
    years = re.findall(r"(?:©|&copy;|copyright)\s*(?:20\d\d\s*[-–]\s*)?(20\d\d)", html, re.I)
    if years and int(max(years)) < date.today().year - 1:
        add(4, f"Footer mein copyright {max(years)} likha hai, site purani ya band lagti hai", "old_copyright")
    if not soup.find("link", rel=lambda v: v and "icon" in str(v).lower()):
        add(2, "Favicon (browser tab icon) missing hai")
    if not soup.find("meta", property="og:title"):
        add(3, "Social media share preview (Open Graph) set nahi hai, link share karne par image/title nahi aata")
    if "application/ld+json" not in html:
        add(4, "Local business schema markup nahi hai, Google rich results (rating, hours) nahi milte")
    return f, soup, flags


def _check_links(soup, base, limit=15):
    seen, bad = [], []
    for a in soup.find_all("a", href=True):
        h = a["href"].strip()
        if h.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        u = urljoin(base, h)
        if u.startswith("http") and u not in seen and not any(s in urlparse(u).netloc for s in SOCIAL):
            seen.append(u)
    for u in seen[:limit]:
        try:
            r = requests.get(u, headers=UA, timeout=8, stream=True)
            if r.status_code in (404, 410):
                bad.append(u)
            r.close()
        except Exception:
            continue
    return bad


def _heavy_images(soup, base, limit=6):
    heavy = []
    for i in soup.find_all("img", src=True)[:limit * 2]:
        u = urljoin(base, i["src"])
        if not u.startswith("http") or u.startswith("data:"):
            continue
        try:
            size = int(requests.head(u, headers=UA, timeout=8, allow_redirects=True).headers.get("Content-Length", 0))
            if size > 500_000:
                heavy.append(round(size / 1_000_000, 1))
        except Exception:
            continue
        if len(heavy) >= limit:
            break
    return heavy


def _pagespeed(url):
    key = os.getenv("PAGESPEED_API_KEY", "")
    api = ("https://www.googleapis.com/pagespeedonline/v5/runPagespeed?strategy=mobile"
           "&category=performance&category=seo&category=accessibility&url=" + url + (f"&key={key}" if key else ""))
    d = requests.get(api, timeout=90).json()
    lh = d["lighthouseResult"]
    cats = {k: round(v["score"] * 100) for k, v in lh["categories"].items() if v.get("score") is not None}
    au = lh["audits"]
    return cats, au["largest-contentful-paint"]["displayValue"], au["cumulative-layout-shift"]["displayValue"]


def audit_site(url: str) -> dict:
    if not url.startswith("http"):
        url = "https://" + url
    try:
        r = requests.get(url, timeout=15, headers=UA)
        r.raise_for_status()
    except Exception as e:
        return {"ok": False, "issues": [f"Site open nahi hui: {type(e).__name__}"], "speed": None, "health": 0}
    final = r.url
    found, soup, flags = analyze_html(r.text, final)
    add = lambda w, t: found.append((w, t))

    bad = _check_links(soup, final)
    if bad:
        add(7, f"{len(bad)} broken link mile jo 404 error dete hain (jaise {bad[0]})")
    heavy = _heavy_images(soup, final)
    if heavy:
        add(6, f"{len(heavy)} images 500KB se badi hain (sabse badi {max(heavy)}MB), isse page slow load hota hai")
    root = f"{urlparse(final).scheme}://{urlparse(final).netloc}"
    sm = []
    for p in ("/sitemap.xml", "/sitemap_index.xml", "/wp-sitemap.xml"):
        try:
            sm.append(requests.get(root + p, headers=UA, timeout=8).status_code)
        except Exception:
            sm.append(0)
    if all(s in (404, 410) for s in sm):
        add(3, "Sitemap file nahi mili, Google ko saare pages dhoondhne mein dikkat hoti hai")

    speed = None
    try:
        cats, lcp, cls = _pagespeed(final)
        speed = cats.get("performance")
        if speed is not None and speed < 50:
            add(10, f"Google ke mobile test mein speed score sirf {speed}/100 hai (poor), main content {lcp} mein load hota hai")
            if speed < 40:
                flags.append("very_slow")
        elif speed is not None and speed < 75:
            add(6, f"Mobile speed score {speed}/100 hai (average se neeche), page load {lcp}")
        if cats.get("seo", 100) < 85:
            add(4, f"Google ke SEO test mein score {cats['seo']}/100 hai")
        if cats.get("accessibility", 100) < 80:
            add(3, f"Accessibility score {cats['accessibility']}/100 hai (rang, buttons, labels mein dikkat)")
    except Exception:
        pass

    found.sort(key=lambda x: -x[0])
    health = max(0, 100 - sum(w for w, _ in found))
    return {"ok": True, "issues": [t for _, t in found[:8]], "speed": speed, "health": health,
            "count": len(found), "flags": flags}


def classify(audit: dict) -> str:
    """'redesign' if the site is old/broken at a structural level, else 'fix' (targeted improvements)."""
    flags = set(audit.get("flags", []))
    if audit.get("health", 100) <= 55 or flags & {"no_mobile", "free_builder", "old_copyright", "no_https", "very_slow"}:
        return "redesign"
    return "fix"
