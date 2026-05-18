"""Calculator Skill — 安全地执行数学表达式计算."""

import ast
import math
import operator

from skills.skill_base import Skill, SkillManifest

ALLOWED_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Mod: operator.mod,
}

ALLOWED_FUNCS = {"abs", "round", "min", "max", "int", "float"}


def _safe_eval(expr: str) -> float:
    tree = ast.parse(expr.strip(), mode="eval")

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_FUNCS:
                raise ValueError(f"不允许的函数调用: {ast.unparse(node)}")

    def _eval(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.BinOp):
            return ALLOWED_OPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp):
            return ALLOWED_OPS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.Call):
            func = getattr(math, node.func.id, None) or getattr(
                __builtins__, node.func.id, None
            )
            args = [_eval(a) for a in node.args]
            return func(*args) if func else 0
        raise ValueError(f"不支持的表达式: {ast.unparse(node)}")

    return _eval(tree.body)


class Skill(Skill):
    """Calculator Skill — 安全的数学表达式计算."""

    async def execute(self, expression: str = "", **kwargs) -> str:
        try:
            result = _safe_eval(expression)
            if isinstance(result, float) and result == int(result):
                result = int(result)
            return str(result)
        except Exception as e:
            return f"计算错误: {e}"
