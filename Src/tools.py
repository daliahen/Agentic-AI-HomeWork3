import requests
import ast
import operator
import re
# from config import OPENWEATHER_API_KEY, EXCHANGE_RATE_API_KEY
from dotenv import load_dotenv
import os
from openai import OpenAI
from pydantic import ValidationError
from Src.models import ReviewAnalysis

load_dotenv()
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
EXCHANGE_RATE_API_KEY = os.getenv("EXCHANGE_RATE_API_KEY")

client = OpenAI()

def _read_prompt_file(filename: str) -> str:
    filepath = os.path.join(os.path.dirname(os.path.dirname(__file__)), filename)
    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    return ""


def _sanitize_city_raw(city: str) -> str:
    """Basic city sanitizer:
    - Trim whitespace
    - Remove surrounding punctuation like braces, commas, quotes
    - Keep reasonable characters (letters, spaces, hyphens, apostrophes)
    - Collapse multiple spaces
    """
    if not city:
        return city
    # Remove surrounding punctuation
    city = city.strip()
    city = city.strip("{}[],\"'`")

    # Extract letter-like tokens (Latin letters, spaces, hyphen, apostrophe)
    tokens = re.findall(r"[A-Za-z\- '\u00C0-\u017F]+", city)
    if not tokens:
        # fallback to removing only obvious trailing punctuation
        city = re.sub(r"[{}\[\],]+$", "", city).strip()
        return city
    clean = " ".join(tokens).strip()
    # Collapse multiple spaces
    clean = re.sub(r"\s+", " ", clean)
    return clean


def getWeather(city: str) -> str:
    print("getWeather called with city: " + str(city))
    if not OPENWEATHER_API_KEY:
        return "Error: OPENWEATHER_API_KEY is not set."

    # sanitize city to avoid characters that break the API endpoint (e.g., trailing commas/braces)
    clean_city = _sanitize_city_raw(city)
    print("getWeather sanitized city -> '" + clean_city + "'")

    url = "https://api.openweathermap.org/data/2.5/weather"
    params = {
        'q': clean_city,
        'appid': OPENWEATHER_API_KEY,
        'units': 'metric'
    }
    try:
        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            temp = data['main']['temp']
            desc = data['weather'][0]['description']
            return f"The weather in {clean_city} is {desc} with a temperature of {temp}°C."
        elif response.status_code == 404:
            return f"Could not fetch weather for {clean_city}. HTTP Status: 404 (city not found)"
        else:
            return f"Could not fetch weather for {clean_city}. HTTP Status: {response.status_code}"
    except Exception as e:
        return f"Error fetching weather: {e}"


def calculateMath(expression: str) -> str:
    print("calculateMath called with expression: " + expression)
    try:
        allowed_operators = {
            ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
            ast.Div: operator.truediv, ast.Pow: operator.pow, ast.BitXor: operator.xor,
            ast.USub: operator.neg
        }

        def _eval(node):
            if isinstance(node, ast.Constant):
                return node.value
            elif isinstance(node, ast.BinOp):
                return allowed_operators[type(node.op)](_eval(node.left), _eval(node.right))
            elif isinstance(node, ast.UnaryOp):
                return allowed_operators[type(node.op)](_eval(node.operand))
            else:
                raise TypeError(f"Unsupported math operation: {type(node).__name__}")

        result = _eval(ast.parse(expression, mode='eval').body)
        return str(result)
    except Exception as e:
        return f"Error calculating math expression: {e}"


def getExchangeRate(currencyCode: str) -> str:
    print("getExchangeRate called with currencyCode: " + currencyCode)
    if not EXCHANGE_RATE_API_KEY:
        return "Error: EXCHANGE_RATE_API_KEY is not set."

    url = f"https://v6.exchangerate-api.com/v6/{EXCHANGE_RATE_API_KEY}/latest/{currencyCode.upper()}"
    try:
        response = requests.get(url)
        if response.status_code == 200:
            data = response.json()
            if 'conversion_rates' in data and 'ILS' in data['conversion_rates']:
                rate = data['conversion_rates']['ILS']
                return f"1 {currencyCode.upper()} is equal to {rate} ILS."
            else:
                return f"Could not find exchange rate to ILS for {currencyCode.upper()}."
        else:
            return f"Could not fetch exchange rate. HTTP Status: {response.status_code}"
    except Exception as e:
        return f"Error fetching exchange rate: {e}"


def analyzeReview(reviewText: str) -> str:
    print(f"analyzeReview called with reviewText: {reviewText}")
    system_prompt = _read_prompt_file("REVIEW_ANALYZER_PROMPT.md")
    correction_prompt = _read_prompt_file("Self-Correction-prompt.md")
    
    try:
        response = client.beta.chat.completions.parse(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": reviewText}
            ],
            response_format=ReviewAnalysis,
        )
        parsed_analysis = response.choices[0].message.parsed
        
        # Validation: Check for logical inconsistency
        is_inconsistent = False
        if parsed_analysis.overall_sentiment == "Negative" and parsed_analysis.score >= 7:
            is_inconsistent = True
        elif parsed_analysis.overall_sentiment == "Positive" and parsed_analysis.score <= 4:
            is_inconsistent = True
            
        if is_inconsistent:
            print("Logical inconsistency detected. Triggering self-correction...")
            flawed_json = parsed_analysis.model_dump_json(indent=2)
            correction_content = correction_prompt.replace("{user_review}", reviewText).replace("{flawed_json}", flawed_json)
            
            correction_response = client.beta.chat.completions.parse(
                model="gpt-4o-mini",
                messages=[
                    {"role": "user", "content": correction_content}
                ],
                response_format=ReviewAnalysis,
            )
            parsed_analysis = correction_response.choices[0].message.parsed
            
        return parsed_analysis.model_dump_json(indent=2)
        
    except ValidationError as e:
        return f"Error analyzing review: {e}"
    except Exception as e:
        return f"Unexpected error: {e}"
