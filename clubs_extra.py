"""Zusätzliche Clubs: Beatpol und Club Puschkin (nur Auswertung der Programmseiten)."""
import datetime as dt
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

MONTHS_SHORT = {"jan": 1, "feb": 2, "mär": 3, "mae": 3, "mar": 3, "apr": 4, "mai": 5, "jun": 6,
                "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dez": 12}
MONTHS_LONG = {"januar": 1, "februar": 2, "märz": 3, "maerz": 3, "april": 4, "mai": 5, "juni": 6,
               "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12}


def norm(text):
    return " ".join((text or "").split())


def month_from(name):
    low = norm(name).lower().rstrip(".")
    if low in MONTHS_LONG:
        return MONTHS_LONG[low]
    return MONTHS_SHORT.get(low[:3])


def fix_ticket_url(url):
    """Repariert Links, bei denen dem Club-Domainnamen eine fremde Adresse angehängt wurde."""
    url = (url or "").strip()
    m = re.match(r"^https?://(?:www\.)?beatpol\.de/((?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+/.*)$", url, re.I)
    if m:
        return "https://" + m.group(1)
    return url


def ticket_name(url):
    host = (urlparse(url).hostname or "").lower()
    host = re.sub(r"^www\.", "", host)
    parts = host.split(".")
    base = parts[-2] if len(parts) >= 2 else host
    return base.capitalize() if base else "Tickets"


def parse_beatpol(html, today=None, base="https://beatpol.de/"):
    today = today or dt.date.today()
    soup = BeautifulSoup(html, "html.parser")
    events, last_date = [], None
    year_hint = today.year
    for node in soup.select("div.event"):
        link = node.select_one(".datum a")
        day_el = node.select_one(".is-day")
        if not link or not day_el:
            continue
        href = link.get("href", "")
        slug = [p for p in urlparse(href).path.split("/") if p]
        if not slug:
            continue
        m_day = re.search(r"\d{1,2}", day_el.get_text())
        rest = norm(link.get_text(" ")).replace(norm(day_el.get_text(" ")), " ")
        month = None
        for word in re.findall(r"[A-Za-zÄÖÜäöüß]+\.?", rest):
            month = month_from(word)
            if month:
                break
        if not m_day or not month:
            continue
        day = int(m_day.group(0))

        # Jahr: bei Monatswechsel nach hinten (Dez -> Jan) hochzählen
        year = year_hint
        if last_date is not None and month < last_date.month:
            year = last_date.year + 1
        elif last_date is not None:
            year = last_date.year
        try:
            date = dt.date(year, month, day)
        except ValueError:
            continue
        if last_date is None and (today - date).days > 200:
            date = dt.date(year + 1, month, day)
        last_date = date

        h2 = node.select_one("h2.entry-title") or node.select_one("h2")
        title = norm(h2.get_text(" ")) if h2 else ""
        if not title:
            continue
        einlass = norm(node.select_one(".einlass").get_text(" ")) if node.select_one(".einlass") else ""
        beginn = norm(node.select_one(".beginn").get_text(" ")) if node.select_one(".beginn") else ""
        m_e = re.search(r"\d{1,2}:\d{2}", einlass)
        m_b = re.search(r"\d{1,2}:\d{2}", beginn)

        specials = norm(node.select_one(".specials").get_text(" ")) if node.select_one(".specials") else ""
        low = specials.lower()
        moved_away = re.search(r"verlegt auf( den)?\s*([\d.]+)", low)
        text = f"{title} {specials}"
        if moved_away:
            title = f"{title} (verlegt auf {moved_away.group(2).rstrip('.')})"
            text += " abgesagt"

        tickets, seen = [], set()
        for a in node.select(".ticket-links a"):
            url = fix_ticket_url(a.get("href", ""))
            if url.startswith(("http://", "https://")) and url not in seen:
                seen.add(url)
                tickets.append({"name": ticket_name(url), "url": url})

        extra = {}
        if m_e:
            extra["doors"] = m_e.group(0)
        if m_b:
            extra["start"] = m_b.group(0)
        if tickets:
            extra["tickets"] = tickets

        events.append({
            "club": "Beatpol",
            "id": slug[-1],
            "date": date.isoformat(),
            "title": title,
            "detail": "Ostpol (kleiner Saal)" if "ostpol" in low else "",
            "url": href if href.startswith("http") else base.rstrip("/") + "/" + href.lstrip("/"),
            "text": text,
            "lineup": [],
            "time": m_e.group(0) if m_e else "",
            "extra": extra,
        })
    return events


def _lineup_from(content):
    """Liest die Namen hinter 'Line Up:' aus der Kurzbeschreibung (nur Namen, keine Texte)."""
    paragraphs = content.find_all("p")
    names = []
    for i, p in enumerate(paragraphs):
        if re.match(r"^\s*line\s*-?\s*up", norm(p.get_text(" ")), re.I):
            for q in paragraphs[i + 1:i + 3]:
                for line in q.get_text("\n").split("\n"):
                    line = re.sub(r"^[^\wÄÖÜäöü(]+", "", norm(line))
                    if 1 < len(line) <= 60 and "[+]" not in line:
                        names.append(line)
                if names:
                    break
            break
    return names[:12]


def parse_puschkin(html, today=None, base="https://www.clubpuschkin.de/"):
    today = today or dt.date.today()
    soup = BeautifulSoup(html, "html.parser")
    events = []
    for group in soup.select(".em-events-list-grouped"):
        year = today.year
        for child in group.find_all(["h2", "li"], recursive=False):
            if child.name == "h2":
                m = re.search(r"(\d{4})", child.get_text())
                if m:
                    year = int(m.group(1))
                continue
            date_el = child.select_one(".eventlistedate")
            links = [a for a in child.find_all("a") if a.get("href", "").startswith("http") and norm(a.get_text())]
            if not date_el or not links:
                continue
            m = re.search(r"(\d{1,2})\.\s*([A-Za-zÄÖÜäöüß]+)", date_el.get_text(" "))
            if not m:
                continue
            month = month_from(m.group(2))
            if not month:
                continue
            try:
                date = dt.date(year, month, int(m.group(1)))
            except ValueError:
                continue
            title_link = links[0]
            title = norm(title_link.get_text(" "))
            href = title_link.get("href", "")
            slug = [p for p in urlparse(href).path.split("/") if p]
            if not slug:
                continue
            m_t = re.search(r"\d{1,2}:\d{2}", date_el.get_text(" "))
            cat_el = child.select_one(".eventcat")
            category = norm(cat_el.get_text(" ")).replace("Kategorie/n:", "").replace("\u2192", "").strip() if cat_el else ""
            content = child.select_one(".eventcontent")
            body = norm(content.get_text(" ")) if content else ""
            lineup = [{"name": n, "info": ""} for n in _lineup_from(content)] if content else []
            events.append({
                "club": "Club Puschkin",
                "id": slug[-1],
                "date": date.isoformat(),
                "title": title,
                "detail": category,
                "url": href,
                "text": f"{title} {category} {body}",
                "lineup": lineup,
                "time": m_t.group(0) if m_t else "",
                "extra": {},
            })
    return events


TICKET_HOSTS = ("eventim", "loveyourartist", "reservix", "ticketmaster", "tixforgigs")


def parse_beatpol_detail(html, genres=()):
    """Liest Zeiten, Support, Ticketlinks und passende Genre-Wörter einer Beatpol-Detailseite.
    Die Beschreibung wird nur abgeglichen und nicht gespeichert."""
    soup = BeautifulSoup(html, "html.parser")
    main = soup.select_one("main") or soup
    extra = {}
    for key, cls in (("doors", "einlass"), ("start", "beginn")):
        el = main.select_one("p." + cls)
        m = re.search(r"\d{1,2}:\d{2}", el.get_text(" ")) if el else None
        if m:
            extra[key] = m.group(0)
    tickets, seen = [], set()
    for a in main.select(".ticket-links a"):
        url = fix_ticket_url(a.get("href", ""))
        if url.startswith(("http://", "https://")) and url not in seen:
            seen.add(url)
            tickets.append({"name": ticket_name(url), "url": url})
    for a in main.find_all("a", href=True):
        url = fix_ticket_url(a["href"])
        host = (urlparse(url).hostname or "").lower()
        if url not in seen and any(k in host for k in TICKET_HOSTS):
            seen.add(url)
            tickets.append({"name": ticket_name(url), "url": url})
    if tickets:
        extra["tickets"] = tickets
    lineup = []
    for p in main.find_all("p"):
        b = p.find("b")
        if b and re.match(r"^\s*support", b.get_text(), re.I):
            links = [norm(a.get_text(" ")) for a in p.find_all("a")]
            if links:
                names = links
            else:
                rest = norm(p.get_text(" "))
                rest = re.sub(r"^\s*support\s*:?\s*", "", rest, flags=re.I)
                names = [n.strip() for n in re.split(r",|\+|&|/", rest)]
            lineup = [{"name": n, "info": ""} for n in names if 1 < len(n) <= 60]
            break
    if lineup:
        extra["lineup"] = lineup
    body = " ".join(norm(p.get_text(" ")) for p in main.find_all("p") if not p.get("class")).lower()
    words = sorted({g for g in genres if g and g.lower() in body})
    if words:
        extra["genre_words"] = words
    return extra
  

def parse_alter_schlachthof(text, base="https://www.alter-schlachthof.de/"):
    """Liest die Termine aus dem Datenabruf (getEvents) des Alten Schlachthofs."""
    import html as _html
    import json as _json
    data = _json.loads(text)
    groups = data.get("events", {})
    items = []
    if isinstance(groups, dict):
        for value in groups.values():
            if isinstance(value, list):
                items.extend(value)
    elif isinstance(groups, list):
        items = groups
    events, seen_ids = [], set()
    for item in items:
        if not isinstance(item, dict):
            continue
        if norm(item.get("ort", "")).lower() != "alter schlachthof":
            continue
        m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", item.get("datum", ""))
        if not m or item.get("id") is None:
            continue
        try:
            date = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            continue
        event_id = str(item["id"])
        if event_id in seen_ids:
            continue
        seen_ids.add(event_id)
        title = norm(_html.unescape(item.get("titel", ""))) or "Termin"
        teaser = BeautifulSoup(item.get("teaser", "") or "", "html.parser")
        lines = [norm(x) for x in teaser.get_text("\n").split("\n")]
        lines = [x for x in lines if x]
        teaser_text = " ".join(lines)

        lineup = []
        for line in lines:
            ms = re.match(r"^support\s*:?\s*(.+)$", line, re.I)
            if ms:
                for name in re.split(r"\s*(?:,|&|\+|\bund\b)\s*", ms.group(1)):
                    name = name.strip(" .")
                    if 1 < len(name) <= 60:
                        lineup.append({"name": name, "info": ""})
                break

        extra = {}
        m_e = re.search(r"\d{1,2}:\d{2}", item.get("einlass", "") or "")
        m_b = re.search(r"\d{1,2}:\d{2}", item.get("beginn", "") or "")
        if m_e:
            extra["doors"] = m_e.group(0)
        if m_b:
            extra["start"] = m_b.group(0)
        preis = norm(item.get("preis", ""))
        if preis:
            extra["vvk"] = preis
        url = _html.unescape((item.get("tickets_url") or "").strip())
        host = re.sub(r"^www\.", "", (urlparse(url).hostname or "").lower())
        if url.startswith(("http://", "https://")) and host and host != "alter-schlachthof.de":
            parts = host.split(".")
            name = (parts[-2] if len(parts) >= 2 else host).replace("-", " ").title()
            extra["tickets"] = [{"name": name or "Tickets", "url": url}]
        if lineup:
            extra["lineup"] = lineup

        events.append({
            "club": "Alter Schlachthof",
            "id": event_id,
            "date": date.isoformat(),
            "title": title,
            "detail": teaser_text[:160],
            "url": base,
            "text": f"{title} {teaser_text}",
            "lineup": lineup,
            "time": m_e.group(0) if m_e else "",
            "extra": extra,
        })
    return events
  
TIXFORGIGS_URL = "https://www.tixforgigs.com/de-de/Data/SearchEvents"


def parse_tixforgigs(items, bands):
    """Wählt aus den Suchergebnissen Termine, bei denen ein Radar-Bandname in Titel oder Support steht."""
    import html as _html
    patterns = [re.compile(r"(?<!\w)" + re.escape(b.lower()) + r"(?!\w)") for b in bands if b]
    events, seen_ids = [], set()
    for item in items:
        if not isinstance(item, dict) or item.get("eventId") is None:
            continue
        event_id = str(item["eventId"])
        if event_id in seen_ids:
            continue
        title = norm(_html.unescape(item.get("title", "") or ""))
        title2 = norm(_html.unescape(item.get("title2", "") or ""))
        low = f"{title} {title2}".lower()
        if not any(p.search(low) for p in patterns):
            continue
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}))?", item.get("beginsAt", "") or "")
        if not m:
            continue
        try:
            date = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
        seen_ids.add(event_id)
        slug = item.get("urlSlug", "") or ""
        url = f"https://www.tixforgigs.com/de-de/Event/{event_id}" + (f"/{slug}" if slug else "")
        place = ", ".join(x for x in (norm(item.get("locationName", "")), norm(item.get("city", ""))) if x)
        lineup = []
        ms = re.match(r"^supports?\s*:?\s*(.+)$", title2, re.I)
        if ms:
            for name in re.split(r"\s*(?:\+|&|,|\bund\b)\s*", ms.group(1)):
                name = name.strip(" .")
                if 1 < len(name) <= 60:
                    lineup.append({"name": name, "info": ""})
        detail = place + (f" - {title2}" if title2 else "")
        extra = {"tickets": [{"name": "Tixforgigs", "url": url}]}
        if m.group(4):
            extra["start"] = m.group(4)
        events.append({
            "club": "RADAR",
            "id": event_id,
            "date": date.isoformat(),
            "title": title or "Termin",
            "detail": detail[:160],
            "url": url,
            "text": f"{title} {title2}",
            "lineup": lineup,
            "time": "",
            "extra": extra,
        })
    return events


