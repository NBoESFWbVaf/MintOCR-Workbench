"""Profile-specific Tesseract config generation and DE/EN dictionary management.

Combines two complementary accuracy sources without slowing down Tesseract:
1. Compact, user-editable German/English domain dictionaries and OCR patterns in
   `$XDG_CONFIG_HOME/mintocr-workbench/dictionaries/` (`deu.txt`, `eng.txt`,
   `patterns.txt`).
2. Stable Debian/Ubuntu APT system dictionaries (`wngerman` -> `/usr/share/dict/ngerman`,
   `wamerican` -> `/usr/share/dict/american-english`):
   - A bounded high-value subset (umlaut/sharp-s and long compound terms) is merged
     into Tesseract's `user_words_file` so recognition stays fast per page.
   - The complete system + user dictionaries are applied for post-OCR `.txt`
     sidecar dictionary coverage scoring.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path
import re
from typing import Mapping, Optional, Sequence

SYSTEM_DICTIONARY_CANDIDATES: dict[str, tuple[Path, ...]] = {
    "deu": (
        Path("/usr/share/dict/ngerman"),
        Path("/usr/share/dict/german"),
    ),
    "eng": (
        Path("/usr/share/dict/american-english"),
        Path("/usr/share/dict/british-english"),
        Path("/usr/share/dict/words"),
    ),
}

GERMAN_UMLAUT_CHARS = frozenset("äöüÄÖÜß")
DEFAULT_SYSTEM_ENRICHMENT_CAP_PER_LANG = 4000

DEFAULT_USER_WORDS_DEU: tuple[str, ...] = (
    # Administrative, tax, finance, legal, and compound terms sensitive to OCR errors
    "Abschlagszahlung",
    "Aktenzeichen",
    "Amtsgericht",
    "Anlage",
    "Anlagen",
    "Arbeitsvertrag",
    "Artikelnummer",
    "Auftragsbestätigung",
    "BAföG",
    "Bankverbindung",
    "Beglaubigung",
    "Benutzername",
    "Bescheinigung",
    "Bestellnummer",
    "Betreff",
    "Betriebskosten",
    "Bezeichnung",
    "Bruttobetrag",
    "Bundesrepublik",
    "Bürgeramt",
    "DEKRA",
    "Datenschutzerklärung",
    "Deutschland",
    "Durchwahl",
    "Düsseldorf",
    "E-Mail",
    "Eigentumsvorbehalt",
    "Einkommensteuer",
    "Einwilligungserklärung",
    "Einzelpreis",
    "Elterngeld",
    "Entgeltabrechnung",
    "Erstattung",
    "Finanzamt",
    "Freibetrag",
    "Fälligkeitsdatum",
    "Führerschein",
    "GbR",
    "Gehaltsabrechnung",
    "Gesamtbetrag",
    "Gesamtpreis",
    "Geschäftsführer",
    "Geschäftszeichen",
    "Gewerbesteuer",
    "Gewährleistung",
    "GmbH",
    "Grundsteuer",
    "Gutschrift",
    "Göttingen",
    "Haftpflichtversicherung",
    "Handelsregister",
    "Hauptuntersuchung",
    "Hausnummer",
    "IBAN",
    "KGaA",
    "Kindergeld",
    "Kirchensteuer",
    "Kontonummer",
    "Kraftfahrzeug",
    "Krankenkasse",
    "Kundennummer",
    "Köln",
    "Kündigung",
    "Lastschrift",
    "Lieferschein",
    "Lohnsteuer",
    "Lübeck",
    "Mahnung",
    "Mehrwertsteuer",
    "Meldebescheinigung",
    "Menge",
    "Mietvertrag",
    "Mobilfunk",
    "MwSt",
    "München",
    "Nachzahlung",
    "Nebenkostenabrechnung",
    "Nettobetrag",
    "Nürnberg",
    "OHG",
    "Passwort",
    "Pauschbetrag",
    "Personalausweis",
    "Postleitzahl",
    "Prokura",
    "Rechnungsnummer",
    "Reisepass",
    "Rentenversicherung",
    "Rückerstattung",
    "SEPA",
    "Schadensersatz",
    "Schlussrechnung",
    "Schlüssel",
    "Solidaritätszuschlag",
    "Sonderausgaben",
    "Sozialversicherung",
    "Standesamt",
    "Stempel",
    "Steuerbescheid",
    "Steueridentifikationsnummer",
    "Steuernummer",
    "Straße",
    "Stückzahl",
    "TÜV",
    "Telefax",
    "Tübingen",
    "USt-IdNr",
    "Umsatzsteuer",
    "Umsatzsteuer-Identifikationsnummer",
    "Unterschrift",
    "Verschlüsselung",
    "Vertragsbedingungen",
    "Vollmacht",
    "Vorauszahlung",
    "Vorgangsnummer",
    "Vorsorgeaufwendungen",
    "Webseite",
    "Werbungskosten",
    "Widerspruch",
    "Wiederherstellung",
    "Wohngeld",
    "Würzburg",
    "Zahlungsziel",
    "Zeichen",
    "Zertifikat",
    "Zulassungsbescheinigung",
    "Zwischensumme",
    "Zürich",
    "e.V.",
    "Öffnungszeiten",
    "Österreich",
    "Überweisung",
)

DEFAULT_USER_WORDS_ENG: tuple[str, ...] = (
    "Account",
    "Addendum",
    "Agreement",
    "Amendment",
    "Amortization",
    "Annual",
    "Appendix",
    "Architecture",
    "Assessment",
    "Attachment",
    "Authentication",
    "Authorization",
    "Balance",
    "Beneficiaries",
    "Beneficiary",
    "Certificate",
    "Claimant",
    "Collateral",
    "Compliance",
    "Confidential",
    "Configuration",
    "Consignment",
    "Contract",
    "Coverage",
    "Currency",
    "Customs",
    "Deductible",
    "Deduction",
    "Delivery",
    "Deployment",
    "Depreciation",
    "Documentation",
    "Environment",
    "Exchange",
    "Exemption",
    "Fiscal",
    "HTTPS",
    "IBAN",
    "Indemnification",
    "Insurance",
    "Interest",
    "Invoice",
    "Jurisdiction",
    "Liability",
    "Maintenance",
    "Maturity",
    "Mortgage",
    "PDF/A",
    "Payment",
    "Policyholder",
    "Premium",
    "Principal",
    "Procurement",
    "Purchase",
    "Quarterly",
    "Receipt",
    "Reference",
    "Reimbursement",
    "Remittance",
    "Repository",
    "SHA-256",
    "SWIFT",
    "Schedule",
    "Shipment",
    "Signature",
    "Specification",
    "Statement",
    "Subtotal",
    "Summary",
    "Tariff",
    "Transaction",
    "Troubleshooting",
    "UTF-8",
    "UUID",
    "Verification",
    "Warranty",
    "Withholding",
)

DEFAULT_OCR_PATTERNS: tuple[str, ...] = (
    # German and ISO date patterns
    r"\d\d.\d\d.\d\d\d\d",
    r"\d\d\d\d-\d\d-\d\d",
    r"\d\d/\d\d/\d\d\d\d",
    # Postal codes and formatted monetary amounts
    r"\d\d\d\d\d",
    r"\d+,\d\d",
    r"\d+.\d\d",
    # European IBAN / reference prefixes
    r"DE\d\d",
    r"\A\A\d\d",
)

BASE_TESSERACT_CONFIG_PAIRS: tuple[tuple[str, str], ...] = (
    ("load_system_dawg", "1"),
    ("load_freq_dawg", "1"),
    ("tessedit_enable_dict_correction", "1"),
)

PROFILE_TESSERACT_OVERRIDES: dict[str, tuple[tuple[str, str], ...]] = {
    "universal": (),
    "poor-scan": (("textord_heavy_nr", "1"),),
    "photo-capture": (("textord_heavy_nr", "1"),),
    "tables-forms": (("preserve_interword_spaces", "1"),),
    "pdfa-archive": (),
    "fast-batch": (),
}

WORD_TOKEN_PATTERN = re.compile(r"[A-Za-zÄÖÜäöüß]{3,}")
SAFE_PRESET_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,48}$")


@dataclass(frozen=True)
class DictionaryReport:
    """Post-OCR dictionary verification metrics against system + user wordlists."""

    total_words: int
    matched_words: int
    coverage_percent: float
    dictionaries_used: tuple[str, ...]
    unknown_sample: tuple[str, ...]


def get_config_root() -> Path:
    """Return the XDG user config root for MintOCR Workbench."""
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config) if xdg_config else Path.home() / ".config"
    return base / "mintocr-workbench"


def get_dictionaries_dir() -> Path:
    """Return the user-space directory storing editable DE/EN dictionaries."""
    return get_config_root() / "dictionaries"


def get_tesseract_configs_dir() -> Path:
    """Return the user-space directory storing generated Tesseract .cfg files."""
    return get_config_root() / "tesseract-configs"


def find_system_dictionaries(
    candidates: Mapping[str, Sequence[Path]] = SYSTEM_DICTIONARY_CANDIDATES,
) -> dict[str, Path]:
    """Detect installed Debian/Ubuntu APT wordlists (wngerman, wamerican)."""
    detected: dict[str, Path] = {}
    for lang, paths in candidates.items():
        for candidate in paths:
            if candidate.is_file():
                detected[lang] = candidate
                break
    return detected


def ensure_user_dictionaries(
    dictionaries_dir: Optional[Path] = None,
) -> dict[str, Path]:
    """Seed editable DE/EN user dictionaries and OCR patterns without overwriting user edits."""
    target_dir = dictionaries_dir if dictionaries_dir is not None else get_dictionaries_dir()
    target_dir.mkdir(parents=True, exist_ok=True)

    deu_path = target_dir / "deu.txt"
    eng_path = target_dir / "eng.txt"
    patterns_path = target_dir / "patterns.txt"

    if not deu_path.exists():
        deu_content = (
            "# MintOCR Workbench — German User Dictionary (one word per line)\n"
            "# Add custom proper nouns, technical compounds, or abbreviations below.\n"
            + "\n".join(DEFAULT_USER_WORDS_DEU)
            + "\n"
        )
        deu_path.write_text(deu_content, encoding="utf-8")

    if not eng_path.exists():
        eng_content = (
            "# MintOCR Workbench — English User Dictionary (one word per line)\n"
            "# Add custom proper nouns, technical terms, or acronyms below.\n"
            + "\n".join(DEFAULT_USER_WORDS_ENG)
            + "\n"
        )
        eng_path.write_text(eng_content, encoding="utf-8")

    if not patterns_path.exists():
        patterns_content = (
            "# MintOCR Workbench — Tesseract user_patterns_file\n"
            + "\n".join(DEFAULT_OCR_PATTERNS)
            + "\n"
        )
        patterns_path.write_text(patterns_content, encoding="utf-8")

    return {"deu": deu_path, "eng": eng_path, "patterns": patterns_path}


def _read_clean_wordlist(path: Path) -> list[str]:
    """Read non-empty, non-comment words from a UTF-8 or Latin-1 wordlist file."""
    if not path.is_file():
        return []
    try:
        raw_text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raw_text = path.read_text(encoding="latin-1", errors="ignore")

    words: list[str] = []
    for line in raw_text.splitlines():
        token = line.strip()
        if not token or token.startswith("#"):
            continue
        words.append(token)
    return words


def _extract_high_value_system_words(
    lang: str,
    dict_path: Path,
    limit: int,
) -> list[str]:
    """Select a fast, high-value subset from wngerman/wamerican for Tesseract user_words_file."""
    selected: list[str] = []
    if limit <= 0 or not dict_path.is_file():
        return selected

    try:
        raw_text = dict_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raw_text = dict_path.read_text(encoding="latin-1", errors="ignore")

    for line in raw_text.splitlines():
        word = line.strip()
        if len(word) < 4 or "'" in word or " " in word:
            continue
        if not word.isalpha():
            continue

        if lang == "deu":
            has_umlaut = any(ch in GERMAN_UMLAUT_CHARS for ch in word)
            is_compound = len(word) >= 12 and word[0].isupper()
            if has_umlaut or is_compound:
                selected.append(word)
        else:
            # English: prioritize longer domain terms and capitalized proper terms
            if len(word) >= 11 or (word[0].isupper() and len(word) >= 5):
                selected.append(word)

        if len(selected) >= limit:
            break

    return selected


def build_active_user_words_file(
    languages: Sequence[str],
    *,
    use_system_dictionaries: bool = True,
    dictionaries_dir: Optional[Path] = None,
    system_dictionaries: Optional[Mapping[str, Path]] = None,
    max_system_words_per_lang: int = DEFAULT_SYSTEM_ENRICHMENT_CAP_PER_LANG,
) -> tuple[Path, int]:
    """Build the merged active-user-words.txt combining user DE/EN lists + bounded APT dicts."""
    target_dir = dictionaries_dir if dictionaries_dir is not None else get_dictionaries_dir()
    ensure_user_dictionaries(target_dir)

    detected_system = (
        dict(system_dictionaries)
        if system_dictionaries is not None
        else find_system_dictionaries()
    )

    ordered_words: list[str] = []
    seen: set[str] = set()

    def add_word(token: str) -> None:
        if token and token not in seen:
            seen.add(token)
            ordered_words.append(token)

    effective_langs = list(languages) if languages else ["deu", "eng"]

    # 1. Always prioritize user-edited language dictionaries first
    for lang in effective_langs:
        user_file = target_dir / f"{lang}.txt"
        for word in _read_clean_wordlist(user_file):
            add_word(word)

    # 2. Enrich with bounded high-value entries from APT wngerman / wamerican
    if use_system_dictionaries:
        for lang in effective_langs:
            sys_path = detected_system.get(lang)
            if sys_path is not None:
                for word in _extract_high_value_system_words(
                    lang, sys_path, max_system_words_per_lang
                ):
                    add_word(word)

    output_path = target_dir / "active-user-words.txt"
    temp_path = target_dir / ".active-user-words.txt.tmp"
    temp_path.write_text("\n".join(ordered_words) + ("\n" if ordered_words else ""), encoding="utf-8")
    temp_path.replace(output_path)
    return output_path, len(ordered_words)


def get_tesseract_config_path(
    preset_id: str,
    config_dir: Optional[Path] = None,
) -> Path:
    """Return the deterministic file path for a profile's generated Tesseract .cfg."""
    safe_id = preset_id if SAFE_PRESET_ID_PATTERN.match(preset_id) else "custom"
    target_dir = config_dir if config_dir is not None else get_tesseract_configs_dir()
    return target_dir / f"{safe_id}.cfg"


