"""Tic-tac-toe rules for one Activity instance. No Discord or web code here."""
import time

LINES = ((0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6))
AWAY_AFTER = 15  # seconds without contact before a seat is freed


class Room:
    def __init__(self):
        self.seats = {"X": None, "O": None}  # mark -> {"id", "name"}
        self.seen = {}
        self.wins = {}
        self.starter = "X"
        self.reset()

    def reset(self):
        self.board = [""] * 9
        self.turn = self.starter
        self.winner = None  # "X", "O" or "draw"
        self.line = []

    def mark_of(self, user_id):
        return next((m for m, p in self.seats.items() if p and p["id"] == user_id), None)

    def touch(self, user_id, now=None):
        now = now or time.monotonic()
        self.seen[user_id] = now
        for mark, player in self.seats.items():
            if player and now - self.seen.get(player["id"], now) > AWAY_AFTER:
                self.seats[mark] = None
                self.reset()

    def join(self, user):
        if not self.mark_of(user["id"]):
            for mark, player in self.seats.items():
                if not player:
                    self.seats[mark] = user
                    self.reset()
                    break

    def move(self, user_id, cell):
        mark = self.mark_of(user_id)
        if (self.winner or mark != self.turn or not all(self.seats.values())
                or cell not in range(9) or self.board[cell]):
            return
        self.board[cell] = mark
        for line in LINES:
            if all(self.board[i] == mark for i in line):
                self.winner, self.line = mark, list(line)
                self.wins[user_id] = self.wins.get(user_id, 0) + 1
                return
        if all(self.board):
            self.winner = "draw"
        else:
            self.turn = "O" if mark == "X" else "X"

    def rematch(self, user_id):
        if self.winner and self.mark_of(user_id):
            self.starter = "O" if self.starter == "X" else "X"
            self.reset()

    def state(self, user_id):
        seats = {m: p and {"name": p["name"], "wins": self.wins.get(p["id"], 0)}
                 for m, p in self.seats.items()}
        return {"seats": seats, "board": self.board, "turn": self.turn,
                "winner": self.winner, "line": self.line, "you": self.mark_of(user_id)}
