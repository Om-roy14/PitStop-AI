import os
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from groq import Groq

# Load environment variables
load_dotenv()


def _get_groq_client() -> Groq:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY environment variable is not set.")
    return Groq(api_key=api_key)

# =========================================
# PROMPT DEFINITION
# =========================================
SYSTEM_PROMPT = """
Extract the job information from the provided webpage content.

Return ONLY valid JSON in this structure:

{
    "job_title": "",
    "company": "",
    "location": "",
    "salary": "",
    "experience": "",
    "job_type": "",
    "job_description": "",
    "responsibilities": [],
    "requirements": [],
    "skills": [],
    "perks": "",
    "application_deadline": ""
}

Do not invent information.
If a field is not available, use null.
"""

# =========================================
# SCRAPING & EXTRACTION LOGIC
# =========================================
def get_structured_data(url: str) -> str:
    """Scrapes a URL and uses an LLM to extract structured job data."""

    # 1. Load the webpage content directly with a bounded timeout
    response_http = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; PitStopAI/1.0)"},
        timeout=15,
    )
    response_http.raise_for_status()
    soup = BeautifulSoup(response_http.text, "html.parser")
    scraped_data = soup.get_text(separator="\n", strip=True)

    # 2. Extract structured data using Groq
    client = _get_groq_client()
    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT.strip()},
            {"role": "user", "content": scraped_data}
        ]
    )

    # 3. Return the raw JSON string
    structured_data = response.choices[0].message.content.strip()
    return structured_data