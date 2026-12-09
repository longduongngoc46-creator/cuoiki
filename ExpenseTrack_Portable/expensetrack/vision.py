import base64
import json
import re
import urllib.request
from datetime import datetime
from io import BytesIO

try:
    from PIL import Image, ImageOps, ImageEnhance
except ImportError:
    Image = None

try:
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
except ImportError:
    pytesseract = None


CATEGORY_KEYWORDS = {
    "Food & Drinks": [
        "highlands", "starbucks", "phuc long", "the coffee house", "trà sữa",
        "cafe", "coffee", "cà phê", "nhà hàng", "quán ăn", "phở", "bún", "cơm",
        "pizza", "kfc", "lotteria", "jollibee", "bánh mì", "ăn uống", "restaurant", "tea"
    ],
    "Groceries": [
        "co.opmart", "coopmart", "winmart", "vinmart", "bach hoa xanh", "bách hóa xanh",
        "circle k", "gs25", "7-eleven", "big c", "go!", "aeon", "siêu thị", "tạp hóa", "mart", "supermarket"
    ],
    "Healthcare": [
        "nhà thuốc", "long châu", "pharmacity", "an khang", "paracetamol",
        "bệnh viện", "phòng khám", "thuốc", "y tế", "vitamin", "khẩu trang", "pharmacy", "hospital", "clinic"
    ],
    "Entertainment": [
        "cgv", "lotte cinema", "galaxy", "bhd", "vé xem phim", "cinema",
        "karaoke", "game", "netflix", "spotify", "khu vui chơi", "movie", "ticket"
    ],
    "Transportation": [
        "grab", "be", "xanh sm", "petrolimex", "xăng", "gửi xe", "vé xe", "taxi", "uber", "parking", "fuel"
    ]
}


def auto_categorize(text: str) -> str:
    lower_text = (text or "").lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in lower_text:
                return category
    return "Other"


def parse_receipt_text(text: str) -> dict:
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    store_name = "Unknown"
    for line in lines[:5]:
        if len(line) >= 3 and not re.match(r"^[\d\W]+$", line):
            store_name = line
            break

    date_str = datetime.now().strftime("%Y-%m-%d")
    date_match = re.search(r"(\d{1,2})[/\-](\d{1,2})[/\-](\d{2,4})", text)
    if date_match:
        d, m, y = date_match.groups()
        if len(y) == 2:
            y = "20" + y
        try:
            date_str = datetime(int(y), int(m), int(d)).strftime("%Y-%m-%d")
        except ValueError:
            pass

    total_amount = 0.0
    total_keywords = ["tổng cộng", "tổng tiền", "tổng số tiền", "thanh toán", "total", "tổng", "cộng", "amount due"]
    candidates = []

    for line in lines:
        lower_line = line.lower()
        numbers = re.findall(r"\d{1,3}(?:[.,]\d{3})+|\d{4,}", line)
        for num_str in numbers:
            clean_num = float(re.sub(r"[.,]", "", num_str))
            if 1000 <= clean_num <= 100000000:
                if any(kw in lower_line for kw in total_keywords):
                    total_amount = max(total_amount, clean_num)
                candidates.append(clean_num)

    if total_amount == 0.0 and candidates:
        total_amount = max(candidates)

    return {
        "store_name": store_name,
        "date": date_str,
        "amount": int(total_amount),
        "category": auto_categorize(text),
        "raw_text": text,
    }


def scan_with_gemini(image_bytes: bytes, mime_type: str, ai_config: dict) -> dict:
    api_key = ai_config.get("AI_API_KEY", "").strip().strip("[]")
    base_url = ai_config.get("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").strip().strip("[]").rstrip("/")
    model = ai_config.get("AI_MODEL", "gemini-2.5-flash").strip()

    if not api_key:
        raise ValueError("AI_API_KEY is not configured")

    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    prompt = (
        "Read this receipt image and return ONLY a valid JSON object with these fields: "
        '{"store_name": "store name", "date": "YYYY-MM-DD", "amount": 125000, '
        '"category": "one of: Food & Drinks, Groceries, Healthcare, Entertainment, Transportation, Other", '
        '"note": "short summary of main items", "raw_text": "full receipt text"}. '
        "Do not add markdown or explanations."
    )

    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": mime_type, "data": b64_img}}
            ]
        }]
    }

    url = f"{base_url}/models/{model}:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    if not api_key.startswith("AIza"):
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    parsed = json.loads(text)
    parsed["engine"] = f"Gemini Vision ({model})"
    return parsed


def scan_with_tesseract(image_bytes: bytes) -> dict:
    if Image is None or pytesseract is None:
        raise RuntimeError("Missing Pillow or pytesseract library.")
    img = Image.open(BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img)
    max_width = 1600
    if img.width > max_width:
        ratio = max_width / float(img.width)
        img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)
    img = ImageOps.grayscale(img)
    img = ImageOps.autocontrast(img)
    img = ImageEnhance.Contrast(img).enhance(1.8)
    img = ImageEnhance.Sharpness(img).enhance(2.0)
    try:
        raw_text = pytesseract.image_to_string(img, lang="vie+eng", config="--psm 6")
    except Exception:
        raw_text = pytesseract.image_to_string(img, lang="eng", config="--psm 6")
    parsed = parse_receipt_text(raw_text)
    parsed["note"] = ""
    parsed["engine"] = "Tesseract-OCR"
    return parsed


def scan_receipt(image_bytes: bytes, mime_type: str, ai_config: dict) -> dict:
    if ai_config.get("AI_API_KEY", "").strip():
        try:
            return scan_with_gemini(image_bytes, mime_type, ai_config)
        except Exception as e:
            print(f"[Gemini Vision fallback to Tesseract]: {e}")

    try:
        return scan_with_tesseract(image_bytes)
    except Exception as e:
        raise RuntimeError(f"Unable to scan image (No Gemini Key and Tesseract error: {e})")
