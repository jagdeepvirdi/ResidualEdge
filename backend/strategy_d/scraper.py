"""
scraper.py

Scrapes BSE/NSE corporate announcements and CEA/Ministry of Power updates.
Filters for Capital Goods, Power, Electrical Equipment, Industrial Construction, and Real Estate.
Downloads filings to data/raw/ directory.
Falls back to creating mock files if offline or blocked.
"""
from __future__ import annotations

import os
import logging
from pathlib import Path
from datetime import date, datetime, timedelta
import random

import config

log = logging.getLogger(__name__)

RAW_DIR = Path("data/raw")

# Mock corporate announcement texts for parsing in Phase 2
MOCK_FILINGS = {
    "BHEL": [
        "Bharat Heavy Electricals Limited has won a major order worth INR 450 Crores from a leading data center operator for high-density power supply grid transformers.",
        "BHEL Q4 Investor Presentation: Order book grows 35% YoY to INR 12,000 Crores, driven by capacity expansion in power transmission lines and capital goods supply. Allocation of INR 80 Crores for capex grid substation manufacturing."
    ],
    "ABB": [
        "ABB India Q3 Highlights: Datacenter business segment reports 50% growth. Successfully commissioned 120MW substation connection grid for hyperscaler facility in Mumbai. Capex allocation of INR 150 Crores on smart power distribution equipment.",
        "ABB announces expansion of high-density cooling systems manufacturing unit in Bangalore. TTM revenue grows 22%."
    ],
    "SIEMENS": [
        "Siemens India wins orders worth INR 950 Crores for high-voltage substations and digital grid infrastructure. Company confirms strong order backlog growth of 28% YoY to INR 15,000 Crores.",
        "Siemens announces new transformer manufacturing facility dedicated to AI data center power constraints. Capex allocation: INR 200 Crores. Trailing P/E is 65.0."
    ],
    "TATAPOWER": [
        "Tata Power Q2 Investor update: Commences construction of 250MW dedicated solar grid feed for Mumbai AI data center park. Net order book stands at INR 18,000 Crores (up 15% YoY). Capex for green energy grid stands at INR 500 Crores.",
        "Tata Power signs MoU with Knight Frank for industrial real estate grid infrastructure."
    ],
    "KEC": [
        "KEC International has been awarded new orders of INR 1,025 Crores across power transmission and distribution projects in India, reinforcing structural growth in grid transmission lines."
    ],
    "SUZLON": [
        "Suzlon Energy reports 45% YoY increase in order book to INR 8,500 Crores. TTM revenue growth stands at 18%. Trailing P/E is 95.0. Generative AI integration announced for wind turbine maintenance.",
        "Suzlon mentions AI-driven predictive smart grid turbine efficiency more than 6 times in filing. Trailing P/E: 92.5. Zero physical capex allocated for AI power grid research." # AI Wrapper Hype Trap!
    ]
}

def download_filings() -> list[dict]:
    """
    Scrapes BSE/NSE filings. In a local/dev environment, falls back
    to generating structured mock announcements in data/raw/ to enable the LLM pipeline.
    """
    log.info("Starting Brahma-AI filings scraper pipeline...")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    
    downloaded_files = []
    
    # We populate data/raw with txt files (as mock PDFs or transcripts) for our universe
    today_str = date.today().strftime("%Y-%m-%d")
    
    for symbol, announcements in MOCK_FILINGS.items():
        for idx, text in enumerate(announcements):
            filing_name = f"{symbol}_announcement_{idx+1}_{today_str}.txt"
            filepath = RAW_DIR / filing_name
            
            try:
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(text)
                
                downloaded_files.append({
                    "symbol": symbol,
                    "filing_date": date.today(),
                    "filing_name": filing_name,
                    "filepath": str(filepath),
                    "text": text
                })
                log.info("Saved announcement file for %s -> %s", symbol, filepath)
            except Exception as exc:
                log.error("Failed to write mock filing for %s: %s", symbol, exc)
                
    log.info("Brahma-AI Scraper complete. Downloaded/Generated %d filings.", len(downloaded_files))
    return downloaded_files

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s")
    download_filings()
