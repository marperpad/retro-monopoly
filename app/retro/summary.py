from dataclasses import dataclass


@dataclass(frozen=True)
class RetroAnswer:
    player_id: str
    player_name: str
    question_id: int
    category: str
    question: str
    answer: str
    turn: int


class RetroSummary:
    """Respuestas de la retrospectiva recogidas durante la partida."""

    def __init__(self) -> None:
        self._answers: list[RetroAnswer] = []

    def __len__(self) -> int:
        return len(self._answers)

    def add(self, answer: RetroAnswer) -> None:
        self._answers.append(answer)

    def to_dict(self) -> dict:
        """Agrupa por categoría y por pregunta, conservando el orden de llegada."""
        categories: dict[str, dict[int, dict]] = {}
        for item in self._answers:
            questions = categories.setdefault(item.category, {})
            entry = questions.setdefault(
                item.question_id, {"question": item.question, "answers": []}
            )
            entry["answers"].append({"player": item.player_name, "answer": item.answer})

        return {
            "total": len(self._answers),
            "by_category": [
                {"category": category, "items": list(questions.values())}
                for category, questions in categories.items()
            ],
        }
