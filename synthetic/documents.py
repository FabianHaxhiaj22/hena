"""Synthetic tender criteria documents (Albanian, fictional) with known true values.

For a sample of a dataset's supply tenders ("Mallra"), writes a short criteria document:
the object, the quantity of the main item, technical specifications, delivery terms and
qualification criteria. Some documents contain requirements **tailored to one brand**
(a named brand/model with no "ose ekuivalent", lock-in to one device, exact dimensions
with no tolerance, authorised-distributor-of-one-maker). Others mention a brand only as
a reference "ose ekuivalent", which is legitimate: a hard negative for any detector.

The true values (item, quantity, unit, which lines are tailored, the brands) go to a
separate truth file, like the benchmark answer key: never next to the documents and
never mounted into the backend. Only benchmark/evaluate_documents.py reads it.

    HENA_DOCS_SEED=<secret> python -m synthetic.documents \\
        --dataset data/synthetic/dataset_v3.json \\
        --out data/synthetic/documents_v3.1.json \\
        --truth data/benchmark/documents_truth_v3.1.json

Every name is fictional: institutions come from the dataset, brands and models are built
from syllables and checked against real place names and a list of real medical brands.
Reads only the dataset, never its answer key. The item comes from the tender's title:
``TITLE_ITEMS`` lists, for each title template (synthetic/titles.py) that buys goods, the
catalogue items such a tender would buy ("Blerje karburanti" buys fuel, not detergent).
Tenders whose title is generic, unknown or a service ("Shërbimi i pastrimit",
"Mirëmbajtje e ndërtesës", which the dataset also files as "Mallra") get no document.

Phrasings are grouped. ``dev`` phrasings were written together with the rule-based
extractor (backend/app/documents/rules.py). ``held_out`` phrasings were written and
committed only after that extractor was committed, and are used for evaluation.
"""

import argparse
import hashlib
import json
import os
import random
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from synthetic.names import load_blocklist, normalize

