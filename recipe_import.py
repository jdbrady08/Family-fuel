"""Read public Recipe JSON-LD and return a review draft for Family Fuel."""
import http.client
import hashlib
from datetime import date, datetime, timedelta, timezone
import secrets
import time
import ipaddress
import json
import os
import re
import socket
import ssl
import threading
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urljoin, urlsplit, urlunsplit

SITE_ORIGIN = "https://family-fuel.onrender.com"
MAX_PAGE = 3 * 1024 * 1024
REDIRECTS = {301, 302, 303, 307, 308}
INSTAGRAM_HOSTS = {"instagram.com", "www.instagram.com"}
PIN_HOSTS = {"pinterest.com", "www.pinterest.com"}
FETCH_SLOTS = threading.BoundedSemaphore(4)


class ImportErrorForUser(ValueError):
    pass


def public_url(value):
    if not isinstance(value, str) or len(value) > 2048 or re.search(r"[\\\x00-\x20\x7f]", value):
        raise ImportErrorForUser("Enter a public HTTPS Pin or recipe link.")
    url = urlsplit(value)
    if (url.scheme != "https" or not url.hostname or url.port not in (None, 443)
            or url.username is not None or "." not in url.hostname):
        raise ImportErrorForUser("Enter a public HTTPS Pin or recipe link.")
    host = url.hostname.rstrip(".").encode("idna").decode("ascii")
    if not re.fullmatch(r"[a-z0-9.-]+", host):
        raise ImportErrorForUser("Enter a public HTTPS Pin or recipe link.")
    path = url.path or "/"
    query = url.query
    if host in PIN_HOSTS:
        pin = re.match(r"^/pin/(\d+)(?:/|$)", path)
        if pin:
            path, query = f"/pin/{pin.group(1)}/", ""
    if host in INSTAGRAM_HOSTS:
        post = re.fullmatch(r"/(?:(?:[\w.]+)/)?(reel|p|tv)/([\w-]+)/?", path)
        if not post:
            raise ImportErrorForUser("Use a public Instagram Reel or post link.")
        return f"https://www.instagram.com/{post[1]}/{post[2]}/"
    return urlunsplit(("https", host, path, query, ""))


class PublicConnection(http.client.HTTPSConnection):
    def connect(self):
        addresses = socket.getaddrinfo(self.host, 443, type=socket.SOCK_STREAM)
        if not addresses or any(
            not ipaddress.ip_address(entry[4][0]).is_global or ipaddress.ip_address(entry[4][0]).is_multicast
            for entry in addresses
        ):
            raise ImportErrorForUser("The recipe link must point to a public website.")
        last_error = None
        for family, kind, protocol, _, address in addresses[:4]:
            connection = socket.socket(family, kind, protocol)
            try:
                connection.settimeout(5)
                connection.connect(address)
                self.sock = self._context.wrap_socket(connection, server_hostname=self.host)
                return
            except OSError as error:
                connection.close()
                last_error = error
        raise last_error


def fetch_page(value):
    for _ in range(5):
        url = public_url(value)
        parsed = urlsplit(url)
        connection = PublicConnection(parsed.hostname, timeout=5, context=ssl.create_default_context())
        try:
            target = urlunsplit(("", "", parsed.path, parsed.query, ""))
            connection.request("GET", target, headers={
                "User-Agent": "FamilyFuelRecipeImporter/1.0",
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Encoding": "identity",
            })
            response = connection.getresponse()
            if response.status in REDIRECTS and response.getheader("Location"):
                value = urljoin(url, response.getheader("Location"))
                continue
            if response.status != 200:
                raise ImportErrorForUser("This site did not return a public recipe page. Try the original recipe link.")
            if "html" not in (response.getheader("Content-Type") or "").lower():
                raise ImportErrorForUser("The link must open an HTML recipe page.")
            data = response.read(MAX_PAGE + 1)
            if len(data) > MAX_PAGE:
                raise ImportErrorForUser("The recipe page is too large to import.")
            return url, data.decode("utf-8", errors="replace")
        finally:
            connection.close()
    raise ImportErrorForUser("The link redirected too many times. Try the original recipe link.")


class RecipeMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks = []
        self.script = None
        self.source = None
        self.images = []
        self.caption = ""

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.script = []
        if tag == "meta" and attrs.get("property") in {"pinterestapp:source", "og:see_also"}:
            self.source = self.source or attrs.get("content")
        if tag == "meta" and attrs.get("property") == "og:description":
            self.caption = attrs.get("content") or ""
        image_properties = {"og:image", "og:image:url", "og:image:secure_url"}
        if tag == "meta" and attrs.get("property") in image_properties and attrs.get("content"):
            self.images.append(attrs["content"])

    def handle_data(self, data):
        if self.script is not None:
            self.script.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.script is not None:
            self.blocks.append("".join(self.script))
            self.script = None


def find_recipe(node):
    if isinstance(node, dict):
        kind = node.get("@type", [])
        if kind == "Recipe" or isinstance(kind, list) and "Recipe" in kind:
            yield node
        for value in node.values():
            if isinstance(value, (dict, list)):
                yield from find_recipe(value)
    elif isinstance(node, list):
        for value in node:
            yield from find_recipe(value)


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def text(value, limit):
    if not isinstance(value, str):
        return ""
    parser = PlainText()
    parser.feed(value)
    return " ".join("".join(parser.parts).split())[:limit]


def recipe_image(page_url, structured, fallbacks):
    candidates = structured if isinstance(structured, list) else [structured]
    for candidate in [*candidates, *fallbacks]:
        if isinstance(candidate, dict):
            candidate = candidate.get("contentUrl") or candidate.get("url")
        if not isinstance(candidate, str) or not candidate.strip():
            continue
        try:
            image = public_url(urljoin(page_url, candidate.strip()))
            host = urlsplit(image).hostname
            if host.endswith((".localhost", ".local", ".internal")):
                continue
            try:
                ipaddress.ip_address(host)
            except ValueError:
                return image
        except (ValueError, UnicodeError):
            continue
    return ""


class RecipeMicrodata(HTMLParser):
    """Extract recipe fields scoped to a Schema.org Recipe element."""

    void_tags = set("area base br col embed hr img input link meta param source track wbr".split())
    fields = {"name", "recipeIngredient", "recipeYield", "image", "totalTime", "prepTime", "cookTime"}

    def __init__(self):
        super().__init__()
        self.stack = []
        self.recipes = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        recipe = self.stack[-1][1] if self.stack else None
        if "itemscope" in attrs:
            types = (attrs.get("itemtype") or "").split()
            if any(value in {"http://schema.org/Recipe", "https://schema.org/Recipe"} for value in types):
                recipe = {"recipeIngredient": []}
                self.recipes.append(recipe)
            else:
                recipe = None
        props = self.fields.intersection((attrs.get("itemprop") or "").split()) if recipe is not None else set()
        value = None
        if tag in {"meta", "data", "meter", "time", "a", "link", "img", "source"}:
            attr = {"meta": "content", "data": "value", "meter": "value", "time": "datetime",
                    "a": "href", "link": "href", "img": "src", "source": "src"}[tag]
            value = attrs.get(attr)
        if value is not None:
            self.assign(recipe, props, value)
            props = set()
        if tag not in self.void_tags:
            self.stack.append((tag, recipe, props, []))

    def handle_startendtag(self, tag, attributes):
        self.handle_starttag(tag, attributes)
        if tag not in self.void_tags:
            self.handle_endtag(tag)

    def handle_data(self, data):
        for _, _, props, chunks in self.stack:
            if props:
                chunks.append(data)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                for _, recipe, props, chunks in reversed(self.stack[index:]):
                    if props:
                        self.assign(recipe, props, "".join(chunks))
                del self.stack[index:]
                return

    @staticmethod
    def assign(recipe, props, value):
        for prop in props:
            if prop == "recipeIngredient":
                recipe[prop].append(value)
            elif prop not in recipe:
                recipe[prop] = value


def structured_recipes(page, html):
    for block in page.blocks:
        try:
            yield from list(find_recipe(json.loads(block)))
        except (ValueError, RecursionError):
            continue
    microdata = RecipeMicrodata()
    microdata.feed(html)
    yield from microdata.recipes


def recipe_time(recipe):
    total = text(recipe.get("totalTime"), 40)
    if total:
        return total

    minutes = 0
    for field in ("prepTime", "cookTime"):
        duration = re.fullmatch(r"PT(?:(\d{1,3})H)?(?:(\d{1,3})M)?", text(recipe.get(field), 40))
        if not duration or not any(duration.groups()):
            return ""
        hours, remainder = (int(part or 0) for part in duration.groups())
        minutes += 60 * hours + remainder
    return f"PT{minutes}M" if minutes else ""


