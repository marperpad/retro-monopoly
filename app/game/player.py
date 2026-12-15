from dataclasses import dataclass, field

TOKEN_COLORS = [
    "#e63946",
    "#1d7be0",
    "#2a9d4b",
    "#f4a300",
    "#8e44ad",
    "#16a5a5",
    "#e8590c",
    "#6c757d",
]


@dataclass
class Player:
    id: str
    name: str
    color: str
    money: int
    position: int = 0
    properties: list[int] = field(default_factory=list)
    in_jail: bool = False
    jail_turns: int = 0
    bankrupt: bool = False
    connected: bool = True

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "money": self.money,
            "position": self.position,
            "properties": list(self.properties),
            "in_jail": self.in_jail,
            "jail_turns": self.jail_turns,
            "bankrupt": self.bankrupt,
            "connected": self.connected,
        }