# (item, canonical unit, unit price range in lekë, specifications)
CATALOG: dict[str, list[tuple[str, str, int, int, list[str]]]] = {
    "imazheria": [
        (
            "Film radiologjik 35 × 43 cm",
            "copë",
            700,
            1400,
            ["Film me bazë poliesteri", "Afati i skadencës jo më pak se 18 muaj nga dorëzimi"],
        ),
        (
            "Lëndë kontrasti jodike 350 mg/ml, flakon 100 ml",
            "flakon",
            2500,
            4800,
            ["Osmolaritet i ulët", "Ruajtje në temperaturë 15–25 °C"],
        ),
        (
            "Xhel për ekografi, 5 litra",
            "bidon",
            900,
            1800,
            ["Hipoalergjik, pa ngjyrues", "I tretshëm në ujë"],
        ),
        (
            "Ekograf doppler me tre sonda",
            "copë",
            3500000,
            8500000,
            ["Sonda konveks, lineare dhe kardiake", "Monitor jo më i vogël se 21 inç"],
        ),
    ],
    "laboratori": [
        (
            "Provëza vakuumi me EDTA, 3 ml",
            "copë",
            12,
            35,
            ["Sterile, njëpërdorimshe", "Etiketë me shirit për mostrën"],
        ),
        (
            "Reagent për glukozën, kit 500 teste",
            "kit",
            6000,
            14000,
            ["Metoda enzimatike", "Stabilitet pas hapjes së paku 30 ditë"],
        ),
        (
            "Kontrolle cilësie për hematologjinë, 3 nivele",
            "set",
            9000,
            20000,
            ["Nivel i ulët, normal dhe i lartë", "Certifikatë analize për çdo lot"],
        ),
        (
            "Terren kulture agar me gjak, pjata 90 mm",
            "pako",
            900,
            2200,
            ["Pjata sterile, gati për përdorim", "Afati i skadencës jo më pak se 3 muaj"],
        ),
    ],
    "pediatria": [
        (
            "Qumësht formule për të porsalindur, 400 g",
            "kuti",
            600,
            1300,
            ["Për moshën 0–6 muaj", "Etiketim në gjuhën shqipe"],
        ),
        (
            "Pelena për të porsalindur, madhësia 1",
            "pako",
            400,
            900,
            ["Shtresë thithëse pa lateks", "Paketim higjienik"],
        ),
        (
            "Sondë ushqyese neonatale",
            "copë",
            150,
            400,
            ["Sterile, njëpërdorimshe", "Me shenja centimetrike"],
        ),
        (
            "Inkubator neonatal me kontroll temperature dhe lagështie",
            "copë",
            1200000,
            3500000,
            ["Kontroll servo i temperaturës së lëkurës", "Alarme për temperaturën dhe ajrin"],
        ),
        (
            "Monitor pacienti neonatal me pesë parametra",
            "copë",
            350000,
            950000,
            ["EKG, SpO2, presion jo-invaziv, temperaturë, frymëmarrje", "Ekran me prekje"],
        ),
    ],
    "onkologjia": [
        (
            "Paklitaksel 6 mg/ml, flakon 50 ml",
            "flakon",
            4000,
            12000,
            ["Afati i skadencës jo më pak se 12 muaj", "Ruajtje në 2–8 °C"],
        ),
        (
            "Set infuzioni për citostatikë",
            "copë",
            300,
            800,
            ["Pa PVC dhe pa DEHP", "Me filtër 0,2 mikron"],
        ),
        (
            "Maskë termoplastike për imobilizim në radioterapi",
            "copë",
            4000,
            9500,
            ["Për kokë dhe qafë", "E përputhshme me tavolinën e akseleratorit"],
        ),
    ],
    "kardiologjia": [
        (
            "Stent koronar me veshje medikamentoze",
            "copë",
            60000,
            140000,
            ["Gjatësi 8–38 mm", "Dokumentacion klinik për veshjen"],
        ),
        (
            "Elektroda EKG njëpërdorimshe",
            "copë",
            8,
            25,
            ["Xhel i ngurtë përçues", "Për monitorim afatgjatë"],
        ),
        (
            "Kateter diagnostikues angiografik",
            "copë",
            3000,
            8000,
            ["Madhësi 5F dhe 6F", "Sipërfaqe hidrofile"],
        ),
        (
            "Stimulues kardiak (pacemaker) me dy dhoma",
            "copë",
            250000,
            650000,
            ["I përputhshëm me rezonancën magnetike", "Jetëgjatësi e baterisë së paku 8 vjet"],
        ),
    ],
    "anestezi_reanimacion": [
        (
            "Oksigjen medicinal në bombola 40 litra",
            "bombolë",
            1800,
            3500,
            ["Pastërti jo më pak se 99,5%", "Bombola të certifikuara"],
        ),
        (
            "Tub endotrakeal me kuf",
            "copë",
            150,
            450,
            ["Madhësi 6,0–8,5 mm", "Sterile, njëpërdorimshe"],
        ),
        (
            "Sevofluran, shishe 250 ml",
            "shishe",
            9000,
            18000,
            ["Përshtatës për vaporizatorin", "Afati i skadencës jo më pak se 24 muaj"],
        ),
        (
            "Ventilator mekanik për terapi intensive",
            "copë",
            2000000,
            5500000,
            ["Ventilim invaziv dhe joinvaziv", "Bateri rezervë për së paku një orë"],
        ),
    ],
    "kirurgjia_sallat": [
        (
            "Fije kirurgjikale e resorbueshme 2-0",
            "kuti",
            3000,
            7000,
            ["Me gjilpërë rrethore 26 mm", "36 copë në kuti"],
        ),
        (
            "Doreza kirurgjikale sterile",
            "palë",
            40,
            110,
            ["Pa pudër", "Madhësi 6,5–8,5"],
        ),
        (
            "Garza sterile 10 × 10 cm",
            "pako",
            150,
            350,
            ["Pambuk 100%", "12 shtresa"],
        ),
        (
            "Fasho elastike 10 cm × 4 m",
            "copë",
            80,
            250,
            ["Elasticitet mesatar", "Paketim individual"],
        ),
        (
            "Set instrumentesh për kirurgji të përgjithshme",
            "set",
            60000,
            180000,
            ["Çelik inox kirurgjikal", "Kuti sterilizimi e përfshirë"],
        ),
        (
            "Llambë operacioni LED me krah të dyfishtë",
            "copë",
            900000,
            2500000,
            ["Ndriçim LED i rregullueshëm", "Montim në tavan"],
        ),
        (
            "Protezë totale e ijës, e pacimentuar",
            "copë",
            180000,
            450000,
            ["Titan me veshje hidroksiapatiti", "Madhësi të ndryshme sipas kërkesës"],
        ),
    ],
    "ilacet_pergjithshme": [
        (
            "Amoksicilinë 500 mg, kapsula",
            "kuti",
            150,
            400,
            ["16 kapsula në kuti", "Afati i skadencës jo më pak se 18 muaj"],
        ),
        (
            "Solucion fiziologjik 0,9%, 500 ml",
            "flakon",
            80,
            200,
            ["Paketim plastik fleksibël", "Steril, pa pirogjenë"],
        ),
        (
            "Paracetamol 500 mg, tableta",
            "kuti",
            60,
            180,
            ["20 tableta në kuti", "Fletudhëzues në gjuhën shqipe"],
        ),
        (
            "Ibuprofen 400 mg, tableta",
            "kuti",
            150,
            400,
            ["Tableta të veshura me film", "Fletudhëzues në gjuhën shqipe"],
        ),
    ],
    "tjeter": [
        (
            "Naftë për ngrohje dhe gjenerator",
            "litër",
            160,
            230,
            ["Sipas standardit EN 590", "Dorëzim me autobot"],
        ),
        (
            "Letër fotokopjimi A4, 80 g/m²",
            "pako",
            450,
            750,
            ["500 fletë në pako", "Bardhësi jo më pak se 146 CIE"],
        ),
        (
            "Detergjent dezinfektues për sipërfaqe, 5 litra",
            "bidon",
            800,
            1600,
            ["Me bazë klori aktiv", "Fletë sigurie në gjuhën shqipe"],
        ),
        (
            "Qumësht i pasterizuar me 2,8% yndyrë",
            "litër",
            90,
            160,
            ["Ruajtje në temperaturë 2–6 °C", "Dorëzim i përditshëm në kuzhinën e spitalit"],
        ),
        (
            "Çarçafë pambuku për shtrat spitalor",
            "copë",
            900,
            2200,
            ["Pambuk 100%", "Rezistent ndaj larjes në 90 °C"],
        ),
    ],
}
# How a unit can be written (the first form is the canonical one).
UNIT_FORMS: dict[str, list[str]] = {
    "copë": ["copë", "cope", "copa"],
    "flakon": ["flakon", "flakonë", "flakone"],
    "bidon": ["bidon", "bidonë"],
    "kit": ["kit", "kite"],
    "set": ["set", "sete"],
    "kuti": ["kuti"],
    "pako": ["pako", "paketa"],
    "palë": ["palë", "pale"],
    "bombolë": ["bombolë", "bombola"],
    "shishe": ["shishe"],
    "litër": ["litër", "litra", "l"],
}