def instagram_draft(url, caption, images=()):
    lines = [line.strip() for line in caption.splitlines() if line.strip()]
    heading = next((i for i, line in enumerate(lines)
                    if re.match(r"^(?:[\W_]+)?ingredients\b", line, re.I)), None)
    if heading is None:
        raise ImportErrorForUser("No written ingredient list was found. Paste the recipe caption or enter the recipe by hand.")

    ingredients = []
    for raw in lines[heading + 1:]:
        if re.match(r"^(?:[\W_]+)?(?:instructions|directions|method|steps|how to|nutrition|macros)\b|^[^\w-]*#", raw, re.I):
            break
        bullet = re.match(r"^[-–•*]\s+(.+)", raw)
        if bullet or re.match(r"^\d|^[¼½¾⅓⅔⅛]", raw):
            line = text(bullet[1] if bullet else raw, 300)
            if line:
                line = re.sub(r"(?<=\d)(?=(?:kg|mg|g|ml|lb|lbs|oz|tbsp|tsp)\b)", " ", line, flags=re.I)
                ingredients.append(line)
        elif ingredients:
            break
        if len(ingredients) == 80:
            break
    if len(ingredients) < 2:
        raise ImportErrorForUser("No written ingredient list was found. Paste the full caption or enter the recipe by hand.")

    yield_match = re.search(r"\b(?:makes?|serves?|yield\s*:?)\s+(\d{1,2})(?![\d.–-])", caption, re.I)
    yield_line = next((i for i, line in enumerate(lines[:heading])
                       if re.match(r"^(?:makes?|serves?|yield)\b", line, re.I)), None)
    title = lines[yield_line - 1] if yield_line else "Instagram recipe"
    title = re.sub(r"^EP\.?\s*\d+\s*[:.\-]?\s*", "", title, flags=re.I)
    title = re.sub(r"[^\w)]+$", "", title).strip()
    # Captions may have an engagement prefix before a title.
    if not title or len(title) > 150 or re.search(r"\blikes,|\bcomments -", title):
        title = "Instagram recipe"
    nutrition = {}
    macros = re.search(r"\bper serving\s*:[^\n]*(?:\n[^\n]*)?", caption, re.I)
    if macros:
        protein = re.search(r"\b(\d+(?:\.\d+)?)\s*g\s*(?:protein|P)\b", macros[0], re.I)
        if protein:
            nutrition["proteinContent"] = float(protein[1])
    return {"name": title, "ingredients": ingredients, "url": url, "nutrition": nutrition,
            "servings": yield_match[1] if yield_match else "", "time": "",
            "image": recipe_image(url, None, images)}


def recipe_draft(url, caption=None):
    url = public_url(url)
    instagram = urlsplit(url).hostname in INSTAGRAM_HOSTS
    if caption is not None:
        if not instagram or not isinstance(caption, str) or not 0 < len(caption) <= 5000:
            raise ImportErrorForUser("Paste a caption of up to 5,000 characters and its Instagram post link.")
        return instagram_draft(url, caption)


    for _ in range(2):
        try:
            url, html = fetch_page(url)
        except (ImportErrorForUser, OSError, http.client.HTTPException):
            if instagram:
                raise ImportErrorForUser("Instagram did not make the caption available. Paste the caption below the link.")
            raise
        page = RecipeMarkup()
        page.feed(html)
        if urlsplit(url).hostname in PIN_HOSTS and page.source:
            url = page.source
            continue
        if instagram:
            return instagram_draft(url, page.caption, page.images)
        for recipe in structured_recipes(page, html):
            entries = recipe.get("recipeIngredient")
            if not isinstance(entries, list):
                continue
            ingredients = [line for entry in entries[:80] if (line := text(entry, 300))]
            name = text(recipe.get("name"), 150)
            if name and ingredients:
                food_label = recipe.get("nutrition")
                nutrition = {}
                if isinstance(food_label, dict) and re.fullmatch(
                    r"1 (?:serving|portion)", text(food_label.get("servingSize"), 40), re.I
                ):
                    for key, unit in {"proteinContent": "g", "fiberContent": "g"}.items():
                        amount = re.fullmatch(r"(\d+(?:\.\d+)?)\s*" + unit, text(food_label.get(key), 24))
                        if amount:
                            nutrition[key] = float(amount.group(1))
                return {
                    "name": name, "ingredients": ingredients, "url": url, "nutrition": nutrition,
                    "servings": text(str(recipe.get("recipeYield") or ""), 80),
                    "time": recipe_time(recipe),
                    "image": recipe_image(url, recipe.get("image"), page.images),
                }
        break
    raise ImportErrorForUser("No structured ingredient list was found. Try the original recipe page or add it by hand.")


