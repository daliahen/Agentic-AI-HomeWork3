from pydantic import BaseModel

class Parameters(BaseModel):
    city : str | None = None
    expression : str | None = None
    currencyCode : str | None = None
    reviewText : str | None = None


class RouterOutput(BaseModel):
    intent : str
    parameters : Parameters
    confidence : float

from typing import Literal, List

class Aspect(BaseModel):
    topic: str
    sentiment: Literal["Positive", "Negative", "Neutral"]
    detail: str

class ReviewAnalysis(BaseModel):
    summary: str
    overall_sentiment: Literal["Positive", "Negative", "Neutral", "Mixed"]
    score: int
    aspects: List[Aspect]