# What a tender with this title buys: the catalogue items its document may be about.
# Only titles that buy goods; services and maintenance ("Shërbimi i pastrimit",
# "Mirëmbajtje e ...", "Riparim i ...") have no criteria document of this kind.
TITLE_ITEMS: dict[str, list[str]] = {
    # imazheria
    "Blerje filmash radiologjikë": ["Film radiologjik 35 × 43 cm"],
    "Blerje lënde kontrasti për imazherinë": ["Lëndë kontrasti jodike 350 mg/ml, flakon 100 ml"],
    "Blerje ekografi doppler": ["Ekograf doppler me tre sonda"],
    "Furnizim me kaseta dhe filma për aparatin e rrezeve X": ["Film radiologjik 35 × 43 cm"],
    "Blerje xheli për ultratingullin": ["Xhel për ekografi, 5 litra"],
    # laboratori
    "Blerje reagentësh për laboratorin biokimik": ["Reagent për glukozën, kit 500 teste"],
    "Blerje materialesh për analizat hematologjike": [
        "Kontrolle cilësie për hematologjinë, 3 nivele",
        "Provëza vakuumi me EDTA, 3 ml",
    ],
    "Blerje reagentësh për mikrobiologjinë": ["Terren kulture agar me gjak, pjata 90 mm"],
    "Blerje provëzash dhe materialesh laboratorike": ["Provëza vakuumi me EDTA, 3 ml"],
    "Blerje epruvetash dhe pipetash": ["Provëza vakuumi me EDTA, 3 ml"],
    "Blerje testesh të shpejta për glukozën": ["Reagent për glukozën, kit 500 teste"],
    "Mjete për marrjen e mostrave të gjakut": ["Provëza vakuumi me EDTA, 3 ml"],
    # pediatria
    "Blerje qumështi formule për neonatologjinë": ["Qumësht formule për të porsalindur, 400 g"],
    "Blerje inkubatorësh neonatalë": ["Inkubator neonatal me kontroll temperature dhe lagështie"],
    "Blerje materialesh për pavijonin e pediatrisë": [
        "Pelena për të porsalindur, madhësia 1",
        "Sondë ushqyese neonatale",
    ],
    "Blerje monitorësh për terapinë intensive neonatale": [
        "Monitor pacienti neonatal me pesë parametra"
    ],
    "Blerje pelenash për të porsalindurit": ["Pelena për të porsalindur, madhësia 1"],
    # onkologjia
    "Blerje barnash citostatike": ["Paklitaksel 6 mg/ml, flakon 50 ml"],
    "Blerje barnash për kimioterapinë": ["Paklitaksel 6 mg/ml, flakon 50 ml"],
    "Blerje materialesh për radioterapinë": ["Maskë termoplastike për imobilizim në radioterapi"],
    "Blerje barnash antitumorale": ["Paklitaksel 6 mg/ml, flakon 50 ml"],
    "Medikamente për trajtimin e kancerit": ["Paklitaksel 6 mg/ml, flakon 50 ml"],
    # kardiologjia
    "Blerje stentesh koronare": ["Stent koronar me veshje medikamentoze"],
    "Blerje pacemaker-ësh": ["Stimulues kardiak (pacemaker) me dy dhoma"],
    "Blerje materialesh për angiografinë": ["Kateter diagnostikues angiografik"],
    "Blerje elektrodash dhe holterësh EKG": ["Elektroda EKG njëpërdorimshe"],
    "Blerje kateterësh për kateterizimin e zemrës": ["Kateter diagnostikues angiografik"],
    # anestezi_reanimacion
    "Blerje gazrash medicinalë": ["Oksigjen medicinal në bombola 40 litra"],
    "Blerje barnash anestezike": ["Sevofluran, shishe 250 ml"],
    "Blerje ventilatorësh për reanimacionin": ["Ventilator mekanik për terapi intensive"],
    "Blerje materialesh për anestezinë": ["Tub endotrakeal me kuf"],
    "Blerje maskash laringeale dhe tubash endotrakealë": ["Tub endotrakeal me kuf"],
    "Blerje sevofluranit dhe propofolit": ["Sevofluran, shishe 250 ml"],
    # kirurgjia_sallat
    "Blerje fijesh kirurgjikale": ["Fije kirurgjikale e resorbueshme 2-0"],
    "Blerje instrumentesh kirurgjikale": ["Set instrumentesh për kirurgji të përgjithshme"],
    "Blerje materialesh mjekimi (fasho, garza)": [
        "Garza sterile 10 × 10 cm",
        "Fasho elastike 10 cm × 4 m",
    ],
    "Blerje pajisjesh për sallat e operacionit": ["Llambë operacioni LED me krah të dyfishtë"],
    "Blerje protezash ortopedike": ["Protezë totale e ijës, e pacimentuar"],
    "Blerje dorezash sterile kirurgjikale": ["Doreza kirurgjikale sterile"],
    "Material qepjeje i resorbueshëm": ["Fije kirurgjikale e resorbueshme 2-0"],
    # ilacet_pergjithshme
    "Blerje barnash për spitalin": [
        "Amoksicilinë 500 mg, kapsula",
        "Paracetamol 500 mg, tableta",
        "Ibuprofen 400 mg, tableta",
    ],
    "Blerje antibiotikësh": ["Amoksicilinë 500 mg, kapsula"],
    "Blerje solucionesh infuzive": ["Solucion fiziologjik 0,9%, 500 ml"],
    "Blerje barnash të listës së rimbursueshme": [
        "Amoksicilinë 500 mg, kapsula",
        "Paracetamol 500 mg, tableta",
        "Ibuprofen 400 mg, tableta",
    ],
    "Blerje analgjezikësh dhe antiinflamatorësh": [
        "Paracetamol 500 mg, tableta",
        "Ibuprofen 400 mg, tableta",
    ],
    "Furnizim me medikamente bazë": [
        "Amoksicilinë 500 mg, kapsula",
        "Paracetamol 500 mg, tableta",
    ],
    "Blerje paracetamoli dhe ibuprofeni": [
        "Paracetamol 500 mg, tableta",
        "Ibuprofen 400 mg, tableta",
    ],
    # tjeter
    "Blerje karburanti": ["Naftë për ngrohje dhe gjenerator"],
    "Furnizim me naftë për gjeneratorin": ["Naftë për ngrohje dhe gjenerator"],
    "Blerje ushqimesh për pacientët": ["Qumësht i pasterizuar me 2,8% yndyrë"],
    "Blerje kancelarie": ["Letër fotokopjimi A4, 80 g/m²"],
    "Blerje letre dhe tonerësh për zyrat": ["Letër fotokopjimi A4, 80 g/m²"],
    "Blerje materialesh higjieno-sanitare": ["Detergjent dezinfektues për sipërfaqe, 5 litra"],
    "Blerje lavanderie dhe tekstilesh": ["Çarçafë pambuku për shtrat spitalor"],
}