# Encrypted household sync. The browser encrypts all household data; the service
# authenticates with a separately derived random secret and never receives the recovery key.
SYNC_SLOTS = threading.BoundedSemaphore(4)
SYNC_LIMIT = 2_000_000
SYNC_ATTEMPTS = {}
SYNC_LOCK = threading.Lock()

def sync_allow(address, creating):
    now = time.monotonic()
    with SYNC_LOCK:
        if len(SYNC_ATTEMPTS) > 2048:
            for key, (start, count) in list(SYNC_ATTEMPTS.items()):
                if now - start > 600:
                    del SYNC_ATTEMPTS[key]
        key = (address, creating)
        start, count = SYNC_ATTEMPTS.get(key, (now, 0))
        if now - start > 600:
            start, count = now, 0
        limit = 8 if creating else 180
        if count >= limit or len(SYNC_ATTEMPTS) > 4096:
            return False
        SYNC_ATTEMPTS[key] = (start, count + 1)
        return True

def sync_sql(query, params):
    # Neon SQL-over-HTTPS; no database credentials ever reach the browser.
    dsn = os.environ.get("FAMILY_FUEL_DATABASE_URL", "")
    host = urlsplit(dsn).hostname or ""
    if not host.endswith(".neon.tech") or not host.startswith("ep-"):
        raise RuntimeError("Sync database unavailable")
    endpoint = "api." + host.split(".", 1)[1]
    connection = http.client.HTTPSConnection(endpoint, timeout=18, context=ssl.create_default_context())
    try:
        connection.request("POST", "/sql", body=json.dumps({"query": query, "params": params}).encode(),
                           headers={"Content-Type": "application/json", "Neon-Connection-String": dsn,
                                    "Neon-Raw-Text-Output": "true", "Neon-Array-Mode": "false"})
        response = connection.getresponse()
        data = response.read(SYNC_LIMIT + 32768)
        if response.status != 200 or len(data) > SYNC_LIMIT + 32767:
            raise RuntimeError("Sync database unavailable")
        return json.loads(data)["rows"]
    finally:
        connection.close()

def sync_result(payload, address):
    if not isinstance(payload, dict):
        return 400, {"error": "Invalid sync request."}
    action, token = payload.get("action"), payload.get("auth")
    if action not in ("create", "read", "write") or not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        return 400, {"error": "Invalid sync credentials."}
    if not sync_allow(address, action == "create"):
        return 429, {"error": "Too many sync requests. Try later."}
    digest = hashlib.sha256(token.encode("ascii")).hexdigest()
    sealed = payload.get("sealed")
    if action in ("create", "write"):
        if not isinstance(sealed, str) or not 30 <= len(sealed) <= SYNC_LIMIT or not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", sealed):
            return 400, {"error": "Invalid or oversized encrypted backup."}
    if action == "create":
        # A small pilot cap protects the free database from unbounded public registrations.
        rows = sync_sql("INSERT INTO public.household_sync (auth_digest, sealed) SELECT $1, $2 WHERE (SELECT count(*) FROM public.household_sync) < 60 ON CONFLICT DO NOTHING RETURNING revision", [digest, sealed])
        return (201, {"revision": 1}) if rows else (409, {"error": "Household already exists or pilot capacity reached."})
    if action == "read":
        rows = sync_sql("SELECT revision, sealed FROM public.household_sync WHERE auth_digest=$1", [digest])
        return (200, {"revision": int(rows[0]["revision"]), "sealed": rows[0]["sealed"]}) if rows else (404, {"error": "Household not found. Check the recovery key."})
    version = payload.get("revision")
    if type(version) is not int or not 1 <= version < 2147483647:
        return 400, {"error": "Invalid backup revision."}
    rows = sync_sql("UPDATE public.household_sync SET sealed=$2, revision=revision+1, updated_at=now() WHERE auth_digest=$1 AND revision=$3::integer RETURNING revision", [digest, sealed, str(version)])
    return (200, {"revision": int(rows[0]["revision"])}) if rows else (409, {"error": "Another device changed the household. Review before replacing."})

