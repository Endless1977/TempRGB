"""Handleidingen bij de gevonden hardware ophalen.

Automatisch downloaden (officiële supportgegevens van de fabrikant):
  * ASUS ROG — dezelfde gegevens die de supportpagina rog.asus.com zelf gebruikt
  * MSI      — dezelfde gegevens die de supportpagina msi.com zelf gebruikt
                (handleidingen van moederborden, snelstartgidsen)
Voor alle andere onderdelen: een knop die de supportpagina / zoekresultaten opent.

Bestanden komen in  <TempRGB>/handleidingen/<onderdeel>/ .
"""
import json
import os
import re
import urllib.parse
import urllib.request

from . import config

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36 TempRGB")
ROOT = os.path.join(config.BASE_DIR, "handleidingen")
PREFERRED_LANGS = ("Dutch", "English")


def _get(url, referer=None, timeout=25):
    h = {"User-Agent": UA, "Accept": "application/json, */*"}
    if referer:
        h["Referer"] = referer
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read()


def safe_name(s):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", s)
    return re.sub(r"\s+", " ", s).strip()[:80] or "onderdeel"


# ------------------------------------------------------------------ onderdelen

def components(hw):
    """[{key, kind, maker, model, label}] uit het scanresultaat."""
    out = []
    b = hw.get("board") or {}
    if b.get("model"):
        maker = "ASUS" if "ASUS" in b.get("maker", "").upper() else b.get("maker", "")
        out.append({"kind": "Moederbord", "maker": maker, "model": b["model"]})
    for c in hw.get("cpu", []):
        out.append({"kind": "Processor", "maker": "AMD" if "AMD" in c["name"] else "Intel", "model": c["name"]})
    for g in hw.get("gpu", []):
        if g.get("nvidia") or "radeon" not in g.get("name", "").lower() or len(hw.get("gpu", [])) == 1:
            out.append({"kind": "Videokaart", "maker": g.get("brand", ""), "model": g.get("name", "")})
    seen = set()
    for r in hw.get("ram", []):
        if r.get("part") and r["part"] not in seen:
            seen.add(r["part"])
            out.append({"kind": "Geheugen", "maker": r.get("maker", ""), "model": r["part"]})
    for m in hw.get("monitors", []):
        out.append({"kind": "Monitor", "maker": m.get("maker", ""), "model": m.get("model", "")})
    for d in hw.get("disks", []):
        out.append({"kind": "Opslag", "maker": "", "model": d})
    for c in out:
        c["key"] = f"{c['kind']}: {c['model']}"
        mk = c["maker"] if c["maker"] and not c["model"].upper().startswith(c["maker"].upper()) else ""
        c["label"] = f"{c['kind']} — {mk + ' ' if mk else ''}{c['model']}".strip()
    return out


def folder(comp):
    return os.path.join(ROOT, safe_name(f"{comp['kind']} - {comp['model']}"))


# ------------------------------------------------------------------ bronnen

def _slug_asus(model):
    return re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")


def asus_files(model):
    """[(titel, url, grootte)] — ROG-supportgegevens."""
    slug = _slug_asus(model)
    url = ("https://rog.asus.com/support/webapi/ProductV2/GetPDManual?website=global&model="
           f"{urllib.parse.quote(slug)}&pdid=0&systemCode=rog")
    data = json.loads(_get(url, referer="https://rog.asus.com/").decode("utf-8", "replace"))
    if data.get("Status") != "SUCCESS" and not data.get("Result"):
        return []
    files = []
    for cat in (data.get("Result") or {}).get("Obj") or []:
        for f in cat.get("Files") or []:
            title = f.get("Title", "")
            path = (f.get("DownloadUrl") or {}).get("Global") or ""
            if not path:
                continue
            # alleen Nederlands/Engels, of documenten zonder taalversie
            if "Edition" in title and not any(lang in title for lang in PREFERRED_LANGS):
                continue
            files.append((title, "https://dlcdnets.asus.com" + path if path.startswith("/") else path,
                          f.get("FileSize", "")))
    return files


def _slug_msi(model):
    m = re.sub(r"\(.*?\)", "", model)            # "(MS-7E51)" eraf
    return re.sub(r"[^A-Za-z0-9]+", "-", m).strip("-")