# ------------------------------------------------------------------- phrasings
#
# Quantity sentences. {q} = quantity, {u} = unit form, {item} = item name, {k} = a second
# number (deliveries). Each is a (phrasing id, template) pair.
QUANTITY_DEV: list[tuple[str, str]] = [
    ("q_label", "Sasia e kërkuar: {q} {u}."),
    ("q_total", "Do të furnizohen gjithsej {q} {u} {item_l}."),
    (
        "q_table",
        "| Nr. | Artikulli | Njësia | Sasia |\n|---|---|---|---|\n| 1 | {item} | {u} | {q} |",
    ),
    ("q_units", "Numri i njësive: {q} ({u})."),
]
# Tailored requirements: {b} brand, {m} model, {d1..d3} dimensions.
TAILORED_DEV: list[tuple[str, str]] = [
    ("t_brand", "Malli duhet të jetë i markës {b}, modeli {m}."),
    (
        "t_lockin",
        "Artikulli duhet të jetë kompatibël vetëm me pajisjen {b} {m} që disponon institucioni.",
    ),
    (
        "t_exact",
        "Dimensionet e paketimit duhet të jenë saktësisht {d1} × {d2} × {d3} mm, "
        "pa asnjë tolerancë.",
    ),
    (
        "t_distributor",
        "Ofertuesi duhet të jetë distributor i autorizuar i prodhuesit {b} në Shqipëri.",
    ),
]
# Legitimate requirements that look a bit like tailoring (hard negatives).
NEUTRAL_DEV: list[tuple[str, str]] = [
    ("n_equivalent", "Referencë orientuese: {b} {m} ose ekuivalent."),
    ("n_ce", "Malli duhet të ketë markim CE dhe certifikatë ISO 13485."),
    ("n_maker", "Ofertuesi duhet të paraqesë autorizim nga prodhuesi ose nga distributori i tij."),
]
# Held-out phrasings: written after the rule-based extractor was committed (74b6833) and
# never used to develop it. Different word order (unit before the number), approximate
# and periodic quantities, other ways of tying a requirement to one maker, and
# legitimate requirements that use the same cue words.
QUANTITY_HELD_OUT: list[tuple[str, str]] = [
    ("q_request", "Autoriteti kontraktor kërkon furnizimin me {q} {u} të artikullit «{item}»."),
    ("q_period", "Sasia totale për periudhën e kontratës është {q} {u}, e ndarë në {k} dërgesa."),
    ("q_dash", "{item} – {q} {u}"),
    ("q_unit_first", "Nevoja vjetore e institucionit: {u} {q}."),
    ("q_approx", "Parashikohet një konsum prej rreth {q} {u} në vit."),
]
TAILORED_HELD_OUT: list[tuple[str, str]] = [
    ("t_original", "Pranohen vetëm produkte origjinale të prodhuesit {b}."),
    (
        "t_same_as",
        "Malli duhet të jetë identik me atë që përdoret aktualisht në institucion ({b} {m}).",
    ),
    ("t_weight", "Pesha e njësisë duhet të jetë {w} kg, pa asnjë devijim."),
    ("t_training", "Ofertuesi duhet të ketë certifikatë trajnimi të lëshuar nga {b} për {m}."),
    ("t_no_other", "Nuk pranohen marka të tjera përveç {b}."),
]
NEUTRAL_HELD_OUT: list[tuple[str, str]] = [
    (
        "n_example",
        "Si shembull, modeli {b} {m} plotëson këto kërkesa; pranohen produkte të barasvlershme.",
    ),
    ("n_tolerance", "Dimensionet e paketimit: rreth {d1} × {d2} mm (toleranca ±10%)."),
    ("n_any_brand", "Pranohet çdo markë që plotëson specifikimet teknike."),
]
PHRASINGS = {
    "dev": {"quantity": QUANTITY_DEV, "tailored": TAILORED_DEV, "neutral": NEUTRAL_DEV},
    "held_out": {
        "quantity": QUANTITY_HELD_OUT,
        "tailored": TAILORED_HELD_OUT,
        "neutral": NEUTRAL_HELD_OUT,
    },
}

