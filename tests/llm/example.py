from pydantic import BaseModel

TASK = "example"
PROMPT = "Name the capital of Austria and the river that flows through it."


class CapitalAnswer(BaseModel):
    capital: str
    river: str
