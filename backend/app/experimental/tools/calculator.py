from langchain_core.tools import tool
from app.experimental.tools.arithmetic_evaluator import arithmetic_evaluator

@tool
def calculator(expression: str) -> str:
    """
    Evaluates a mathematical expression.
    Useful for precise calculations (e.g., '6754 * 9922').
    Provide the input as a mathematical string.
    """
    return arithmetic_evaluator.invoke({"code": expression})
