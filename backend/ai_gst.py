"""Round 28 Phase 3: GST suggestions for AI entries - rate, CGST/SGST vs IGST, ITC eligibility (Sec 17(5)), HSN/SAC, reverse charge. User confirms."""
import re

BLOCKED = [(r"\b(food|meal|restaurant|catering|zomato|swiggy|canteen|beverage|outdoor catering)\b", "Food and beverages - ITC blocked under Sec 17(5)(b)"),
           (r"\b(club|membership|gym|fitness|health ?club)\b", "Club / health and fitness membership - ITC blocked under Sec 17(5)(b)"),
           (r"\b(motor ?car|car hire|cab|taxi|uber|ola|vehicle insurance|car insurance)\b", "Motor vehicles / car hire - ITC blocked under Sec 17(5)(a)/(b) unless used for transport business"),
           (r"\b(beauty|cosmetic|plastic surgery|life insurance|health insurance|mediclaim)\b", "Personal services / insurance - ITC blocked under Sec 17(5)(b)"),
           (r"\b(gift|diwali gift|free sample)\b", "Gifts and free samples - ITC blocked under Sec 17(5)(h)"),
           (r"\b(travel|holiday|tour package|leave travel)\b", "Travel benefits to employees - ITC blocked under Sec 17(5)(b)"),
           (r"\b(construction|civil work|building work)\b", "Works contract / construction of immovable property - ITC blocked under Sec 17(5)(c)/(d)")]
RCM = [(r"\b(gta|goods transport|transporter|lorry|freight|truck hire)\b", "Goods Transport Agency services - reverse charge (Notification 13/2017) unless the GTA charges 12% forward"),
       (r"\b(advocate|legal fee|lawyer|law firm)\b", "Legal services by an advocate - reverse charge"),
       (r"\b(security service|security guard)\b", "Security services by a non-body-corporate - reverse charge"),
       (r"\b(director sitting fee|director remuneration|sitting fee)\b", "Director's fees - reverse charge"),
       (r"\b(sponsorship)\b", "Sponsorship services - reverse charge"),
       (r"\b(rent|renting)\b.*\b(unregistered)\b", "Renting by an unregistered person to a registered person - reverse charge")]
SAC = [(r"\b(rent|renting|lease)\b", "997212"), (r"\b(legal|advocate)\b", "998211"), (r"\b(audit|accounting|ca fee|chartered)\b", "998221"),
       (r"\b(freight|transport|gta)\b", "996511"), (r"\b(telephone|mobile|internet|broadband)\b", "998422"), (r"\b(electricity)\b", "-"),
       (r"\b(repair|maintenance)\b", "998719"), (r"\b(advertis|marketing)\b", "998361"), (r"\b(software|saas|subscription)\b", "997331"),
       (r"\b(courier)\b", "996812"), (r"\b(hotel|lodging)\b", "996311"), (r"\b(consult)\b", "998311")]
EXEMPT = r"\b(electricity|salary|wages|interest|bank charges? on loan|petrol|diesel|fuel)\b"


def _state(g):
    g = (g or "").strip().upper()
    return g[:2] if re.fullmatch(r"\d{2}[A-Z0-9]{13}", g) else ""


def suggest(t: dict, plan: dict, owner: dict, owner_state: str = "") -> dict:
    typ = plan.get("voucher_type")
    text = " ".join(str(t.get(k) or "") for k in ("narration", "account_ledger", "party", "summary")).lower()
    taxable, tax = plan.get("taxable") or 0, plan.get("tax") or 0
    party_g = t.get("party_gstin") or (t.get("seller_gstin") if typ != "sales" else t.get("buyer_gstin")) or ""
    mine, theirs = _state(owner.get("gstin")) or (owner_state or "")[:2], _state(party_g)
    notes = []
    if mine and theirs:
        supply = "inter" if mine != theirs else "intra"
        notes.append(f"Place of supply: party state {theirs} vs yours {mine} -> {'IGST' if supply == 'inter' else 'CGST + SGST'}")
    else:
        supply = plan.get("gst_type") if plan.get("gst_type") in ("intra", "inter") else ("none" if not tax else "intra")
    if plan.get("gst_type") in ("intra", "inter") and supply in ("intra", "inter") and supply != plan["gst_type"]:
        notes.append(f"The bill shows {'IGST' if plan['gst_type'] == 'inter' else 'CGST/SGST'} but the GSTINs suggest {'IGST' if supply == 'inter' else 'CGST/SGST'} - check the place of supply")
    rate = plan.get("gst_rate") or 0
    if not tax and re.search(EXEMPT, text):
        notes.append("Looks like a non-GST / exempt item - no GST expected")
    ai = t.get("gst") if isinstance(t.get("gst"), dict) else {}
    hsn = (ai.get("hsn") or t.get("hsn") or "").strip()[:10] or next((c for rx, c in SAC if re.search(rx, text)), "")
    if hsn == "-":
        hsn = ""
    itc, itc_reason, rcm, rcm_reason = "not_applicable", "", False, ""
    if typ in ("purchase", "expense") or (typ == "purchase"):
        itc = "eligible" if tax else "not_applicable"
        for rx, why in BLOCKED:
            if re.search(rx, text):
                itc, itc_reason = "blocked", why
                break
        if itc == "eligible":
            itc_reason = "Used for business; claim ITC if the invoice appears in your GSTR-2B"
        if not party_g:
            notes.append("Supplier GSTIN not on the bill - ITC needs a registered supplier's tax invoice")
            if itc == "eligible":
                itc, itc_reason = "check", "Supplier GSTIN missing - ITC only if they are registered and the bill is in GSTR-2B"
        for rx, why in RCM:
            if re.search(rx, text):
                rcm, rcm_reason = True, why
                break
        if ai.get("rcm") is True and not rcm:
            rcm, rcm_reason = True, ai.get("rcm_reason") or "AI read a reverse charge mention on the bill"
        if rcm and tax:
            notes.append("Reverse charge bills normally show no GST; you pay it yourself - check this bill")
    if taxable and tax and plan.get("gst_rate") and abs(tax - taxable * plan["gst_rate"] / 100) > max(1, taxable * 0.005):
        notes.append(f"Tax {tax:,.2f} is not exactly {plan['gst_rate']}% of {taxable:,.2f}")
    return {"rate": rate, "supply": supply, "itc": itc, "itc_reason": itc_reason, "hsn": hsn, "rcm": rcm, "rcm_reason": rcm_reason, "notes": notes,
            "confirmed": False}
