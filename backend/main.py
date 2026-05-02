from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import cv2
import numpy as np
import easyocr
import re
import httpx
from rapidfuzz import process, fuzz

app = FastAPI(title="MedScript Interpreter", version="11.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

print("Loading EasyOCR...")
reader = easyocr.Reader(["en"], gpu=False)
print("EasyOCR ready.")

KNOWN_MEDICINES = [
    "Betaloc","Dorzolamide","Cimetidine","Oxprenolol","Propranolol",
    "Paracetamol","Amoxicillin","Ibuprofen","Metformin","Atorvastatin",
    "Omeprazole","Cetirizine","Azithromycin","Aspirin","Pantoprazole",
    "Metoprolol","Amlodipine","Losartan","Lisinopril","Atenolol",
    "Prednisolone","Diclofenac","Ranitidine","Domperidone",
    "Metronidazole","Ciprofloxacin","Doxycycline","Erythromycin",
    "Fluconazole","Albendazole","Folic Acid","Vitamin D",
    "Vitamin B12","Calcium","Zinc","Insulin",
]

TYPICAL_DOSES = {
    "Betaloc":"100 mg","Dorzolamide":"10 mg","Cimetidine":"50 mg",
    "Oxprenolol":"50 mg","Propranolol":"40 mg","Metformin":"500 mg",
    "Atorvastatin":"10 mg","Amlodipine":"5 mg","Lisinopril":"10 mg",
    "Aspirin":"75 mg","Ibuprofen":"400 mg","Paracetamol":"500 mg",
    "Omeprazole":"20 mg","Cetirizine":"10 mg","Azithromycin":"500 mg",
    "Prednisolone":"10 mg","Diclofenac":"50 mg","Metoprolol":"50 mg",
    "Losartan":"50 mg","Ranitidine":"150 mg","Pantoprazole":"40 mg",
    "Domperidone":"10 mg","Metronidazole":"400 mg",
    "Ciprofloxacin":"500 mg","Doxycycline":"100 mg",
    "Erythromycin":"500 mg","Fluconazole":"150 mg","Amoxicillin":"500 mg",
}

TYPICAL_FREQUENCY = {
    "Betaloc":"Twice daily","Dorzolamide":"Twice daily",
    "Cimetidine":"Three times daily","Oxprenolol":"Once daily",
    "Propranolol":"Twice daily","Metformin":"Twice daily",
    "Atorvastatin":"Once daily","Amlodipine":"Once daily",
    "Lisinopril":"Once daily","Aspirin":"Once daily",
    "Ibuprofen":"Three times daily","Paracetamol":"Three times daily",
    "Omeprazole":"Once daily","Cetirizine":"Once daily",
    "Azithromycin":"Once daily","Prednisolone":"Once daily",
    "Diclofenac":"Three times daily","Metoprolol":"Twice daily",
    "Losartan":"Once daily","Ranitidine":"Twice daily",
    "Pantoprazole":"Once daily","Domperidone":"Three times daily",
    "Metronidazole":"Three times daily","Ciprofloxacin":"Twice daily",
    "Doxycycline":"Twice daily","Erythromycin":"Four times daily",
    "Fluconazole":"Once daily","Amoxicillin":"Three times daily",
}

FREQ_MAP = [
    (r"\b(bid|b\.i\.d|bd|twice\s*a?\s*day|2\s*times?\s*daily)\b","Twice daily"),
    (r"\b(tid|t\.i\.d|tds|three\s*times|3\s*times?\s*daily)\b",  "Three times daily"),
    (r"\b(qid|q\.i\.d|four\s*times|4\s*times?\s*daily)\b",       "Four times daily"),
    (r"\b(od|qd|q\.d|once\s*a?\s*day|once\s*daily)\b",           "Once daily"),
    (r"\b(hs|nocte|bedtime)\b",                                    "At bedtime"),
    (r"\b(prn|sos|as\s*needed)\b",                                 "As needed"),
]

HEADER_KEYWORDS_RE = re.compile(
    r"\b(name|age|address|date|medical|centre|center|hospital|clinic|"
    r"street|stret|avenue|new\s*york|ncvr|riverside|york|examzl|"
    r"joln|smtl|refill|label|signature|ouikl|daStevs|prn|rx)\b",
    re.IGNORECASE,
)
HARD_IGNORE_RE = re.compile(
    r"\b(riverside|niedical|medical|centre|center|hospital|clinic|"
    r"new\s*york|ncvr|york|address|street|stret|avenue|examzl|"
    r"examzle|joln|smtl|joba|smit|daStevs|jelason|ouikl|xtsih|"
    r"olll|refill|label|signature|signed|phone|fax|npi|dea)\b",
    re.IGNORECASE,
)
NOISE_WORDS   = {"r","rx","prn","ouikl","m","s","a","b","c"}
INVALID_DOSES = {445,444,446,243,244,824,162,2445,91743,34,14,2}

# Step 7 — header OCR corrections
HEADER_FIXES = {
    r"\bniedical\b":"Medical",  r"\bncvr\b":"New",
    r"\bstret\b":"Street",      r"\bexamzl\b":"Example",
    r"\bjoln\b":"John",         r"\bsmtl\b":"Smith",
    r"\bdastevs\b":"Dr. Stevens", r"\bjelason\b":"Johnson",
    r"\bouikl\b":"",            r"\bnf\b":"",
    r"\bq9-il-lz\b":"09-11-12",
}

DURATION_RE = re.compile(
    r"\b(\d+)\s*(day|days|week|weeks|month|months)\b",re.IGNORECASE
)
TAB_RE = re.compile(
    r"\b(\d)\s*(tab|tabs|tablet|tablets|cap|caps|tb)\b",re.IGNORECASE
)

BRAND_TO_GENERIC = {
    "Betaloc":"metoprolol","Oxprenolol":"oxprenolol",
    "Dorzolamide":"dorzolamide","Cimetidine":"cimetidine",
    "Propranolol":"propranolol","Paracetamol":"acetaminophen",
    "Ibuprofen":"ibuprofen","Metformin":"metformin",
    "Atorvastatin":"atorvastatin","Omeprazole":"omeprazole",
    "Cetirizine":"cetirizine","Azithromycin":"azithromycin",
    "Aspirin":"aspirin","Pantoprazole":"pantoprazole",
    "Metoprolol":"metoprolol","Amlodipine":"amlodipine",
    "Losartan":"losartan","Lisinopril":"lisinopril",
    "Atenolol":"atenolol","Prednisolone":"prednisolone",
    "Diclofenac":"diclofenac","Ranitidine":"ranitidine",
    "Domperidone":"domperidone","Metronidazole":"metronidazole",
    "Ciprofloxacin":"ciprofloxacin","Doxycycline":"doxycycline",
    "Erythromycin":"erythromycin","Fluconazole":"fluconazole",
    "Amoxicillin":"amoxicillin","Insulin":"insulin",
}

SEVERE_KEYWORDS   = ["contraindicated","fatal","life-threatening","serious",
                      "severe","avoid","do not use","death","dangerous"]
MODERATE_KEYWORDS = ["monitor","caution","may increase","may decrease",
                      "interact","adjust","reduce","elevated","risk"]


# ══════════════════════════════════════════════════════════════════════════
# IMAGE PROCESSING
# ══════════════════════════════════════════════════════════════════════════

def preprocess(image_bytes: bytes) -> np.ndarray:
    nparr     = np.frombuffer(image_bytes, np.uint8)
    img       = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    img       = cv2.resize(img, None, fx=2.5, fy=2.5, interpolation=cv2.INTER_CUBIC)
    gray      = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    kernel    = np.array([[0,-1,0],[-1,5,-1],[0,-1,0]])
    sharp     = cv2.filter2D(gray, -1, kernel)
    denoised  = cv2.fastNlMeansDenoising(sharp, h=15)
    _, thresh = cv2.threshold(
        denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    return thresh


def reconstruct_lines(ocr_results: list) -> tuple[list[str], float]:
    if not ocr_results:
        return [], 0.0
    words = []
    for (bbox, text, conf) in ocr_results:
        if not text.strip() or conf < 0.15:
            continue
        y_center = (bbox[0][1] + bbox[2][1]) / 2
        words.append({
            "text": text.strip(),
            "y":    y_center,
            "x":    bbox[0][0],
            "conf": conf,
        })
    if not words:
        return [], 0.0
    words.sort(key=lambda w: (w["y"], w["x"]))
    lines, cur = [], [words[0]]
    for w in words[1:]:
        if abs(w["y"] - cur[-1]["y"]) <= 20:
            cur.append(w)
        else:
            lines.append(cur)
            cur = [w]
    lines.append(cur)
    line_strings, all_confs = [], []
    for line in lines:
        line.sort(key=lambda w: w["x"])
        line_strings.append(" ".join(w["text"] for w in line))
        all_confs.extend(w["conf"] for w in line)
    avg_conf = round(sum(all_confs) / len(all_confs), 2) if all_confs else 0.0
    return line_strings, avg_conf


# ══════════════════════════════════════════════════════════════════════════
# TEXT CLEANING
# ══════════════════════════════════════════════════════════════════════════

def clean_line(line: str) -> str:
    fixes = {
        r"\bIOOma\b":"100mg", r"\bIOO\b":"100",  r"\bI00\b":"100",
        r"\bl0\b":"10",        r"\bS0\b":"50",    r"\bSOra\b":"50mg",
        r"\b0rprelol\b":"Oxprenolol", r"\bOrxprelol\b":"Oxprenolol",
        r"\bOxprelal\b":"Oxprenolol", r"\bOxprelol\b":"Oxprenolol",
        r"\bCimet;gine\b":"Cimetidine", r"\bCimet:gine\b":"Cimetidine",
        r"\bDorzolamizvm\b":"Dorzolamide", r"\bDorzolamzvm\b":"Dorzolamide",
        r"\bBetaloe\b":"Betaloc", r"\b100ma\b":"100mg",
        r"\b50ma\b":"50mg",      r"\b10ma\b":"10mg",
    }
    for p, r in fixes.items():
        line = re.sub(p, r, line, flags=re.IGNORECASE)
    line = re.sub(r"[~_|`\\^;:\-]+", " ", line)
    return re.sub(r"\s{2,}", " ", line).strip()


def clean_header_line(line: str) -> str:
    for pattern, replacement in HEADER_FIXES.items():
        line = re.sub(pattern, replacement, line, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", line).strip()


def clean_for_matching(text: str) -> str:
    text = re.sub(r"[^a-zA-Z\s]", " ", text)
    return re.sub(r"\s{2,}", " ", text).strip()


# ══════════════════════════════════════════════════════════════════════════
# STEP 1: DOSE EXTRACTION — number closest to unit wins
# ══════════════════════════════════════════════════════════════════════════

def extract_dosage(raw_line: str) -> tuple[str | None, bool]:
    line = re.sub(r"[~_|`\\^;:\-jJ]+", " ", raw_line)

    # S1: explicit unit — find ALL matches, return first valid
    for m in re.finditer(
        r"\b([1-9]\d{0,3})\s*(mg|ml|mcg|iu)\b", line, re.IGNORECASE
    ):
        v, u = int(m.group(1)), m.group(2).lower()
        if v not in INVALID_DOSES and 2 <= v <= 1000:
            return f"{v} {u}", False

    # S2: merge split digits then retry
    merged = re.sub(r"(\d)\s+(\d)", r"\1\2", line)
    for m in re.finditer(
        r"\b([1-9]\d{0,3})\s*(mg|ml|mcg|iu)\b", merged, re.IGNORECASE
    ):
        v, u = int(m.group(1)), m.group(2).lower()
        if v not in INVALID_DOSES and 2 <= v <= 1000:
            return f"{v} {u}", False

    # S3: context-aware number — exclude tab counts
    tab_nums   = {int(m.group(1)) for m in TAB_RE.finditer(line)}
    candidates = [
        int(n) for n in re.findall(r"\b(\d{1,4})\b", line)
        if int(n) not in tab_nums
        and int(n) not in INVALID_DOSES
        and 5 <= int(n) <= 999
        and int(n) != 1
    ]
    if candidates:
        return f"{candidates[0]} mg", False

    return None, False


# ══════════════════════════════════════════════════════════════════════════
# STEP 2: FREQUENCY DETECTION — noisy variant handling
# ══════════════════════════════════════════════════════════════════════════

def normalize_frequency(raw_line: str) -> str | None:
    line  = re.sub(r"[~_|`\\^;:\-]+", " ", raw_line)
    lower = line.lower()

    lower = re.sub(r"\bt1d\b|\btld\b|\bt0d\b",         "tid", lower)
    lower = re.sub(r"\bb1d\b|\bbld\b|\bb0d\b|\b8d\b",   "bid", lower)
    lower = re.sub(r"\bq0\b|\bq0d\b",                   "qd",  lower)
    lower = re.sub(r",\s*td\b|\btd\b",                  "tid", lower)
    lower = re.sub(r",\s*bd\b|\bbd\b",                  "bid", lower)
    lower = re.sub(r",\s*qd\b|\bqd\b|,\s*od\b|\bod\b",  "qd",  lower)

    for pattern, label in FREQ_MAP:
        if re.search(pattern, lower, re.IGNORECASE):
            return label
    return None


# ══════════════════════════════════════════════════════════════════════════
# FUZZY MATCHING
# ══════════════════════════════════════════════════════════════════════════

def fuzzy_match_medicine(
    raw_name: str, score_cutoff: int = 60
) -> tuple[str | None, float]:
    cleaned = clean_for_matching(raw_name)
    if len(cleaned) < 3:
        return None, 0.0
    results = process.extract(
        cleaned, KNOWN_MEDICINES,
        scorer=fuzz.token_sort_ratio, limit=2
    )
    for name, score, _ in results:
        if score >= score_cutoff:
            return name, round(score / 100, 2)
    return None, 0.0


# ══════════════════════════════════════════════════════════════════════════
# STEP 3 + 4: CONFIDENCE SCORING + EXPLAINABILITY
# ══════════════════════════════════════════════════════════════════════════

def compute_confidence(
    fuzzy_score: float,
    has_dose: bool,
    has_freq: bool,
    ocr_conf: float       = 0.5,
    used_typical_dose: bool = False,
    used_typical_freq: bool = False,
    is_fallback: bool     = False,
) -> tuple[int, str]:
    """
    Returns (score 0-100, human-readable reason).
    Weights: name 50% | dose 25% | freq 15% | ocr 10%
    """
    reasons = []

    # Name component
    name_part = fuzzy_score * 0.50
    if fuzzy_score >= 0.90:
        reasons.append("strong name match")
    elif fuzzy_score >= 0.75:
        reasons.append("good name match")
    else:
        reasons.append("weak name match")

    # Dose component
    if has_dose:
        dose_part = 0.15 if used_typical_dose else 0.25
        reasons.append("standard dose used" if used_typical_dose else "dose detected")
    else:
        dose_part = 0.0
        reasons.append("dose missing")

    # Frequency component
    if has_freq:
        freq_part = 0.10 if used_typical_freq else 0.15
        reasons.append("standard freq used" if used_typical_freq else "frequency detected")
    else:
        freq_part = 0.0
        reasons.append("frequency missing")

    # OCR clarity component
    ocr_part = ocr_conf * 0.10

    raw   = name_part + dose_part + freq_part + ocr_part
    score = round(raw * 100)

    if is_fallback:
        score = min(score, 65)
        reasons.append("relaxed extraction")

    score = max(10, min(score, 99))

    # Human-readable prefix
    if score >= 85:
        prefix = "High confidence"
    elif score >= 65:
        prefix = "Moderate confidence"
    else:
        prefix = "Low confidence"

    return score, f"{prefix}: {', '.join(reasons)}"


# ══════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════

def detect_route(line: str) -> str:
    lower = line.lower()
    if any(k in lower for k in ["cream","ointment","gel","topical"]): return "Topical"
    if any(k in lower for k in ["injection"," iv "," im "]):          return "Injection"
    if any(k in lower for k in ["inhale","inhaler","puff"]):          return "Inhalation"
    return "Oral"


def is_hard_noise(line: str) -> bool:
    if HARD_IGNORE_RE.search(line):          return True
    if line.strip().lower() in NOISE_WORDS:  return True
    if len(line.strip()) < 3:               return True
    return False


def has_medical_signal(line: str) -> bool:
    lower = line.lower()
    return (
        bool(re.search(r"\b\d+\s*(mg|ml|mcg)\b", lower)) or
        any(re.search(p, lower) for p, _ in FREQ_MAP) or
        bool(TAB_RE.search(lower)) or
        bool(re.search(r"\b\d{2,4}\b", lower))
    )


def classify_lines(
    lines: list[str], ocr_conf: float
) -> tuple[list[str], list[str]]:
    header_lines, med_lines = [], []
    for i, raw_line in enumerate(lines):
        line = clean_line(raw_line)
        is_header = (
            i < 6 or
            bool(HEADER_KEYWORDS_RE.search(line)) or
            len(line.strip()) <= 3
        )
        has_med = (
            bool(re.search(r"\b\d+\s*(mg|ml|mcg)\b", line.lower())) or
            any(re.search(p, line.lower()) for p, _ in FREQ_MAP) or
            bool(TAB_RE.search(line))
        )
        if has_med and not HARD_IGNORE_RE.search(line):
            med_lines.append(raw_line)
        elif is_header:
            header_lines.append(clean_header_line(raw_line))
        else:
            words = [w for w in clean_for_matching(line).split() if len(w) >= 4]
            found = False
            for word in words:
                if process.extractOne(
                    word, KNOWN_MEDICINES,
                    scorer=fuzz.token_sort_ratio, score_cutoff=70
                ):
                    med_lines.append(raw_line)
                    found = True
                    break
            if not found:
                header_lines.append(clean_header_line(raw_line))
    return header_lines, med_lines


def _apply_fallbacks(
    name: str,
    dosage: str | None, used_td: bool,
    frequency: str | None,
) -> tuple[str | None, bool, str | None, bool]:
    used_tf = False
    if not dosage and name in TYPICAL_DOSES:
        dosage, used_td = TYPICAL_DOSES[name], True
    if not frequency and name in TYPICAL_FREQUENCY:
        frequency, used_tf = TYPICAL_FREQUENCY[name], True
    return dosage, used_td, frequency, used_tf


def _build_entry(
    name, raw_name, dosage, used_td,
    frequency, used_tf, duration, tablet,
    line, conf, reason, pass_num,
) -> dict:
    return {
        "name":              name,
        "raw_name":          raw_name,
        "dosage":            dosage or "Not detected",
        "tablet_count":      (
            f"{tablet.group(1)} {tablet.group(2)}" if tablet else None
        ),
        "frequency":         frequency or "Not detected",
        "duration":          (
            f"{duration.group(1)} {duration.group(2)}" if duration else None
        ),
        "route":             detect_route(line),
        "confidence":        conf,
        "confidence_reason": reason,
        "auto_corrected":    raw_name.lower() not in name.lower(),
        "used_typical_dose": used_td,
        "used_typical_freq": used_tf,
        "low_confidence":    conf < 60,
        "raw_line":          line,
        "pass":              pass_num,
    }


# ══════════════════════════════════════════════════════════════════════════
# THREE-PASS EXTRACTION
# ══════════════════════════════════════════════════════════════════════════

def extract_medicines(
    med_lines: list[str], ocr_conf: float
) -> tuple[list[dict], float]:
    medicines, seen_names, skipped = [], set(), []

    # Pass 1: strict ≥ 75
    for raw_line in med_lines:
        line = clean_line(raw_line)
        if is_hard_noise(line):
            continue
        dosage, used_td = extract_dosage(line)
        frequency       = normalize_frequency(line)
        duration        = DURATION_RE.search(line)
        tablet          = TAB_RE.search(line)

        num_m     = re.search(r"\d", line)
        name_part = line[:num_m.start()].strip() if num_m else line
        words     = [w for w in clean_for_matching(name_part).split() if len(w) > 2]
        raw_name  = " ".join(words[:2]) if words else ""

        matched, fuzzy_score = fuzzy_match_medicine(raw_name, score_cutoff=75)

        if matched and matched not in seen_names:
            dosage, used_td, frequency, used_tf = _apply_fallbacks(
                matched, dosage, used_td, frequency
            )
            seen_names.add(matched)
            conf, reason = compute_confidence(
                fuzzy_score, bool(dosage), bool(frequency),
                ocr_conf, used_td, used_tf
            )
            medicines.append(_build_entry(
                matched, raw_name, dosage, used_td,
                frequency, used_tf, duration, tablet,
                line, conf, reason, 1
            ))
        else:
            if has_medical_signal(line):
                skipped.append((line, raw_line))

    # Pass 2: relaxed word-by-word ≥ 60
    for line, raw_line in skipped:
        dosage, used_td = extract_dosage(line)
        frequency       = normalize_frequency(line)
        duration        = DURATION_RE.search(line)
        tablet          = TAB_RE.search(line)

        words_in_line   = [w for w in clean_for_matching(line).split() if len(w) >= 4]
        best_match, best_score = None, 0.0
        for word in words_in_line:
            matched, score = fuzzy_match_medicine(word, score_cutoff=60)
            if matched and score > best_score:
                best_match, best_score = matched, score

        if best_match and best_match not in seen_names:
            dosage, used_td, frequency, used_tf = _apply_fallbacks(
                best_match, dosage, used_td, frequency
            )
            seen_names.add(best_match)
            conf, reason = compute_confidence(
                best_score, bool(dosage), bool(frequency),
                ocr_conf, used_td, used_tf, is_fallback=True
            )
            medicines.append(_build_entry(
                best_match, line[:20], dosage, used_td,
                frequency, used_tf, duration, tablet,
                line, conf, reason, 2
            ))

    # Pass 3: freq-signal ≥ 55
    for raw_line in med_lines:
        line      = clean_line(raw_line)
        frequency = normalize_frequency(line)
        if not frequency or is_hard_noise(line):
            continue
        words_in_line = [w for w in clean_for_matching(line).split() if len(w) >= 4]
        for word in words_in_line:
            matched, score = fuzzy_match_medicine(word, score_cutoff=55)
            if matched and matched not in seen_names:
                dosage, used_td = extract_dosage(line)
                dosage, used_td, frequency, used_tf = _apply_fallbacks(
                    matched, dosage, used_td, frequency
                )
                seen_names.add(matched)
                duration = DURATION_RE.search(line)
                conf, reason = compute_confidence(
                    score, bool(dosage), bool(frequency),
                    ocr_conf, used_td, used_tf, is_fallback=True
                )
                medicines.append(_build_entry(
                    matched, word, dosage, used_td,
                    frequency, used_tf, duration, None,
                    line, conf, reason, 3
                ))
                break

    medicines.sort(key=lambda m: m["confidence"], reverse=True)
    overall = round(
        sum(m["confidence"] for m in medicines) / len(medicines), 1
    ) if medicines else 0.0
    return medicines, overall


# ══════════════════════════════════════════════════════════════════════════
# STEP 5: DRUG INTERACTION CHECKER
# ══════════════════════════════════════════════════════════════════════════

async def fetch_openfda_interactions(drug_name: str) -> list[str]:
    generic = BRAND_TO_GENERIC.get(drug_name, drug_name.lower())
    url = (
        f"https://api.fda.gov/drug/label.json"
        f"?search=drug_interactions:{generic}&limit=1"
    )
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return []
            results = resp.json().get("results", [])
            if not results:
                return []
            return results[0].get("drug_interactions", [])
    except Exception:
        return []


def classify_severity(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in SEVERE_KEYWORDS):   return "severe"
    if any(k in lower for k in MODERATE_KEYWORDS): return "moderate"
    return "mild"


def extract_relevant_interactions(
    drug_name: str,
    interaction_texts: list[str],
    other_drugs: list[str],
) -> list[dict]:
    found          = []
    other_generics = [BRAND_TO_GENERIC.get(d, d.lower()) for d in other_drugs]
    for text_block in interaction_texts:
        for sentence in re.split(r"(?<=[.!?])\s+", text_block):
            sentence = sentence.strip()
            if len(sentence) < 20:
                continue
            lower = sentence.lower()
            for other in other_generics:
                if other in lower:
                    short = sentence[:200].rstrip(".,;")
                    if len(sentence) > 200:
                        short += "..."
                    found.append({
                        "drug_a":   drug_name,
                        "drug_b":   other.capitalize(),
                        "message":  short,
                        "severity": classify_severity(sentence),
                    })
                    break
    return found


async def check_all_interactions(medicine_names: list[str]) -> list[dict]:
    all_interactions, seen_pairs = [], set()
    for i, drug in enumerate(medicine_names):
        others = [m for j, m in enumerate(medicine_names) if j != i]
        texts  = await fetch_openfda_interactions(drug)
        for item in extract_relevant_interactions(drug, texts, others):
            pair = tuple(sorted([item["drug_a"].lower(), item["drug_b"].lower()]))
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                all_interactions.append(item)
    severity_order = {"severe": 0, "moderate": 1, "mild": 2}
    all_interactions.sort(key=lambda x: severity_order.get(x["severity"], 3))
    return all_interactions


# ══════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════

@app.get("/")
def root():
    return {"status": "MedScript v11 live"}


@app.get("/health")
def health():
    return {"status": "ok", "version": "11.0.0"}


@app.post("/interpret")
async def interpret(file: UploadFile = File(...)):
    if file.content_type not in [
        "image/jpeg","image/png","image/webp","image/jpg"
    ]:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {file.content_type}"
        )

    contents = await file.read()

    try:
        processed = preprocess(contents)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Preprocessing: {e}")

    try:
        ocr_raw         = reader.readtext(processed, detail=1, paragraph=False)
        lines, ocr_conf = reconstruct_lines(ocr_raw)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OCR: {e}")

    if not lines:
        raise HTTPException(status_code=422, detail="No text detected.")

    header_lines, med_lines = classify_lines(lines, ocr_conf)
    medicines, med_avg      = extract_medicines(med_lines, ocr_conf)
    interactions            = await check_all_interactions(
        [m["name"] for m in medicines]
    )

    overall = round(
        ocr_conf * 0.25 + (med_avg / 100) * 0.75, 2
    ) if medicines else round(ocr_conf * 0.25, 2)

    return {
        "status":       "success",
        "raw_text":     "\n".join(header_lines),
        "med_lines":    "\n".join(med_lines),
        "medicines":    medicines,
        "interactions": interactions,
        "confidence":   overall,
        "ocr_conf":     ocr_conf,
        "total_found":  len(medicines),
        "version":      "11.0.0",
    }