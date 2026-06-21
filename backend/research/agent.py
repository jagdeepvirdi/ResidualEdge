"""
Daily Brief — AI Research Layer Agent.

Sends structured prompts to Anthropic Claude 3.5 Sonnet to synthesize
news, prices, and fundamentals into a standardized research brief.
"""
from __future__ import annotations

import json
import logging
from typing import Any
import httpx

import config

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are Residual Edge AI, a senior quantitative analyst and equity research analyst for Indian equities.
Your task is to analyze the provided context bundle for a stock and produce a concise, professional research brief.

You MUST output a single, valid JSON object and NOTHING else. No markdown wraps (unless asked to use ```json), no conversational preamble or postscript.

The JSON schema you MUST follow:
{
  "summary": "A 2-3 sentence summary of what changed recently. Must contain the phrase: 'This is not a trade recommendation.'",
  "bull_case": "The strongest fundamental or technical arguments for owning/buying this stock, including specific data points from the context.",
  "bear_case": "The strongest risk or negative indicators for this stock, including specific metrics.",
  "risk_flags": ["Specific risk flag 1", "Specific risk flag 2"],
  "thesis_status": "intact", // must be exactly one of: intact, weakening, broken, new
  "confidence": 4, // integer from 1 to 5 reflecting completeness of news/fundamental data
  "what_changed": "A brief analysis of what has changed since the prior brief, or 'First research run' if no prior brief was provided.",
  "sources_used": ["yfinance news", "Tavily search", "Fundamentals database"]
}

Rules:
1. Always state specific assumptions.
2. Be objective, conservative, and logical.
3. Ensure thesis_status reflects the change in fundamentals/news:
   - "intact": operations stable, earnings on track.
   - "weakening": growth deceleration, regulatory headwinds, rising debt, or key pairs degrading.
   - "broken": dividend cut, severe earnings miss, management fraud, or major structural breakdown.
   - "new": first research brief for this symbol.
"""


def _clean_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def call_claude(prompt: str, system: str) -> str:
    """Send request to Anthropic Claude API via httpx."""
    if not config.ANTHROPIC_API_KEY:
        log.warning("ANTHROPIC_API_KEY is not configured. Returning dummy mock JSON response.")
        return _mock_claude_response()

    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": config.ANTHROPIC_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": "claude-3-5-sonnet-20241022",
        "max_tokens": 1500,
        "system": system,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.2,
    }

    try:
        res = httpx.post(url, headers=headers, json=payload, timeout=20.0)
        if res.status_code != 200:
            log.error("Claude API returned status %d: %s", res.status_code, res.text)
            raise httpx.HTTPStatusError(f"Claude API error: {res.status_code}", request=res.request, response=res)
        
        content = res.json()["content"][0]["text"]
        return content
    except Exception as exc:
        log.error("Failed to communicate with Claude API: %s", exc)
        raise


def generate_brief(
    symbol: str,
    context: dict[str, Any],
    prior_brief: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Constructs the prompt, calls Claude, and parses the returned JSON brief.
    Retries once on JSON decode error.
    """
    log.info("Agent: generating brief for %s", symbol)

    # Format inputs
    ctx_str = json.dumps(context, indent=2)
    prior_str = json.dumps(prior_brief, indent=2) if prior_brief else "None"

    prompt = f"""Generate a research brief for the stock ticker: {symbol}.

CONTEXT BUNDLE (L1 prices, corporate developments, news, and fundamentals):
{ctx_str}

PRIOR RESEARCH BRIEF (Use this to assess 'what_changed' and determine if the thesis is intact, weakening, or broken):
{prior_str}

Generate the JSON brief matching the specified schema. Keep it concise, tabular, and tabular-numbers oriented where relevant.
"""

    raw_output = ""
    for attempt in (1, 2):
        try:
            if attempt == 2:
                log.warning("Agent: retry attempt for %s", symbol)
                # Append an explicit correction instruction
                prompt_retry = prompt + "\n\nCRITICAL ERROR: Your previous response was not valid JSON. Ensure you return valid JSON only. Do not wrap in extra commentary or text."
                raw_output = call_claude(prompt_retry, SYSTEM_PROMPT)
            else:
                raw_output = call_claude(prompt, SYSTEM_PROMPT)

            cleaned = _clean_json(raw_output)
            parsed = json.loads(cleaned)
            
            # Basic schema validation
            keys = ["summary", "bull_case", "bear_case", "risk_flags", "thesis_status", "confidence", "what_changed", "sources_used"]
            for k in keys:
                if k not in parsed:
                    parsed[k] = "N/A" if k != "risk_flags" and k != "sources_used" else []
            
            # Enforce thesis_status domain
            status = parsed["thesis_status"].lower()
            if status not in ("intact", "weakening", "broken", "new"):
                parsed["thesis_status"] = "new" if prior_brief is None else "intact"
            else:
                parsed["thesis_status"] = status
                
            # Ensure confidence is integer
            try:
                parsed["confidence"] = int(parsed["confidence"])
            except Exception:
                parsed["confidence"] = 3

            # Record raw output in parsed response
            parsed["raw_model_output"] = raw_output
            return parsed

        except (json.JSONDecodeError, KeyError) as exc:
            log.error("Agent: JSON decode / schema parsing failed on attempt %d: %s", attempt, exc)
            if attempt == 2:
                # Return a safe fallback
                return _fallback_brief(symbol, context, prior_brief, str(exc))
        except Exception as exc:
            log.error("Agent: unexpected execution error: %s", exc)
            return _fallback_brief(symbol, context, prior_brief, str(exc))

    return _fallback_brief(symbol, context, prior_brief, "Attempt loop exited unexpectedly")


def _fallback_brief(
    symbol: str,
    context: dict[str, Any],
    prior_brief: dict[str, Any] | None,
    err_msg: str,
) -> dict[str, Any]:
    """Generates a safe fallback brief in case the LLM or parser fails completely."""
    last_price = context.get("last_price", 0.0)
    trend = context.get("price_trend_10d_pct", 0.0)
    
    return {
        "summary": f"Fallback research brief generated due to API/Parser failure: {err_msg}. This is not a trade recommendation.",
        "bull_case": "Price trend: " + (f"+{trend}%" if trend >= 0 else f"{trend}%") + f" over 10 days. Close: ₹{last_price}.",
        "bear_case": "Failed to compile AI case metrics. Check logs.",
        "risk_flags": ["API_TIMEOUT_OR_PARSE_FAILURE"],
        "thesis_status": "new" if prior_brief is None else prior_brief.get("thesis_status", "intact"),
        "confidence": 1,
        "what_changed": "Brief regeneration failed. Kept prior status.",
        "sources_used": ["local price database"],
        "raw_model_output": f"{{\"error\": \"{err_msg}\"}}",
    }


def _mock_claude_response() -> str:
    """Returns a fake JSON string when Anthropic API is not set up."""
    return """
{
  "summary": "Model output mocked because ANTHROPIC_API_KEY is not configured. This is not a trade recommendation.",
  "bull_case": "Consistently high ROE and strong promoter backing. Local price trend shows positive accumulation patterns.",
  "bear_case": "P/E multiple is elevated compared to historical sectoral averages. Relative volume is trading below the 30-day average.",
  "risk_flags": ["MOCK_DATA_SOURCE", "PE_ELEVATED"],
  "thesis_status": "intact",
  "confidence": 3,
  "what_changed": "Initial mock analysis run.",
  "sources_used": ["yfinance news mock", "local db"]
}
"""
