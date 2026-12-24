"""Índice litúrgico. Solo conserva citas bíblicas y el nombre de la celebración."""
import datetime as dt
import html
import json
import re
import sys
import unicodedata
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

PR = ZoneInfo("America/Puerto_Rico")
VN = "https://www.vaticannews.va/es/evangelio-de-hoy/"
US = "https://bible.usccb.org/es/bible/lecturas/"


def fetch(url):
    return subprocess.check_output(["curl", "-fsSL", "--max-time", "15", "--max-filesize", "1500000", "--proto", "=https", url], encoding="utf-8")


def clean(raw):
    text = html.unescape(re.sub(r"<[^>]*>", " ", raw)).replace("ί", "í")
    return " ".join(text.split())


def reference(line):
    # Acepta libro, capítulo y versículos, nunca párrafos de la traducción.
    line = re.sub(r"^(?:Lectura (?:del santo evangelio según san |del libro (?:del profeta |de )?)|Del libro (?:del profeta |de ))", "", line, flags=re.I)
    return bool(re.fullmatch(r"(?:[123]\s*)?[A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]{2,44}\s+\d{1,3}\s*[,.:]\s*\d[\d.,;: abcdsyou–—()\-]*", line)) and len(line) < 112


def vatican(day, raw):
    if f'id="dataFilter-text">{day:%d/%m/%Y}<' not in raw:
        raise ValueError("Fecha distinta en Vatican News")
    header = re.search(r'class="indicazioneLiturgica"[^>]*>\s*<span>(.*?)</span>', raw, re.S)
    item = {"title": clean(header[1])[:160] if header else ""}
    for head, body in re.findall(r"<h2[^>]*>(.*?)</h2>(.*?)</section>", raw, re.S):
        label = clean(head).lower()
        if not label.startswith(("lectura", "evangelio")):
            continue
        name = "gospel" if label.startswith("evangelio") else "first"
        for line in re.split(r"</p>|<br\s*/?>", body, flags=re.I):
            text = clean(line)
            if text.lower().startswith("segunda lectura"):
                name = "second"
            if reference(text) and (name not in item or item[name].lower().startswith("lectura")):
                item[name] = text
    if not item.get("gospel") or not item.get("first"):
        raise ValueError("No se identificaron las citas de Vatican News")
    return item


def normalize(ref):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", ref.lower()))


def add_psalm(day, raw, item):
    if f'{day:%m%d%y}.cfm"' not in raw:
        return
    found = {}
    for title, addr in re.findall(r'<h3 class="name">(.*?)</h3>\s*<p class="address">(.*?)</p>', raw, re.S):
        name = {"primera lectura": "first", "salmo responsorial": "psalm", "segunda lectura": "second", "evangelio": "gospel"}.get(clean(title).lower())
        if name and reference(clean(addr)):
            found[name] = clean(addr)
    if "psalm" in found and all(normalize(found.get(k, "")) == normalize(item.get(k, "")) for k in ("first", "second", "gospel")):
        item["psalm"] = found["psalm"]


def update(path, today, before=0, ahead=1):
    archive = json.loads(path.read_text()) if path.exists() else {}
    for i in range(-before, ahead + 1):
        day = today + dt.timedelta(days=i)
        key = day.isoformat()
        try:
            entry = vatican(day, fetch(VN + f"{day:%Y/%m/%d}.html"))
        except Exception as error:
            print(key, "Vatican News", error)
            continue
        try:
            add_psalm(day, fetch(US + f"{day:%m%d%y}.cfm"), entry)
        except Exception as error:
            print(key, "USCCB", error)
        previous = archive.get(key, {})
        if "psalm" not in entry and all(entry.get(k) == previous.get(k) for k in ("first","second","gospel")) and previous.get("psalm"):
            entry["psalm"] = previous["psalm"]
        entry["verified"] = today.isoformat()
        archive[key] = entry
        print(key, ", ".join(entry))
    path.write_text(json.dumps(archive, sort_keys=True, ensure_ascii=False, indent=2)+"\n")
    if archive.get(today.isoformat(), {}).get("verified") != today.isoformat():
        print("::warning::No hubo verificación de hoy. Solo se usarán citas ya verificadas para esta fecha.")
    if today.isoformat() not in archive:
        raise SystemExit("Sin citas verificadas para hoy. Se conserva el archivo anterior.")


if __name__ == "__main__":
    update(Path(sys.argv[1]), dt.datetime.now(PR).date(), *map(int, sys.argv[2:]))
