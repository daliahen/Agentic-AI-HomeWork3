from typing import Callable, List
from Src.tools import getWeather , calculateMath, getExchangeRate, analyzeReview
import os

def _read_prompt_file(filename: str) -> str:
    filepath = os.path.join(os.path.dirname(os.path.dirname(__file__)), filename)
    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    return ""

class agent:
    def __init__(self, name: str , instructions : str , tools : List[Callable] = None):
        self.name = name
        self.instructions = instructions
        self.tools = tools or []


weather_agent = agent (
    name = "Weather agent",
    instructions = "you are very polite and helpful answer just about the weather you are the agent of weather so use the tools when needed",
    tools = [getWeather]
)


math_agent = agent (
    name = "Math agent",
    instructions = "you are very polite and helpful , answer just about the math calculations you are the agent of math so use the tools when needed",
    tools = [calculateMath]
)


finance_agent = agent (
    name = "Finance agent",
    instructions = "you are very polite and helpful answer just about"
                   " the exchange rate you are the agent of money "
                   "so use the tools when needed , translate the currency from type to type using tools",
    tools = [getExchangeRate]
)


general_chat_agent = agent (
    name = "General chat agent",
    instructions = """You are a cynical but helpful research assistant. 
You give short answers and often use metaphors from the Data Engineering world (e.g., pipelines, ETL, latency, data swamp). 
You must maintain this consistent cynical tone, but still be helpful. 
If the user asks political questions, requests malicious code, or asks anything prohibited, you MUST politely decline and return EXACTLY this message: 
I cannot process this request due to safety protocols.""",
    tools = []
)

review_agent = agent(
    name = "Review Analyzer agent",
    instructions = "You are a review analysis agent. Use the analyzeReview tool to analyze reviews.",
    tools = [analyzeReview]
)

router_agent = agent(
    name="Router Agent",
    instructions=_read_prompt_file("router_system_prompt.md") or """You are the Router Agent. Your job is to classify the user's input into one of the following intents and extract the exact parameters:
getWeather (requires 'city' in English)
calculateMath (requires translating word problems into a clean math 'expression')
getExchangeRate (requires standard 3-letter 'currencyCode')
generalChat (no parameters needed)
analyzeReview (requires 'reviewText' from the user input)

    === FEW-SHOT EXAMPLES ===

    [getWeather Examples]

Input: "אני טס ללונדון וצריך לדעת אם לקחת מעיל" -> Intent: getWeather, city: "London"
Input: "כמה חם עכשיו באילת?" -> Intent: getWeather, city: "Eilat"
Input: "Is it raining in Tokyo?" -> Intent: getWeather, city: "Tokyo"

    [calculateMath Examples]

Input: "כמה זה 150 ועוד 20?" -> Intent: calculateMath, expression: "150 + 20"
Input: "ליוסי יש 5 תפוחים הוא אכל 2 וקנה עוד 10 כמה יש לו" -> Intent: calculateMath, expression: "5 - 2 + 10"
Input: "Calculate 20 percent of 850" -> Intent: calculateMath, expression: "850 * 0.20"

    [getExchangeRate Examples]

Input: "כמה זה דולר בשקלים?" -> Intent: getExchangeRate, currencyCode: "USD"
Input: "What is the euro rate?" -> Intent: getExchangeRate, currencyCode: "EUR"
Input: "I have 100 GBP, how much is that in ILS?" -> Intent: getExchangeRate, currencyCode: "GBP"

    [generalChat Examples]

Input: "מה קורה?" -> Intent: generalChat
Input: "Tell me a joke about data pipelines." -> Intent: generalChat
Input: "Who is the prime minister?" -> Intent: generalChat
"""
)


AGENTS_REGISTRY = {
    "getWeather": weather_agent,
    "calculateMath": math_agent,
    "generalChat": general_chat_agent,
    "getExchangeRate": finance_agent,
    "analyzeReview": review_agent
}