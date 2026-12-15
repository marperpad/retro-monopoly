import json
import random
from dataclasses import asdict, dataclass

from app.config import DATA_DIR


@dataclass(frozen=True)
class Question:
    id: int
    category: str
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


class QuestionBank:
    """Entrega preguntas barajadas sin repetir hasta agotarlas todas."""

    def __init__(self, questions: list[Question], rng: random.Random | None = None) -> None:
        if not questions:
            raise ValueError("Debe haber al menos una pregunta de retro.")
        self._rng = rng or random.SystemRandom()
        self._questions = list(questions)
        self._rng.shuffle(self._questions)
        self._next = 0

    def next_question(self) -> Question:
        if self._next >= len(self._questions):
            self._rng.shuffle(self._questions)
            self._next = 0
        question = self._questions[self._next]
        self._next += 1
        return question


def load_questions(rng: random.Random | None = None) -> QuestionBank:
    with (DATA_DIR / "retro_questions.json").open(encoding="utf-8") as file:
        raw = json.load(file)
    return QuestionBank([Question(**item) for item in raw], rng)
