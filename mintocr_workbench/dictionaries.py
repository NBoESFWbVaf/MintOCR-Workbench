"""Profile-specific Tesseract config generation, DE/EN dictionaries, and financial checks.

Combines three complementary accuracy mechanisms without slowing down Tesseract:
1. Compact, user-editable German/English domain dictionaries (including banking and
   monospace statement terms) and OCR patterns in
   `$XDG_CONFIG_HOME/mintocr-workbench/dictionaries/` (`deu.txt`, `eng.txt`,
   `patterns.txt`).
2. Stable Debian/Ubuntu APT system dictionaries (`wngerman` -> `/usr/share/dict/ngerman`,
   `wamerican` -> `/usr/share/dict/american-english`):
   - A bounded high-value subset (umlaut/sharp-s and long compound terms) is merged
     into Tesseract's `user_words_file` so recognition stays fast per page.
   - The complete system + user dictionaries are applied for post-OCR `.txt`
     sidecar dictionary coverage scoring.
3. Financial and numeric integrity verification (`evaluate_financial_ocr_quality`):
   - Validates ISO 13616 IBAN checksums (Modulo 97).
   - Counts structured German/ISO dates and monetary amounts.
   - Flags classic monospace OCR digit/letter confusions (such as `1.2O4,56` or
     `DE89 37O4`) so the two-pass quality fallback catches corrupted statements.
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
    # Administrative, tax, banking, monospace statement, legal, and compound terms
    "Abschlagszahlung",
    "Aktenzeichen",
    "Alter",
    "Amtsgericht",
    "Anlage",
    "Anlagen",
    "Arbeitsvertrag",
    "Artikelnummer",
    "Auftragsbestätigung",
    "Auszug",
    "BAföG",
    "BIC",
    "BLZ",
    "Bankverbindung",
    "Beglaubigung",
    "Benutzername",
    "Bescheinigung",
    "Bestellnummer",
    "Betreff",
    "Betriebskosten",
    "Bezeichnung",
    "Bruttobetrag",
    "Buchungsdatum",
    "Buchungstag",
    "Buchungstext",
    "Bundesrepublik",
    "Bürgeramt",
    "Commerzbank",
    "DEKRA",
    "DKB",
    "Datenschutzerklärung",
    "Dauerauftrag",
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
    "Entgeltabschluss",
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
    "Girocard",
    "Girokonto",
    "Gläubiger-ID",
    "GmbH",
    "Grundsteuer",
    "Gutschrift",
    "Göttingen",
    "Haben",
    "Haftpflichtversicherung",
    "Handelsregister",
    "Hauptuntersuchung",
    "Hausnummer",
    "IBAN",
    "ING",
    "KGaA",
    "Kartenzahlung",
    "Kindergeld",
    "Kirchensteuer",
    "Kontoauszug",
    "Kontoinhaber",
    "Kontonummer",
    "Kontostand",
    "Kraftfahrzeug",
    "Krankenkasse",
    "Kreditkarte",
    "Kundennummer",
    "Köln",
    "Kündigung",
    "Lastschrift",
    "Lieferschein",
    "Lohnsteuer",
    "Lübeck",
    "Mahnung",
    "Mandatsreferenz",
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
    "Neuer",
    "Nürnberg",
    "OHG",
    "Passwort",
    "Pauschbetrag",
    "Personalausweis",
    "Postbank",
    "Postleitzahl",
    "Prokura",
    "Rechnungsnummer",
    "Reisepass",
    "Rentenversicherung",
    "Rückerstattung",
    "Rücklastschrift",
    "SEPA",
    "Saldo",
    "Schadensersatz",
    "Schlussrechnung",
    "Schlüssel",
    "Solidaritätszuschlag",
    "Soll",
    "Sonderausgaben",
    "Sozialversicherung",
    "Sparkasse",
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
    "Umsatz",
    "Umsatzsteuer",
    "Umsatzsteuer-Identifikationsnummer",
    "Unterschrift",
    "Valuta",
    "Verschlüsselung",
    "Vertragsbedingungen",
    "Verwendungszweck",
    "Volksbank",
    "Vollmacht",
    "Vorauszahlung",
    "Vorgangsnummer",
    "Vorsorgeaufwendungen",
    "Webseite",
    "Werbungskosten",
    "Wertstellung",
    "Widerspruch",
    "Wiederherstellung",
    "Wohngeld",
    "Würzburg",
    "Zahlungsziel",
    "Zeichen",
    "Zertifikat",
    "Zinsabschluss",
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
    "BIC",
    "Balance",
    "Beneficiaries",
    "Beneficiary",
    "Certificate",
    "Claimant",
    "Closing",
    "Collateral",
    "Compliance",
    "Confidential",
    "Configuration",
    "Consignment",
    "Contract",
    "Coverage",
    "Credit",
    "Currency",
    "Customs",
    "Debit",
    "Deductible",
    "Deduction",
    "Delivery",
    "Deployment",
    "Deposit",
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
    "Ledger",
    "Liability",
    "Maintenance",
    "Maturity",
    "Mortgage",
    "Opening",
    "Overdraft",
    "PDF/A",
    "Payment",
    "Policyholder",
    "Posting",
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
    "SEPA",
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
    "Transfer",
    "Troubleshooting",
    "UTF-8",
    "UUID",
    "Value",
    "Verification",
    "Warranty",
    "Withdrawal",
    "Withholding",
)

DEFAULT_OCR_PATTERNS: tuple[str, ...] = (
    # Valid Tesseract user_patterns_file syntax (no regex `+`; fixed digits or `\*`)
    r"\d\d.\d\d.\d\d\d\d",
    r"\d\d.\d\d.\d\d",
    r"\d\d\d\d-\d\d-\d\d",
    r"\d\d/\d\d/\d\d\d\d",
    # Postal codes and German/EU formatted monetary amounts
    r"\d\d\d\d\d",
    r"\d,\d\d",
    r"\d\d,\d\d",
    r"\d\d\d,\d\d",
    r"\d.\d\d\d,\d\d",
    r"\d\d.\d\d\d,\d\d",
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
    "auto-smart": (),
    "universal": (),
    "bank-monospace": (
        # Keep German/English DAWG active for text descriptions while lowering
        # non-dictionary penalties so IBANs, dates, amounts, and bank codes stay literal.
        ("language_model_penalty_non_dict_word", "0.05"),
        ("language_model_penalty_non_freq_dict_word", "0.05"),
    ),
    "poor-scan": (("textord_heavy_nr", "1"),),
    "photo-capture": (("textord_heavy_nr", "1"),),
    "tables-forms": (("preserve_interword_spaces", "1"),),
    "pdfa-archive": (),
    "fast-batch": (),
}

WORD_TOKEN_PATTERN = re.compile(r"[A-Za-zÄÖÜäöüß]{3,}")
SAFE_PRESET_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,48}$")

# Financial / bank statement structure patterns
IBAN_CANDIDATE_PATTERN = re.compile(
    r"\b([A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,3})?)\b"
)
CLEAN_AMOUNT_PATTERN = re.compile(
    r"(?:(?<!\d)[+-]?\d{1,3}(?:\.\d{3})*,\d{2}(?:\s?[-+SH€])?(?!\d))"
    r"|(?:(?<!\d)[+-]?\d+,\d{2}(?:\s?[-+SH€])?(?!\d))"
)
CLEAN_DATE_PATTERN = re.compile(
    r"\b(?:0[1-9]|[12]\d|3[01])\.(?:0[1-9]|1[0-2])\.(?:\d{2}|\d{4})\b"
    r"|\b\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])\b"
)
# Classic monospace OCR confusion inside numeric/currency/date/IBAN contexts:
# e.g. `1.2O4,56`, `45,8O-`, `12.O4.2026`, `DE89 37O4 0044`, `l23,45`
SUSPICIOUS_NUMERIC_PATTERN = re.compile(
    r"\b(?:"
    r"[0-9lI]{1,3}(?:\.[0-9OolIS]{3})*,[0-9OolIS]{2}[-+]?"
    r"|[0-9OolI]{2}\.[0-9OolI]{2}\.[0-9OolI]{2,4}"
    r"|[A-Z]{2}[0-9OolI]{2}(?:[ ]?[0-9A-Za-z]{4}){2,6}"
    r")\b"
)
MONOSPACE_CONFUSION_LETTERS = frozenset("OolI")


@dataclass(frozen=True)
class FinancialQualityReport:
    """Structured financial and numeric OCR integrity metrics (IBAN, amounts, dates)."""

    valid_ibans: int
    invalid_ibans: int
    currency_amounts: int
    dates_found: int
    suspicious_numeric_tokens: tuple[str, ...]
    is_financial_document: bool
    integrity_percent: float


@dataclass(frozen=True)
class DictionaryReport:
    """Post-OCR dictionary, layout fragmentation, and financial verification metrics."""

    total_words: int
    matched_words: int
    coverage_percent: float
    dictionaries_used: tuple[str, ...]
    unknown_sample: tuple[str, ...]
    financial: Optional[FinancialQualityReport] = None
    non_empty_lines: int = 0
    fragmented_line_ratio: float = 0.0


def is_valid_iban(iban_candidate: str) -> bool:
    """Validate an IBAN string using the official ISO 13616 Modulo-97 checksum."""
    compact = re.sub(r"\s+", "", iban_candidate).upper()
    if not (15 <= len(compact) <= 34):
        return False
    if not re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$", compact):
        return False
    if compact.startswith("DE") and len(compact) != 22:
        return False

    rearranged = compact[4:] + compact[:4]
    remainder = 0
    for char in rearranged:
        if char.isdigit():
            remainder = (remainder * 10 + int(char)) % 97
        else:
            numeric = ord(char) - 55  # A=10 .. Z=35
            remainder = (remainder * 100 + numeric) % 97
    return remainder == 1


def evaluate_financial_ocr_quality(text: str) -> FinancialQualityReport:
    """Inspect OCR text for valid IBANs, dates, amounts, and monospace digit confusions."""
    valid_ibans = 0
    invalid_ibans = 0
    seen_ibans: set[str] = set()

    for match in IBAN_CANDIDATE_PATTERN.finditer(text):
        raw = match.group(1)
        compact = re.sub(r"\s+", "", raw)
        if len(compact) < 15 or compact in seen_ibans:
            continue
        seen_ibans.add(compact)
        if is_valid_iban(compact):
            valid_ibans += 1
        else:
            invalid_ibans += 1

    amounts = CLEAN_AMOUNT_PATTERN.findall(text)
    dates = CLEAN_DATE_PATTERN.findall(text)

    suspicious: list[str] = []
    seen_suspicious: set[str] = set()
    for match in SUSPICIOUS_NUMERIC_PATTERN.finditer(text):
        token = match.group(0)
        compact = re.sub(r"\s+", "", token)
        # Skip genuine valid IBANs or clean pure-digit dates/amounts
        if is_valid_iban(compact):
            continue
        has_digit = any(ch.isdigit() for ch in token)
        if not has_digit:
            continue

        # Check for O/o/l/I confusion inside numeric body (after 2-letter country prefix if IBAN-like)
        numeric_body = token[2:] if re.match(r"^[A-Z]{2}[0-9OolI]{2}", token) else token
        if any(ch in MONOSPACE_CONFUSION_LETTERS for ch in numeric_body):
            if token not in seen_suspicious:
                seen_suspicious.add(token)
                suspicious.append(token)

    total_clean_signals = valid_ibans + len(amounts) + len(dates)
    total_bad_signals = invalid_ibans + len(suspicious)
    is_financial = (
        (valid_ibans + invalid_ibans) >= 1
        or (len(amounts) >= 3 and len(dates) >= 2)
        or (len(amounts) >= 4)
        or (total_bad_signals >= 1 and total_clean_signals >= 2)
    )

    denominator = total_clean_signals + total_bad_signals
    if denominator == 0:
        integrity_percent = 100.0
    else:
        # Weight IBAN failures and corrupted amounts strongly so Pass 2 triggers reliably
        weighted_errors = invalid_ibans * 2 + len(suspicious) * 2
        weighted_total = total_clean_signals + weighted_errors
        integrity_percent = round(
            max(0.0, (total_clean_signals / max(1, weighted_total)) * 100.0), 1
        )

    return FinancialQualityReport(
        valid_ibans=valid_ibans,
        invalid_ibans=invalid_ibans,
        currency_amounts=len(amounts),
        dates_found=len(dates),
        suspicious_numeric_tokens=tuple(suspicious[:10]),
        is_financial_document=is_financial,
        integrity_percent=integrity_percent,
    )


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
            "# Add custom proper nouns, banking terms, or abbreviations below.\n"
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
    else:
        existing_patterns = patterns_path.read_text(encoding="utf-8", errors="ignore")
        if r"\d+" in existing_patterns:
            cleaned_lines = [
                line for line in existing_patterns.splitlines() if r"\d+" not in line
            ]
            patterns_path.write_text("\n".join(cleaned_lines) + "\n", encoding="utf-8")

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
    temp_path.write_text(
        "\n".join(ordered_words) + ("\n" if ordered_words else ""), encoding="utf-8"
    )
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

    # Apply profile overrides cleanly so keys like load_system_dawg never duplicate.
    merged_pairs: dict[str, str] = dict(BASE_TESSERACT_CONFIG_PAIRS)
    for key, value in PROFILE_TESSERACT_OVERRIDES.get(preset_id, ()):
        merged_pairs[key] = value

    if use_dictionaries:
        dict_files = ensure_user_dictionaries(dictionaries_dir)
        active_words_path, _word_count = build_active_user_words_file(
            languages,
            use_system_dictionaries=use_system_dictionaries,
            dictionaries_dir=dictionaries_dir,
            system_dictionaries=system_dictionaries,
        )
        if " " not in str(active_words_path):
            merged_pairs["user_words_file"] = str(active_words_path)
        patterns_path = dict_files["patterns"]
        if " " not in str(patterns_path):
            merged_pairs["user_patterns_file"] = str(patterns_path)

    lines = [
        f"# MintOCR Workbench profile-specific Tesseract config ({preset_id})",
        *(f"{key} {value}" for key, value in merged_pairs.items()),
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
    """Score recognized OCR text against DE/EN wordlists and financial/IBAN integrity."""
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

    financial_report = evaluate_financial_ocr_quality(text)
    non_empty_lines_list = [line.strip() for line in text.splitlines() if line.strip()]
    non_empty_count = len(non_empty_lines_list)
    short_lines = sum(1 for line in non_empty_lines_list if len(line) <= 2)
    fragmented_ratio = round(short_lines / non_empty_count, 3) if non_empty_count > 0 else 0.0

    tokens = WORD_TOKEN_PATTERN.findall(text)
    if not tokens:
        return DictionaryReport(
            total_words=0,
            matched_words=0,
            coverage_percent=100.0,
            dictionaries_used=tuple(dictionaries_used),
            unknown_sample=(),
            financial=financial_report,
            non_empty_lines=non_empty_count,
            fragmented_line_ratio=fragmented_ratio,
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
        financial=financial_report,
        non_empty_lines=non_empty_count,
        fragmented_line_ratio=fragmented_ratio,
    )
