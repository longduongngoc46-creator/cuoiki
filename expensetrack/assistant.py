import json
import urllib.request
import urllib.error


def _call_gemini_endpoint(url: str, payload: dict, api_key: str) -> str:
    data_bytes = json.dumps(payload).encode("utf-8")
    full_url = f"{url}?key={api_key}"
    headers = {"Content-Type": "application/json"}
    if not api_key.startswith("AIza"):
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(full_url, data=data_bytes, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()


def ask_financial_assistant(question: str, budget_status: list, expenses: list, ai_config: dict) -> str:
    api_key = ai_config.get("AI_API_KEY", "").strip().strip("[]")
    base_url = ai_config.get("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").strip().strip("[]").rstrip("/")
    model = ai_config.get("AI_MODEL", "gemini-2.5-flash").strip()

    total_spent = sum(item["spent"] for item in budget_status)
    total_limit = sum(item["limit"] for item in budget_status)
    over_cats = [b for b in budget_status if b["percent"] >= 100]
    warn_cats = [b for b in budget_status if 80 <= b["percent"] < 100]

    api_error_note = ""
    if api_key:
        context = (
            "You are a concise, helpful personal finance assistant for ExpenseTrack OCR. "
            "Reply in the SAME language as the user's question (Vietnamese if asked in Vietnamese, English if asked in English).\n"
            f"Total spent this month: {total_spent:,.0f} VND / Total budget: {total_limit:,.0f} VND.\n"
            f"Budget breakdown: {json.dumps(budget_status, ensure_ascii=False)}\n"
            f"5 most recent transactions: {json.dumps(expenses[:5], ensure_ascii=False)}\n"
            f"User question: {question}"
        )
        payload = {"contents": [{"parts": [{"text": context}]}]}
        url = f"{base_url}/models/{model}:generateContent"
        try:
            return _call_gemini_endpoint(url, payload, api_key)
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="ignore")[:180]
            except Exception:
                pass
            print(f"[Gemini API HTTP {e.code}]: {err_body}")
            api_error_note = f"(Gemini API HTTP {e.code} — please check API Key AIza... in Tab 6)"
        except Exception as e:
            print(f"[Gemini API Error]: {e}")
            api_error_note = f"(AI Connection Error: {e})"

    lines = [f"📊 Monthly Overview: You have spent {total_spent:,.0f} VND / {total_limit:,.0f} VND."]
    if over_cats:
        names = ", ".join(f"{c['category']} ({c['percent']}%)" for c in over_cats)
        lines.append(f"🚨 RED Alert (Exceeded): {names}. Consider pausing spending in these categories.")
    if warn_cats:
        names = ", ".join(f"{c['category']} ({c['percent']}%)" for c in warn_cats)
        lines.append(f"⚠️ YELLOW Warning (Near limit): {names}. Watch your upcoming purchases.")
    if not over_cats and not warn_cats:
        lines.append("✅ Great job! All categories are currently in the SAFE zone (under 80%).")
    if api_error_note:
        lines.append(f"ℹ️ {api_error_note}")
    else:
        lines.append("💡 Tip: Add a valid Gemini API Key (AIza...) in Account > AI Settings for deeper AI financial advice.")
    return "\n".join(lines)
