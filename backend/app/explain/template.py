"""The template explanation: fixed Albanian sentences filled only with facts."""

DISCLAIMER = "Rezultati tregon sinjale rreziku, jo provë korrupsioni."


def lek(v: float | None) -> str:
    return "–" if v is None else f"{round(v):,}".replace(",", ".") + " lekë"


def num(v: float | None) -> str:
    if v is None:
        return "–"
    return f"{v:,.0f}".replace(",", ".") if float(v).is_integer() else f"{v:.2f}".replace(".", ",")


def pct(v: float) -> str:
    """Whole percent, but one decimal near 100% so 99.75% is not shown as 100%."""
    p = v * 100
    if 99.5 <= p < 100:
        return f"{p:.1f}%".replace(".", ",")
    return f"{p:.0f}%"


def paragraphs(f: dict) -> list[str]:
    t = f["tender"]
    out = []
    first = f"Tenderi «{t['title']}»"
    if t.get("institution"):
        first += f" i {t['institution']}"
    if t.get("procedure"):
        first += f" ({t['procedure'].lower()})"
    if t.get("winner") and t.get("winning_bid") is not None:
        first += f" u fitua nga {t['winner']} me {lek(t['winning_bid'])}"
        if t.get("ceiling"):
            first += (
                f", {pct(t['winning_bid'] / t['ceiling'])} e fondit limit ({lek(t['ceiling'])})"
            )
    first += "."
    if t.get("num_bidders"):
        first += (
            " Ofertoi vetëm një kompani."
            if t["num_bidders"] == 1
            else f" Ofertuan {t['num_bidders']} kompani."
        )
    out.append(first)

    risk = f.get("risk")
    if risk:
        where = (
            f"mes të gjithë tenderëve dhe brenda nënsektorit {risk['subsector']}"
            if risk.get("ranking") == "overall_and_subsector"
            else f"brenda nënsektorit {risk['subsector']}"
        )
        text = (
            f"Modeli i rrezikut i jep {risk['score']} pikë nga 100. Kjo është një renditje "
            f"{where}: sa më afër 100, aq më shumë sinjale rreziku ka tenderi krahasuar me "
            f"të tjerët."
        )
        reasons = [r for r in risk["reasons"] if r["kind"] != "none"]
        if reasons:
            items = [
                r["label"] + (f" ({r['display']})" if r.get("display") else "") for r in reasons
            ]
            text += " Arsyet kryesore: " + "; ".join(items) + "."
        else:
            text += " Modeli nuk gjeti asnjë sinjal rreziku për këtë tender."
        out.append(text)
    else:
        out.append("Modeli i rrezikut nuk është llogaritur ende për këtë tender.")

    net = f.get("network") or {}
    net_text = []
    if net.get("rotation"):
        partner = f" me {net['rotation_partner']}" if net.get("rotation_partner") else ""
        net_text.append(
            f"Fituesi duket se fiton me radhë{partner} te ky institucion (rotacion i mundshëm)."
        )
    if net.get("shared_owner_cobid"):
        net_text.append("Në këtë tender ofertuan kompani që kanë një pronar të përbashkët.")
    if net.get("buyer_hhi") is not None and net["buyer_hhi"] >= 0.25:
        net_text.append(
            f"Shpenzimet e institucionit janë të përqendruara te pak furnitorë "
            f"(HHI {num(net['buyer_hhi'])})."
        )
    if f.get("appeals_upheld"):
        net_text.append(f"KPP ka pranuar {f['appeals_upheld']} ankesë për këtë tender.")
    if net_text:
        out.append(" ".join(net_text))

    doc = f.get("document")
    if doc:
        d = []
        if doc.get("quantity") is not None:
            item = f" «{doc['item']}»" if doc.get("item") else ""
            d.append(
                f"Sipas dokumentit të kritereve kërkohen {num(doc['quantity'])} "
                f"{doc.get('unit') or 'njësi'}{item}."
            )
            if doc.get("unit_price") is not None:
                d.append(
                    f"Çmimi për njësi (oferta fituese / sasia) del rreth {lek(doc['unit_price'])}."
                )
        if doc.get("tailored"):
            n = len(doc["tailored"])
            quoted = "; ".join(f"«{r['text'].rstrip('.')}»" for r in doc["tailored"])
            d.append(
                f"Dokumenti ka {n} kërkesë që duket e përshtatur për një furnitor të vetëm: "
                f"{quoted}."
                if n == 1
                else f"Dokumenti ka {n} kërkesa që duken të përshtatura për një furnitor të "
                f"vetëm: {quoted}."
            )
        elif doc.get("quantity") is not None:
            d.append("Nuk u gjet asnjë kërkesë e përshtatur për një markë të vetme.")
        if d:
            out.append(" ".join(d))

    clf = f.get("classifier")
    if clf and risk and clf["subsector"] != risk["subsector"]:
        out.append(
            f"Klasifikuesi i titujve e vendos këtë tender te {clf['subsector']} "
            f"({pct(clf['confidence'] or 0)} siguri), ndërsa rregullat te {risk['subsector']}."
        )
    return out


def render(facts: dict) -> list[str]:
    return [*paragraphs(facts), DISCLAIMER]