# Mailing preferences are separate from encrypted household contents.
# Only the scheduled delivery worker may read recipient rows (via the database).
EMAIL_MARKETS = {"trophy-club", "64119", "20121"}
EMAIL_SLOTS = threading.BoundedSemaphore(2)

def email_result(payload, address):
    if not isinstance(payload, dict):
        return 400, {"error": "Invalid subscription request."}
    action = payload.get("action")
    if action == "subscribe":
        email = payload.get("email")
        market = payload.get("market")
        if (payload.get("consent") is not True or not isinstance(email, str)
                or len(email) > 254 or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", email)
                or market not in EMAIL_MARKETS):
            return 400, {"error": "Enter a valid email, supported market and opt-in."}
        if not sync_allow("email:" + address, True):
            return 429, {"error": "Too many requests. Try again later."}
        email = email.lower()
        token = secrets.token_hex(32)
        # No address-existence disclosure, no changing an active recipient's market.
        # A previously unsubscribed address requires a new confirmation.
        sync_sql("""INSERT INTO public.weekly_email_subscribers (email,market,token)
          SELECT $1,$2,$3 WHERE (SELECT count(*) FROM public.weekly_email_subscribers)<60
          ON CONFLICT (email) DO UPDATE SET market=EXCLUDED.market,token=EXCLUDED.token,
          status='pending', requested_at=now(), confirmation_claimed_at=NULL, confirmed_at=NULL
          WHERE weekly_email_subscribers.status='unsubscribed'
          OR (weekly_email_subscribers.status='pending' AND weekly_email_subscribers.requested_at<now()-interval '7 days')
          RETURNING id""", [email,market,token])
        return 202, {"status": "requested", "message": "If this address can be enrolled, a confirmation email will be queued. Existing active subscriptions remain unchanged."}
    if action not in ("confirm", "unsubscribe"):
        return 400, {"error": "Invalid subscription action."}
    token = payload.get("token")
    if not isinstance(token,str) or not re.fullmatch(r"[0-9a-f]{64}",token):
        return 400, {"error":"Invalid email link."}
    if not sync_allow("email-link:"+address,False):
        return 429, {"error":"Too many requests. Try again later."}
    if action == "confirm":
        rows = sync_sql("""UPDATE public.weekly_email_subscribers SET status='active',confirmed_at=COALESCE(confirmed_at,now())
          WHERE token=$1 AND (status='active' OR (status='pending' AND requested_at>now()-interval '7 days'))
          RETURNING market""",[token])
        return (200,{"status":"active","market":rows[0]["market"]}) if rows else (404,{"error":"Confirmation link expired or invalid. Request a new one."})
    rows = sync_sql("UPDATE public.weekly_email_subscribers SET status='unsubscribed' WHERE token=$1 RETURNING id",[token])
    return (200,{"status":"unsubscribed"}) if rows else (404,{"error":"Email link invalid."})

# Read-only calendar capability URL; separate random owner credential for publication and revocation.
CALENDAR_SLOTS = threading.BoundedSemaphore(3)
CALENDAR_LIMIT = 16384

def calendar_digest(token):
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        raise ValueError("Invalid calendar key")
    return hashlib.sha256(token.encode("ascii")).hexdigest()