def fetch_tixforgigs(bands, pause=1.0):
    """Sucht jede Radar-Band einzeln bei Tixforgigs (mit Pause) und liefert die passenden Termine."""
    import time
    import requests
    headers = {
        "User-Agent": "Konzertkalender-privat/1.0 (privates Hobbyprojekt)",
        "Accept": "application/json, text/plain, */*",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://www.tixforgigs.com/de-de",
    }
    items, failed = [], 0
    for i, band in enumerate(bands):
        if i:
            time.sleep(pause)
        start = 0
        try:
            for _ in range(3):
                r = requests.post(
                    TIXFORGIGS_URL,
                    json={"searchText": band, "maximumRows": 12, "startRowIndex": start},
                    headers=headers,
                    timeout=30,
                )
                r.raise_for_status()
                data = r.json()
                rows = data.get("items") or []
                items.extend(rows)
                start += 12
                if not rows or start >= (data.get("totalRows") or 0):
                    break
                time.sleep(pause)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"Tixforgigs-Suche {i + 1}: {type(exc).__name__}")
    print(f"Tixforgigs: {len(bands)} Bands gesucht, {failed} fehlgeschlagen")
    if bands and failed == len(bands):
        raise RuntimeError("Tixforgigs: alle Suchen fehlgeschlagen")
    return parse_tixforgigs(items, bands)


