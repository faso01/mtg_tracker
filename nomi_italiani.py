#!/usr/bin/env python3
"""
Nomi italiani delle carte, per cercarle nell'interfaccia anche in italiano.

Chiede a Scryfall tutte le stampe in italiano (circa 34.000, ~200 richieste da 175 carte,
un paio di minuti) e salva le coppie nome inglese / nome italiano in nomi_it.csv.gz.
Gira una volta a settimana su GitHub Actions (flusso nomi_italiani.yml), che carica il file
nella release "stato" del repository dei dati; archivio.py aggiorna lo scarica con il resto.

Uso:
  python nomi_italiani.py                  crea nomi_it.csv.gz
  python nomi_italiani.py --pubblica       e lo carica nel repository dei dati
"""
import argparse
import csv
import gzip
import time
from pathlib import Path

SEARCH_URL = "https://api.scryfall.com/cards/search"
HEADERS = {"User-Agent": "mtg_tracker/1.0", "Accept": "application/json"}
DELAY = 0.15          # Scryfall chiede 50-100 ms tra una richiesta e l'altra
OUT_FILE = "nomi_it.csv.gz"
SCRIPT_DIR = Path(__file__).resolve().parent


def log(msg):
    print(msg, flush=True)


def nome_italiano(card):
    """Nome stampato in italiano; per le carte a più facce, le facce unite da ' // '."""
    if card.get("printed_name"):
        return card["printed_name"]
    facce = [f.get("printed_name") for f in card.get("card_faces") or []]
    return " // ".join(facce) if facce and all(facce) else None


def coppie(cards):
    """{(nome inglese, nome italiano)} dalle carte di Scryfall in italiano."""
    out = set()
    for c in cards:
        en, it = c.get("name"), nome_italiano(c)
        if en and it and it.strip().lower() != en.strip().lower():
            out.add((en.strip(), it.strip()))
    return out


def pagine(get=None, sleep=time.sleep):
    """Tutte le stampe in italiano, una pagina alla volta."""
    if get is None:
        import requests
        session = requests.Session()
        session.headers.update(HEADERS)

        def get(url, params=None):
            for attempt in range(5):
                r = session.get(url, params=params, timeout=60)
                if r.status_code == 200:
                    return r.json()
                if r.status_code in (429, 500, 502, 503, 504):
                    sleep(5 * 2 ** attempt)
                    continue
                r.raise_for_status()
            r.raise_for_status()
    data = get(SEARCH_URL, {"q": "lang:it", "unique": "prints", "order": "name"})
    n = 0
    while True:
        n += 1
        yield data.get("data") or []
        if n % 50 == 0:
            log(f"  {n} pagine")
        if not data.get("has_more"):
            break
        sleep(DELAY)
        data = get(data["next_page"])


def salva(pairs, path):
    with gzip.open(path, "wt", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "name_it"])
        w.writerows(sorted(pairs))


def main():
    ap = argparse.ArgumentParser(description="Nomi italiani delle carte da Scryfall")
    ap.add_argument("--out", default=str(SCRIPT_DIR / OUT_FILE))
    ap.add_argument("--pubblica", action="store_true",
                    help="carica il file nella release 'stato' del repository dei dati")
    args = ap.parse_args()
    t0 = time.time()
    pairs, stampe = set(), 0
    for page in pagine():
        stampe += len(page)
        pairs |= coppie(page)
    if len(pairs) < 1000:   # qualcosa è cambiato in Scryfall: meglio non sostituire il file buono
        raise SystemExit(f"Solo {len(pairs)} nomi trovati su {stampe} stampe: file non salvato.")
    salva(pairs, args.out)
    log(f"{stampe} stampe in italiano, {len(pairs)} nomi diversi, in {time.time() - t0:.0f} s "
        f"-> {args.out}")
    if args.pubblica:
        import archivio
        archivio.ensure_release(archivio.DEFAULT_REPO, archivio.STATE_TAG,
                                "Stato della raccolta", "Stato e catalogo per la raccolta")
        archivio.upload(archivio.DEFAULT_REPO, archivio.STATE_TAG, [args.out])


if __name__ == "__main__":
    main()
