"""Build synthetic/real_names_blocklist.txt: real names that synthetic data must never use.

Contains Albanian (and Kosovar) municipality/city names and the names of real
contracting authorities (public institutions) found in the locally cached sources.
Company names are deliberately NOT included: some are natural persons (sole traders),
so they never enter the repository; tests compare against them only when the local
raw files exist.

Usage: python -m hena_pipeline.blocklist data/raw synthetic/real_names_blocklist.txt
"""

import csv
import gzip
import json
import re
import sys
from pathlib import Path

from hena_pipeline.clean import clean_text, normalize_name

# Keep only names that are clearly institutions (hospital, municipality, ministry, ...).
# Anything without such a marker is dropped, so no person-like string is committed.
INSTITUTION = re.compile(
    r"spital|shendet|bashki|ministri|drejtori|agjenci|institut|universitet|shkoll|qend|"
    r"fond|autoritet|komun|prefektur|kopsht|gjykat|prokurori|polici|ujesjell|njesi|enti|"
    r"zyr|kuvend|keshill|operator|ndermarrj|komand|regjiment|garnizon|akademi|teat|muze|"
    r"bibliotek|arkiv|inspektorat|dogan|tatim|posta|radio|kombetar|rajonal|repart|brigad|"
    r"depart|sherbim|kolegj|klinik|laborator|konvikt|qarku|komision|kontroll|zjarr|burg|"
    r"vuajt|paraburg|federat|rezerv|aeroport|stacion|uzin|kombinat|park"
)

PLACES = """Belsh Berat Bulqizë Cërrik Delvinë Devoll Dibër Divjakë Dropull Durrës Elbasan Fier
Finiq Fushë-Arrëz Gjirokastër Gramsh Has Himarë Kamëz Kavajë Këlcyrë Klos Kolonjë Konispol
Korçë Krujë Kuçovë Kukës Kurbin Lezhë Libohovë Librazhd Lushnjë Maliq Mallakastër Mat Memaliaj
Mirditë Patos Peqin Përmet Pogradec Poliçan Prrenjas Pukë Pustec Roskovec Rrogozhinë Sarandë
Selenicë Shijak Shkodër Skrapar Tepelenë Tiranë Tropojë Vlorë Vorë Laç Ersekë Burrel Peshkopi
Rrëshen Krumë Ballsh Orikum Bilisht Çorovodë Koplik Fushë-Krujë Sukth Mamurras Lac Tirana Durrësi
Shkodra Vlora Korça Elbasani Fieri Berati Lushnja Kavaja Pogradeci Saranda Gjirokastra Kukësi
Lezha Kruja Peshkopia Prishtinë Prizren Pejë Gjakovë Ferizaj Mitrovicë Gjilan Tetovë Shkup
Ulqin Struga Dibra""".split()  # noqa: SIM905 (readable word list)
MULTIWORD_PLACES = ["Malësi e Madhe", "Vau i Dejës", "Bajram Curri", "Fushë Arrëz", "Fushë Krujë"]


def institution_names(raw: Path) -> set[str]:
    names: set[str] = set()
    csv.field_size_limit(10**8)
    m = raw / "mendeley_nfhtfwn5nk" / "AL_pp_sanctions_data.csv.gz"
    if m.exists():
        with gzip.open(m, "rt", encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if (n := clean_text(r["buyer_name"])) and INSTITUTION.search(
                    normalize_name(n) or ""
                ):
                    names.add(n)
    k = raw / "kpp_ocds" / "full.jsonl.gz"
    if k.exists():
        with gzip.open(k, "rt", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                pe = (json.loads(line).get("tender") or {}).get("procuringEntity") or {}
                n = clean_text(pe.get("name"))
                if n and INSTITUTION.search(normalize_name(n) or ""):
                    names.add(n)
    return names


def main(argv: list[str]) -> None:
    raw, out = Path(argv[0]), Path(argv[1])
    inst = sorted(institution_names(raw), key=str.lower)
    lines = [
        "# Real names that synthetic Hëna data must never use (checked by tests).",
        "# Places: Albanian/Kosovar municipalities and towns. Institutions: real contracting",
        "# authorities (public bodies) from the Mendeley dataset (DOI 10.17632/nfhtfwn5nk.2,",
        "# CC BY-NC-SA 4.0) and KPP OCDS (CC BY 4.0). No company or person names.",
        "# Regenerate:",
        "#   python -m hena_pipeline.blocklist data/raw synthetic/real_names_blocklist.txt",
        *PLACES,
        *MULTIWORD_PLACES,
        *inst,
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {out}: {len(PLACES) + len(MULTIWORD_PLACES)} places, {len(inst)} institutions")


if __name__ == "__main__":
    main(sys.argv[1:])