def write_tesseract_config_file(
    preset_id: str,
    languages: Sequence[str],
    *,
    use_dictionaries: bool = True,
    use_system_dictionaries: bool = True,
    config_dir: Optional[Path] = None,
    dictionaries_dir: Optional[Path] = None,
    system_dictionaries: Optional[Mapping[str, Path]] = None,
) -> Path:
    """Generate a profile-specific Tesseract .cfg file with DAWG, layout, and dictionary rules."""
    cfg_path = get_tesseract_config_path(preset_id, config_dir=config_dir)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)

    pairs: list[tuple[str, str]] = list(BASE_TESSERACT_CONFIG_PAIRS)
    pairs.extend(PROFILE_TESSERACT_OVERRIDES.get(preset_id, ()))

    if use_dictionaries:
        dict_files = ensure_user_dictionaries(dictionaries_dir)
        active_words_path, _word_count = build_active_user_words_file(
            languages,
            use_system_dictionaries=use_system_dictionaries,
            dictionaries_dir=dictionaries_dir,
            system_dictionaries=system_dictionaries,
        )
        # Tesseract's config parser splits key/value on whitespace; only emit paths without spaces.
        if " " not in str(active_words_path):
            pairs.append(("user_words_file", str(active_words_path)))
        patterns_path = dict_files["patterns"]
        if " " not in str(patterns_path):
            pairs.append(("user_patterns_file", str(patterns_path)))

    lines = [
        f"# MintOCR Workbench profile-specific Tesseract config ({preset_id})",
        *(f"{key} {value}" for key, value in pairs),
        "",
    ]
    temp_path = cfg_path.parent / f".{cfg_path.name}.tmp"
    temp_path.write_text("\n".join(lines), encoding="utf-8")
    temp_path.replace(cfg_path)
    return cfg_path


