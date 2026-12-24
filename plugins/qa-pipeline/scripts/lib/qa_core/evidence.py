"""Evidence classes for UI, mockup, screenshot and prototype content.

  explicit-requirement     only text sources (BRD/story/API) can be this; a UI item can never be classified here
  documented-ui-behavior   behaviour the source itself shows in words (visible validation message, annotation, help text,
                           an interaction that was actually performed and observed)
  visual-observation       a visible control, label, field name, layout or navigation entry
  inferred-behavior        implied by appearance (asterisk, disabled button, field order): NOT a requirement
  unconfirmed-assumption   placeholder / sample / lorem values and anything guessed: NOT a requirement
Nothing is promoted automatically; promotion to a requirement is a user decision recorded elsewhere.
"""
import re

CLASSES = ["explicit-requirement", "documented-ui-behavior", "visual-observation", "inferred-behavior", "unconfirmed-assumption"]
SAMPLE = re.compile(r"(lorem ipsum|sample|example|placeholder|test@|john doe|jane doe|xxx+|\b0{3,}\b|dummy|enter .*here)", re.I)


def classify_ui_item(el):
    """el: {label, text, placeholder, required, state, documentedText, ...} -> {'class', 'reason'}"""
    if el.get("documentedText"):
        return {"class": "documented-ui-behavior", "reason": "the source shows this text/message itself"}
    shown = " ".join(str(el.get(k, "")) for k in ("placeholder", "text", "value"))
    if SAMPLE.search(shown) and not el.get("label"):
        return {"class": "unconfirmed-assumption", "reason": "placeholder or sample content is not a confirmed value"}
    if el.get("required") or str(el.get("state", "")).lower() in ("disabled", "readonly", "read-only"):
        return {"class": "inferred-behavior", "reason": "required marker or disabled state implies a rule that the design alone does not establish"}
    if el.get("placeholder") and SAMPLE.search(str(el.get("placeholder"))):
        return {"class": "visual-observation", "reason": "visible control; its placeholder text is sample content and is not a requirement"}
    return {"class": "visual-observation", "reason": "visible control or label"}


def open_questions_for(units):
    """Evidence ingest raises NO questions of its own. A per-label question ("is this a confirmed business rule?") is meaningless to a business reader; the meaningful, grouped
    questions come from Requirements Discovery's UI analysis (uigaps), through its one question engine, once the confirmed rules of the other sources can answer them."""
    return []
