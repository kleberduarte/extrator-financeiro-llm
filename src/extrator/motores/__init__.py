from .base import ErroExtracao, Motor, RespostaMotor
from .regex import MotorRegex


def criar_motor(nome: str, **opcoes) -> Motor:
    if nome == "regex":
        return MotorRegex()
    if nome == "claude":
        from .claude import MotorClaude

        return MotorClaude(**opcoes)
    raise ValueError(f"motor desconhecido: {nome}")


__all__ = ["ErroExtracao", "Motor", "MotorRegex", "RespostaMotor", "criar_motor"]
