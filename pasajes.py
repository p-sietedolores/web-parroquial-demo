"""Resuelve las citas verificadas con el texto histórico de Torres Amat (1823–1825)."""
import gzip
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).parent
FIELDS = ("first", "psalm", "second", "gospel")


def key(text):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", text.lower()))


def library():
    books = {}
    for file in (ROOT / "biblia").glob("ta-*.json.gz"):
        for name, chapters in json.loads(gzip.decompress(file.read_bytes())).items():
            books[key(name)] = {int(c): {int(v): text for v, text in vs.items()}
                                for c, vs in chapters.items()}
    if len(books) != 73:
        raise ValueError("Faltan libros de la edición")
    return books


ALIASES = {
    "salmo":"salmos", "hechos":"hechosdelosapostoles", "cantar":"cantardeloscantares",
    "cantares":"cantardeloscantares", "siracide":"eclesiastico", "siracida":"eclesiastico",
    "bensira":"eclesiastico", "cohelet":"eclesiastes", "qohelet":"eclesiastes",
    "tobit":"tobias", "1cronicas":"1paralipomenos","2cronicas":"2paralipomenos",
    "aggeo":"ageo","habacuq":"habacuc",
    "judith":"judit","santiagoapostol":"santiago",
}


def resolve_book(name, books):
    code = key(name)
    if code in books:
        return code
    if code in ALIASES:
        return ALIASES[code]
    prefix = re.match(r"^(?:lectura|dellibro|delacarta|santoevangelio|evangelio)", code)
    if prefix:
        code = code.replace("primerlibro", "1").replace("segundolibro", "2")
        code = re.sub(r"([12])de", r"\1", code)
        for book in sorted(books, key=len, reverse=True):
            if code.endswith(book) and not (book in {"juan","pedro"} and "carta" in code):
                return book
    raise ValueError("Libro no identificado")


def ranges(ref):
    """Listas discontinuas, cambio de capítulo y versículos con apartados a/b."""
    ref = re.sub(r"(?<=\d)[a-d]+\b", "", ref.lower())
    ref = re.sub(r"\s+y\s+|\s*\.\s*", ".", ref)
    ref = re.sub(r"\s+", "", ref).replace("–","-").replace("—","-")
    for group in ref.split(";"):
        chapter, items = re.split(r"[:,]", group, maxsplit=1)
        ch = int(chapter)
        for token in items.strip(".").split("."):
            match = re.fullmatch(r"(\d+)(?:-(?:(\d+)[:,])?(\d+))?",token)
            if not match:
                raise ValueError("Intervalo no reconocido")
            last_ch = int(match[2] or ch)
            first,last = int(match[1]),int(match[3] or match[1])
            if last_ch < ch or last_ch-ch>5 or (last_ch==ch and first>last) or last>180:
                raise ValueError("Intervalo fuera de límites")
            yield ch,first,last_ch,last
            ch=last_ch


def align(book,ch,v):
    # Numeración del leccionario frente a la de esta transcripción.
    if book=="malaquias" and ch==3 and v>=19:
        return 4,v-18
    if book=="isaias" and ch==9 and v<=6:
        return ch,v+1
    if book=="salmos":
        if ch==88:
            return 89,v-1
        if ch in (9,113,114,115,146,147):
            raise ValueError("El salmo requiere cotejo de numeración")
        if 10<=ch<=112 or 116<=ch<=145:
            ch+=1
    return ch,v


def passage(ref,books):
    parts=re.fullmatch(r"(.+?)\s+(\d+\s*[:,].*)",ref)
    if not parts:
        raise ValueError("Cita no reconocida")
    book=resolve_book(parts[1],books)
    verses=books[book]
    result=[]
    seen=set()
    for start,first,end,last in ranges(parts[2]):
        for chapter in range(start,end+1):
            low = first if chapter==start else 1
            high = last if chapter==end else max(verses[chapter])
            for number in range(low,high+1):
                c,v=align(book,chapter,number)
                if (c,v) in seen:
                    continue
                seen.add((c,v))
                text=verses[c][v]
                if not text or len(result)>=250:
                    raise ValueError("Pasaje incompleto")
                result.append([chapter,number,text])
    if not result:
        raise ValueError("Pasaje vacío")
    return result


def generate(index, destination):
    books=library()
    destination.mkdir(exist_ok=True,parents=True)
    for day,entry in json.loads(index.read_text()).items():
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",day):
            continue
        output={"date":day, "title":entry["title"],"sections":{}}
        for field in FIELDS:
            if field not in entry:
                continue
            try:
                lines=passage(entry[field],books)
                output["sections"][field]={"ref":entry[field], "verses":lines}
            except (KeyError, ValueError) as err:
                print(f"::warning::{day} {field} requiere revisión de {entry[field]} ({err})")
        target=destination/(day+".json")
        if not {"first","gospel"}.issubset(output["sections"]):
            print(f"::warning::Se conserva la última versión completa de {day}")
            continue
        target.write_text(json.dumps(output,ensure_ascii=False,separators=(",",":"))+"\n")


if __name__=="__main__":
    generate(Path(sys.argv[1]),Path(sys.argv[2]))