def calendar_events(items):
    if not isinstance(items,list) or not 1 <= len(items) <= 7:
        raise ValueError("Invalid dinner count")
    out = []
    seen = set()
    for item in items:
        if not isinstance(item,dict) or set(item) != {"date","title"}:
            raise ValueError("Invalid dinner")
        day = item["date"]
        title = item["title"]
        if not isinstance(day,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",day):
            raise ValueError("Invalid date")
        parsed = date.fromisoformat(day)
        if parsed.year < 2020 or parsed.year > 2100 or day in seen:
            raise ValueError("Invalid or duplicate date")
        if not isinstance(title,str) or not 1 <= len(title) <= 360 or any(ord(c)<32 or ord(c)==127 for c in title):
            raise ValueError("Invalid dinner title")
        seen.add(day)
        out.append({"date":day,"title":title.strip()})
        if not out[-1]["title"]:
            raise ValueError("Empty title")
    out.sort(key=lambda item:item["date"])
    if (date.fromisoformat(out[-1]["date"])-date.fromisoformat(out[0]["date"])).days>6:
        raise ValueError("Use one weekly menu")
    return out

def calendar_result(payload,address):
    if not isinstance(payload,dict):
        return 400,{"error":"Invalid calendar request."}
    action=payload.get("action")
    owner=calendar_digest(payload.get("owner"))
    if action not in ("publish","revoke"):
        return 400,{"error":"Invalid action."}
    if not sync_allow("calendar:"+address,action=="publish" and payload.get("create") is True):
        return 429,{"error":"Too many requests. Try again later."}
    if action=="revoke":
        sync_sql("UPDATE public.meal_calendar_feeds SET active=false,events='[]'::jsonb,updated_at=now() WHERE owner_digest=$1",[owner])
        return 200,{"status":"revoked"}
    read=calendar_digest(payload.get("read"))
    if owner==read:
        return 400,{"error":"Separate calendar credentials required."}
    events=calendar_events(payload.get("events"))
    version=payload.get("revision")
    if type(version) is not int or not 0<=version<2147483647:
        return 400,{"error":"Invalid revision."}
    data=json.dumps(events,ensure_ascii=False)
    if version==0 and payload.get("create") is True:
        rows=sync_sql("""INSERT INTO public.meal_calendar_feeds(owner_digest,read_digest,events)
          SELECT $1,$2,$3::jsonb WHERE (SELECT count(*) FROM public.meal_calendar_feeds WHERE active)<60
          ON CONFLICT DO NOTHING RETURNING revision""",[owner,read,data])
    else:
        rows=sync_sql("""UPDATE public.meal_calendar_feeds SET events=$3::jsonb,revision=revision+1,updated_at=now()
          WHERE owner_digest=$1 AND read_digest=$2 AND active AND revision=$4::integer RETURNING revision""",[owner,read,data,str(version)])
    if not rows:
        return 409,{"error":"Calendar changed, was revoked, or capacity reached. Review sharing settings."}
    return 200,{"status":"published","revision":int(rows[0]["revision"])}

def ical_escape(value):
    return value.replace("\\","\\\\").replace(";","\\;").replace(",","\\,").replace("\n","\\n")

def ical_fold(line):
    # RFC 5545 fold at 75 octets, never split a UTF-8 character.
    chunks=[]
    chunk=""
    size=0
    for char in line:
        n=len(char.encode("utf-8"))
        if size+n>75:
            chunks.append(chunk)
            chunk=" "
            size=1
        chunk+=char
        size+=n
    chunks.append(chunk)
    return "\r\n".join(chunks)

def dinner_ical(items,feed_digest,revision,updated):
    stamp=updated.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines=["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Family Fuel//Dinner Calendar//EN","CALSCALE:GREGORIAN","METHOD:PUBLISH","X-WR-CALNAME:Family dinners"]
    for item in calendar_events(items):
        day=date.fromisoformat(item["date"])
        uid=hashlib.sha256((feed_digest+item["date"]).encode("ascii")).hexdigest()[:32]
        lines.extend(["BEGIN:VEVENT","UID:"+uid+"@family-fuel.onrender.com","DTSTAMP:"+stamp,"LAST-MODIFIED:"+stamp,"SEQUENCE:"+str(revision),"DTSTART;VALUE=DATE:"+day.strftime("%Y%m%d"),"DTEND;VALUE=DATE:"+(day+timedelta(days=1)).strftime("%Y%m%d"),"SUMMARY:"+ical_escape(item["title"]),"TRANSP:TRANSPARENT","END:VEVENT"])
    lines.append("END:VCALENDAR")
    return ("\r\n".join(ical_fold(line) for line in lines)+"\r\n").encode("utf-8")

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Submitted URLs are never placed in request logs.
        return

    def reply(self, status, body=None):
        data = json.dumps(body).encode() if body is not None else b""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.headers.get("Origin") == SITE_ORIGIN:
            self.send_header("Access-Control-Allow-Origin", SITE_ORIGIN)
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        match=re.fullmatch(r"/calendar/([0-9a-f]{64})\.ics",self.path)
        if not match:
            self.reply(200, {"status": "ok"}) if self.path == "/health" else self.reply(404, {"error": "Not found."})
            return
        if not CALENDAR_SLOTS.acquire(blocking=False):
            self.reply(429,{"error":"Calendar busy."})
            return
        try:
            digest=calendar_digest(match[1])
            rows=sync_sql("SELECT events::text,revision,updated_at::text FROM public.meal_calendar_feeds WHERE read_digest=$1 AND active",[digest])
            if not rows:
                self.reply(404,{"error":"Calendar not found or revoked."})
                return
            row=rows[0]
            data=dinner_ical(json.loads(row["events"]),digest,int(row["revision"]),datetime.fromisoformat(row["updated_at"]))
            self.send_response(200)
            self.send_header("Content-Type","text/calendar; charset=utf-8")
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","private, no-store")
            self.send_header("X-Robots-Tag","noindex, nofollow")
            self.send_header("Referrer-Policy","no-referrer")
            self.end_headers()
            self.wfile.write(data)
        except Exception:
            self.reply(503,{"error":"Calendar temporarily unavailable."})
        finally:
            CALENDAR_SLOTS.release()

    def do_OPTIONS(self):
        self.reply(204 if self.path in ("/import", "/sync", "/email-subscription", "/calendar") and self.headers.get("Origin") == SITE_ORIGIN else 403)

    def do_POST(self):
        if self.path=="/calendar":
            if self.headers.get("Origin")!=SITE_ORIGIN:
                self.reply(403,{"error":"Open Family Fuel to publish dinners."})
                return
            if not CALENDAR_SLOTS.acquire(blocking=False):
                self.reply(429,{"error":"Calendar busy."})
                return
            try:
                self.connection.settimeout(15)
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=CALENDAR_LIMIT:
                    self.reply(413,{"error":"Calendar too large."})
                    return
                status,body=calendar_result(json.loads(self.rfile.read(size)),self.client_address[0])
                self.reply(status,body)
            except (ValueError,UnicodeError):
                self.reply(400,{"error":"Invalid calendar request."})
            except Exception:
                self.reply(503,{"error":"Calendar temporarily unavailable."})
            finally:
                CALENDAR_SLOTS.release()
            return
        if self.path == "/email-subscription":
            if self.headers.get("Origin") != SITE_ORIGIN:
                self.reply(403, {"error": "Open Family Fuel to manage email."})
                return
            if not EMAIL_SLOTS.acquire(blocking=False):
                self.reply(429, {"error": "Email setup is busy. Try again."})
                return
            try:
                self.connection.settimeout(15)
                size = int(self.headers.get("Content-Length","0"))
                if not 0<size<=4096:
                    self.reply(413, {"error":"Invalid request size."})
                    return
                status, body = email_result(json.loads(self.rfile.read(size)), self.client_address[0])
                self.reply(status,body)
            except (ValueError,UnicodeError):
                self.reply(400,{"error":"Invalid request."})
            except Exception:
                self.reply(503,{"error":"Email setup temporarily unavailable."})
            finally:
                EMAIL_SLOTS.release()
            return
        if self.path == "/sync":
            if self.headers.get("Origin") != SITE_ORIGIN:
                self.reply(403, {"error": "Open Family Fuel to sync."})
                return
            if not SYNC_SLOTS.acquire(blocking=False):
                self.reply(429, {"error": "Sync busy. Your local data is unchanged."})
                return
            try:
                self.connection.settimeout(15)
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= SYNC_LIMIT + 4096:
                    self.reply(413, {"error": "Backup too large."})
                    return
                payload = json.loads(self.rfile.read(size))
                status, body = sync_result(payload, self.client_address[0])
                self.reply(status, body)
            except (ValueError, UnicodeError):
                self.reply(400, {"error": "Invalid sync request."})
            except Exception:
                self.reply(503, {"error": "Sync temporarily unavailable. Your local data is unchanged."})
            finally:
                SYNC_SLOTS.release()
            return
        if self.path != "/import" or self.headers.get("Origin") != SITE_ORIGIN:
            self.reply(403, {"error": "Open Family Fuel to import a recipe."})
            return
        if not FETCH_SLOTS.acquire(blocking=False):
            self.reply(429, {"error": "The importer is busy. Try again in a moment."})
            return
        try:
            self.connection.settimeout(5)
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 32768:
                raise ImportErrorForUser("Enter one public recipe URL.")
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ImportErrorForUser("Enter one public recipe URL.")
            self.reply(200, recipe_draft(payload.get("url"), payload.get("caption")))
        except ImportErrorForUser as error:
            self.reply(422, {"error": str(error)})
        except (ValueError, UnicodeError):
            self.reply(422, {"error": "Enter a valid public HTTPS link."})
        except (OSError, http.client.HTTPException):
            self.reply(422, {"error": "The recipe site could not be reached. Try the original recipe link."})
        finally:
            FETCH_SLOTS.release()


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), Handler).serve_forever()