def evaluate_text_dictionary_coverage(
    text: str,
    languages: Sequence[str],
    *,
    dictionaries_dir: Optional[Path] = None,
    system_dictionaries: Optional[Mapping[str, Path]] = None,
    max_unknown_sample: int = 12,
) -> DictionaryReport:
    """Score recognized OCR text against full APT system wordlists + user DE/EN dictionaries."""
    target_dir = dictionaries_dir if dictionaries_dir is not None else get_dictionaries_dir()
    ensure_user_dictionaries(target_dir)

    detected_system = (
        dict(system_dictionaries)
        if system_dictionaries is not None
        else find_system_dictionaries()
    )

    known_words: set[str] = set()
    dictionaries_used: list[str] = []
    effective_langs = list(languages) if languages else ["deu", "eng"]

    for lang in effective_langs:
        user_file = target_dir / f"{lang}.txt"
        user_words = _read_clean_wordlist(user_file)
        if user_words:
            dictionaries_used.append(f"user:{lang}")
            for word in user_words:
                known_words.add(word.lower())

        sys_path = detected_system.get(lang)
        if sys_path is not None and sys_path.is_file():
            dictionaries_used.append(sys_path.name)
            for word in _read_clean_wordlist(sys_path):
                known_words.add(word.lower())

    tokens = WORD_TOKEN_PATTERN.findall(text)
    if not tokens:
        return DictionaryReport(
            total_words=0,
            matched_words=0,
            coverage_percent=100.0,
            dictionaries_used=tuple(dictionaries_used),
            unknown_sample=(),
        )

    matched = 0
    unknown_counts: Counter[str] = Counter()
    for token in tokens:
        if token.lower() in known_words:
            matched += 1
        else:
            unknown_counts[token] += 1

    coverage = round((matched / len(tokens)) * 100.0, 1)
    top_unknown = tuple(word for word, _count in unknown_counts.most_common(max_unknown_sample))
    return DictionaryReport(
        total_words=len(tokens),
        matched_words=matched,
        coverage_percent=coverage,
        dictionaries_used=tuple(dictionaries_used),
        unknown_sample=top_unknown,
    )