def msi_files(model):
    slug = _slug_msi(model)
    files = []
    for typ in ("manual", "quickguide"):
        url = f"https://www.msi.com/api/v1/product/support/panel?product={urllib.parse.quote(slug)}&type={typ}"
        try:
            data = json.loads(_get(url, referer="https://www.msi.com/").decode("utf-8", "replace"))
        except Exception:
            continue
        dl = (data.get("result") or {}).get("downloads") or {}
        if not isinstance(dl, dict):
            continue
        for group, items in dl.items():
            if not isinstance(items, list):
                continue
            for it in items:
                lang = it.get("language_title") or ""
                if lang and lang not in PREFERRED_LANGS:
                    continue
                u = it.get("download_url") or ""
                if u:
                    files.append((f"{it.get('type_title') or group} {it.get('download_title') or ''} ({lang or '-'})"
                                  .replace("  ", " "), u, f"{(it.get('download_size') or 0) // 1024} KB"))
    return files


def support_url(comp):
    """Pagina om zelf te kijken (als automatisch niet lukt)."""
    maker = (comp.get("maker") or "").upper()
    model = comp["model"]
    q = urllib.parse.quote_plus
    if "ASUS" in maker:
        return f"https://www.asus.com/support/search-result/?searchType=support&searchKey={q(model)}"
    if "MSI" in maker:
        return f"https://www.msi.com/search/{q(model)}"
    if "CORSAIR" in maker:
        return f"https://www.corsair.com/search?query={q(model)}"
    if "GIGABYTE" in maker:
        return f"https://www.gigabyte.com/Search?kw={q(model)}"
    if comp["kind"] == "Processor" and "AMD" in maker:
        return f"https://www.amd.com/en/search.html#q={q(model)}"
    return f"https://duckduckgo.com/?q={q(model + ' manual pdf')}"


def find_files(comp):
    """Probeer de officiële bronnen; geeft (bron, [(titel, url, grootte)])."""
    maker = (comp.get("maker") or "").upper()
    model = comp["model"]
    if "ASUS" in maker or model.upper().startswith(("ROG ", "TUF ", "PRIME ", "PROART ")):
        return "ASUS", asus_files(model)
    if "MSI" in maker or model.upper().startswith(("MAG ", "MPG ", "MEG ", "PRO ")):
        return "MSI", msi_files(model)
    return "", []


# ------------------------------------------------------------------ downloaden

def download(comp, log=print):
    """Downloadt wat er gevonden wordt. Geeft (aantal, status, map)."""
    src, files = find_files(comp)
    target = folder(comp)
    if not files:
        return 0, ("geen automatische bron — gebruik 'Online zoeken'" if not src
                   else f"{src}: niets gevonden voor '{comp['model']}' — pas het model aan of zoek online"), target
    os.makedirs(target, exist_ok=True)
    got = 0
    links = []
    for title, url, size in files:
        name = os.path.basename(urllib.parse.urlparse(url).path) or safe_name(title)
        if not name.lower().endswith(".pdf"):       # bv. een online gids: als snelkoppeling bewaren
            links.append((title, url))
            continue
        dest = os.path.join(target, name)
        if os.path.isfile(dest) and os.path.getsize(dest) > 0:
            got += 1
            continue
        try:
            log(f"  download {name} ({size})")
            data = _get(url, referer="https://www.msi.com/" if "msi.com" in url else "https://rog.asus.com/",
                        timeout=120)
            if not data.startswith(b"%PDF"):
                log(f"  {name}: geen PDF ontvangen, overgeslagen")
                continue
            with open(dest, "wb") as f:
                f.write(data)
            got += 1
        except Exception as e:
            log(f"  {name}: mislukt ({e})")
    for title, url in links:
        with open(os.path.join(target, safe_name(title) + ".url"), "w", encoding="utf-8") as f:
            f.write(f"[InternetShortcut]\nURL={url}\n")
        got += 1
    with open(os.path.join(target, "bron.txt"), "w", encoding="utf-8") as f:
        f.write(f"{comp['label']}\nBron: {src}\n" + "\n".join(f"- {t}: {u}" for t, u, _s in files))
    return got, f"{src}: {got} document(en)", target


def existing(comp):
    d = folder(comp)
    if not os.path.isdir(d):
        return 0
    return len([f for f in os.listdir(d) if f.lower().endswith((".pdf", ".url"))])