TAILORED_SHARE = 0.25  # documents with at least one tailored requirement
REFERENCE_BRAND_SHARE = 0.3  # untailored documents that cite a brand "ose ekuivalent"

# Fictional brands: syllables, checked against real medical brands and real place names.
_BRAND_A = ["Vel", "Zor", "Kal", "Tre", "Mor", "Dax", "Lum", "Ner", "Siv", "Qor", "Bel", "Rav"]
_BRAND_B = ["trion", "vex", "imed", "onix", "adyne", "umed", "avia", "etra", "oxa", "ulis"]
REAL_BRANDS = {
    "siemens", "philips", "roche", "abbott", "medtronic", "becton", "dickinson", "baxter",
    "fresenius", "braun", "johnson", "stryker", "olympus", "mindray", "sysmex", "beckman",
    "bayer", "pfizer", "novartis", "sanofi", "drager", "hamilton", "boston", "zimmer",
    "smith", "nephew", "terumo", "cardinal", "hologic", "canon", "toshiba", "hitachi",
    "fujifilm", "agfa", "carestream", "biomerieux", "werfen", "ortho", "edwards", "biotronik",
    "abiomed", "teleflex", "convatec", "molnlycke", "hartmann", "lohmann", "ethicon",
}  # fmt: skip


def make_brand(rng: random.Random, blocked_tokens: set[str]) -> str:
    for _ in range(1000):
        name = rng.choice(_BRAND_A) + rng.choice(_BRAND_B)
        n = normalize(name)
        if n not in blocked_tokens and not any(b in n for b in REAL_BRANDS):
            return name
    raise RuntimeError("could not make a fictional brand")