def parse_tante_ju(html, today=None, base="https://beta.tanteju.com/"):
    """Liest die Terminliste von Tante JU (Beta-Seite). Status kommt aus den CSS-Klassen der Termin-Kachel."""
    soup = BeautifulSoup(html, "html.parser")
    events, seen_urls = [], set()
    for link in soup.select("h2 a[href]"):
        href = link.get("href", "")
        if "/konzerte/" not in href or href in seen_urls:
            continue
        box = link
        while box is not None and "e-parent" not in (box.get("class") or []):
            box = box.parent
        if box is None:
            continue
        date = None
        for cell in box.select(".jet-listing-dynamic-field__content"):
            m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", cell.get_text(" "))
            if m:
                try:
                    date = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                except ValueError:
                    date = None
                break
        slug = [p for p in urlparse(href).path.split("/") if p]
        if date is None or not slug:
            continue
        seen_urls.add(href)
        title = norm(link.get_text(" "))
        if not title:
            continue
        genres = []
        for a in box.select("a.jet-listing-dynamic-terms__link"):
            g = norm(a.get_text(" "))
            if g and g not in genres:
                genres.append(g)
        prices = {}
        for cell in box.select(".jet-listing-dynamic-field__content"):
            txt = norm(cell.get_text(" "))
            m = re.match(r"^(VB|VVK)\s*:\s*(.+)$", txt, re.I)
            if m:
                prices[m.group(1).upper()] = norm(m.group(2)).replace("€ €", "€")
        classes = " ".join(box.get("class") or []).lower()
        status = [w for w in ("abgesagt", "ausverkauft", "verlegt") if w in classes]
        price_text = " · ".join(f"{k} {v}" for k, v in sorted(prices.items()))
        detail = ", ".join(genres)
        if price_text:
            detail = f"{detail} · {price_text}" if detail else price_text
        extra = {}
        if "VVK" in prices:
            extra["vvk"] = prices["VVK"]
        events.append({
            "club": "Tante JU",
            "id": slug[-1],
            "date": date.isoformat(),
            "title": title,
            "detail": detail[:160],
            "url": href if href.startswith("http") else base.rstrip("/") + "/" + href.lstrip("/"),
            "text": f"{title} {' '.join(genres)} {' '.join(status)}",
            "lineup": [],
            "time": "",
            "extra": extra,
        })
    return events