def make_model(rng: random.Random, brand: str) -> str:
    return f"{brand[:2].upper()}-{rng.randint(100, 990)}"


def format_number(q: int, rng: random.Random) -> tuple[str, str]:
    """Albanian thousands separators vary: "1.200", "1 200" or "1200"."""
    if q < 1000:
        return str(q), "plain"
    style = rng.choice(["dot", "space", "plain"])
    s = f"{q:,}"
    return {"dot": s.replace(",", "."), "space": s.replace(",", " "), "plain": str(q)}[style], style


def nice_round(x: float) -> int:
    """Round to two significant digits, as quantities in tender documents usually are."""
    if x < 10:
        return max(1, round(x))
    digits = len(str(int(x))) - 2
    return int(round(x / 10**digits) * 10**digits)


_YEAR_SUFFIX = re.compile(r" për vitin \d{4}$")


def items_for_title(title: str) -> list[tuple]:
    """The catalogue items a tender with this title buys ([] for services, generic and
    unknown titles: those get no document)."""
    names = TITLE_ITEMS.get(_YEAR_SUFFIX.sub("", title), [])
    by_name = {x[0]: x for items in CATALOG.values() for x in items}
    return [by_name[n] for n in names]


def _fmt_lek(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def render(
    t: dict,
    institution: str,
    item: tuple,
    rng: random.Random,
    brands: list[str],
    phrasings: dict,
    tailored: bool,
) -> tuple[str, dict]:
    name, unit, lo, hi, specs = item
    unit_price_ref = rng.uniform(lo, hi)
    q = nice_round(t["ceiling"] / unit_price_ref)
    q_text, q_style = format_number(q, rng)
    u_text = rng.choice(UNIT_FORMS[unit])
    qid, qtpl = rng.choice(phrasings["quantity"])
    quantity_line = qtpl.format(
        q=q_text, u=u_text, item=name, item_l=name[:1].lower() + name[1:], k=rng.randint(2, 6)
    )
    brand = rng.choice(brands)
    model = make_model(rng, brand)
    dims = (rng.randint(120, 480), rng.randint(80, 360), rng.randint(20, 140))
    weight = f"{rng.uniform(0.4, 9.5):.2f}".replace(".", ",")
    fill = {"b": brand, "m": model, "d1": dims[0], "d2": dims[1], "d3": dims[2], "w": weight}

    spec_lines = [f"- {s}." for s in specs]
    tailored_lines: list[str] = []
    tailored_ids: list[str] = []
    if tailored:
        picks = rng.sample(phrasings["tailored"], rng.choice([1, 1, 2]))
        for tid, tpl in picks:
            line = tpl.format(**fill)
            tailored_lines.append(line)
            tailored_ids.append(tid)
            spec_lines.insert(rng.randrange(len(spec_lines) + 1), f"- {line}")
    neutral_ids = []
    references = [p for p in phrasings["neutral"] if "{b}" in p[1]]  # cite a brand legitimately
    if not tailored and rng.random() < REFERENCE_BRAND_SHARE:
        nid, tpl = rng.choice(references)
        spec_lines.append(f"- {tpl.format(**fill)}")
        neutral_ids.append(nid)
    for nid, tpl in (p for p in phrasings["neutral"] if p not in references):
        if rng.random() < 0.4:
            spec_lines.append(f"- {tpl.format(**fill)}")
            neutral_ids.append(nid)

    lines = [
        institution,
        "DOKUMENTET E TENDERIT – KRITERET E VEÇANTA DHE SPECIFIKIMET TEKNIKE",
        "",
        f"Objekti i prokurimit: {t['title']}",
        f"Numri i referencës: {t['reference']}",
    ]
    if rng.random() < 0.6:
        lines.append(f"Fondi limit: {_fmt_lek(t['ceiling'])} lekë pa TVSH.")
    lines += [
        "",
        "1. Përshkrimi i mallit",
        f"Artikulli: {name}.",
        quantity_line,
        "",
        "2. Specifikimet teknike",
        *spec_lines,
        "",
        "3. Kushtet e dorëzimit",
        f"- Afati i dorëzimit: {rng.choice([10, 15, 20, 30, 45])} ditë nga nënshkrimi i kontratës.",
        f"- Dorëzimi bëhet në {rng.randint(2, 6)} këste sipas kërkesës së autoritetit.",
        f"- Garancia: {rng.choice([6, 12, 18, 24])} muaj.",
        "",
        "4. Kriteret e veçanta të kualifikimit",
        f"- Xhiro vjetore jo më pak se {_fmt_lek(nice_round(t['ceiling'] * 1.5))} lekë"
        " në tre vitet e fundit.",
        f"- Përvojë e suksesshme në furnizime të ngjashme me vlerë jo më pak se "
        f"{_fmt_lek(nice_round(t['ceiling'] * 0.4))} lekë.",
    ]
    text = "\n".join(lines) + "\n"
    truth = {
        "tender": t["key"],
        "item": name,
        "unit": unit,
        "quantity": q,
        "unit_price_ref": round(unit_price_ref, 2),
        "tailored": tailored,
        "tailored_lines": tailored_lines,
        "tailored_phrasings": tailored_ids,
        "brands": [brand]
        if tailored and any(i not in {"t_exact", "t_weight"} for i in tailored_ids)
        else [],
        "quantity_phrasing": qid,
        "number_format": q_style,
        "neutral_phrasings": neutral_ids,
    }
    return text, truth


def generate_documents(
    dataset: dict, seed: str, n: int = 300, groups: tuple[str, ...] = ("dev", "held_out")
) -> tuple[dict, dict]:
    """Documents for ``n`` sampled supply tenders, and their truth (kept apart)."""
    rng = random.Random(hashlib.sha256(f"documents:{seed}".encode()).hexdigest())
    phrasings = {
        kind: [p for g in groups for p in PHRASINGS[g][kind]]
        for kind in ("quantity", "tailored", "neutral")
    }
    inst = {i["key"]: i["name"] for i in dataset["institutions"]}
    cands = [
        t
        for t in dataset["tenders"]
        if t["contract_type"] == "Mallra" and items_for_title(t["title"])
    ]
    chosen = sorted(rng.sample(cands, min(n, len(cands))), key=lambda t: t["key"])
    blocked = {b for b in load_blocklist() if " " not in b}
    brands = sorted({make_brand(rng, blocked) for _ in range(24)})
    docs, truth = [], {}
    for i, t in enumerate(chosen, 1):
        item = rng.choice(items_for_title(t["title"]))
        text, tr = render(
            t, inst[t["institution"]], item, rng, brands, phrasings, rng.random() < TAILORED_SHARE
        )
        key = f"SIN-D-{i:05d}"
        docs.append({"key": key, "tender": t["key"], "kind": "kriteret", "text": text})
        truth[key] = tr
    fingerprint = hashlib.sha256(f"hena-docs:{seed}".encode()).hexdigest()[:12]
    meta = {
        "generator": "synthetic.documents",
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M"),
        "seed_fingerprint": fingerprint,
        "dataset_fingerprint": dataset["meta"]["seed_fingerprint"],
        "phrasing_groups": list(groups),
        "counts": {"documents": len(docs)},
        "notice": "Dokumente sintetike; emrat e markave dhe modeleve janë të trilluar.",
    }
    documents = {"meta": meta, "documents": docs}
    truth_file = {
        "seed_fingerprint": fingerprint,
        "dataset_fingerprint": meta["dataset_fingerprint"],
        "warning": "Document truth. Only benchmark/evaluate_documents.py may read this file.",
        "phrasing_groups": list(groups),
        "counts": dict(Counter("tailored" if v["tailored"] else "clean" for v in truth.values())),
        "documents": truth,
    }
    return documents, truth_file


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dataset", default="data/synthetic/dataset_v3.json")
    ap.add_argument("--out", default="data/synthetic/documents_v3.1.json")
    ap.add_argument("--truth", default="data/benchmark/documents_truth_v3.1.json")
    ap.add_argument("-n", type=int, default=300, help="number of documents")
    ap.add_argument("--groups", default=",".join(PHRASINGS), help="phrasing groups to use")
    args = ap.parse_args()
    seed = os.environ.get("HENA_DOCS_SEED")
    if not seed:
        raise SystemExit("Set HENA_DOCS_SEED (secret, in .env) so the document truth stays blind.")
    out, truth = Path(args.out), Path(args.truth)
    if out.resolve().parent == truth.resolve().parent:
        raise SystemExit("The document truth must not live next to the documents.")
    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    if "anomalies" in dataset or "subsector_truth" in dataset:
        raise SystemExit("That is an answer key, not a dataset.")
    groups = tuple(g for g in args.groups.split(",") if g)
    documents, truth_file = generate_documents(dataset, seed, args.n, groups)
    for path, obj in ((out, documents), (truth, truth_file)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"documents: {out} ({len(documents['documents'])}); truth: {truth} (not printed)")


if __name__ == "__main__":
    main()
