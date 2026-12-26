"""Rules and odds of the casino and hunting games, with nothing Discord in them."""
import random

from .kitchen import MAX_BET

HUNT_WAIT = 60
COLUMNS, ROWS = 5, 3
HUNT_TURNS = 16

# name: (price, shots, hit chance, reaches neighbouring squares)
WEAPONS = {
    "slingshot": (0, 3, 0.70, False),
    "bow": (1500, 3, 0.85, False),
    "shotgun": (5000, 3, 0.90, True),
    "rifle": (12000, 4, 1.00, False),
}
# How many hunts a bought weapon lasts. The free slingshot never breaks.
DURABILITY = {"bow": 10, "shotgun": 15, "rifle": 20}
# name: (how often it appears, pay, chance it moves after your turn)
ANIMALS = {
    "rabbit": (40, 60, 0.20),
    "duck": (30, 80, 0.25),
    "deer": (18, 200, 0.15),
    "boar": (10, 300, 0.12),
    "golden stag": (2, 1200, 0.35),
}


class Hunt:
    def __init__(self, weapon, rng=random):
        self.rng = rng
        self.weapon = weapon
        _, self.shots, self.accuracy, self.spread = WEAPONS[weapon]
        self.animal = rng.choices(list(ANIMALS), [a[0] for a in ANIMALS.values()])[0]
        self.aim = (COLUMNS // 2, ROWS // 2)
        self.target = self.aim
        while self.target == self.aim:
            self.target = (rng.randrange(COLUMNS), rng.randrange(ROWS))
        self.turns = HUNT_TURNS
        self.state = "playing"  # then "hit" or "escaped"
        self.note = f"A {self.animal} appears. Line up your shot."

    def _end_turn(self):
        self.turns -= 1
        if self.turns <= 0 or self.shots <= 0:
            self.state = "escaped"
            self.note = f"The {self.animal} got away."
        elif self.rng.random() < ANIMALS[self.animal][2]:
            x, y = self.target
            self.target = self.rng.choice([(a, b) for a, b in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                                           if 0 <= a < COLUMNS and 0 <= b < ROWS])
            self.note += " It moved!"

    def move(self, dx, dy):
        if self.state == "playing":
            x, y = self.aim
            self.aim = (min(max(x + dx, 0), COLUMNS - 1), min(max(y + dy, 0), ROWS - 1))
            self.note = "You shift your aim."
            self._end_turn()

    def shoot(self):
        if self.state != "playing":
            return
        self.shots -= 1
        distance = abs(self.aim[0] - self.target[0]) + abs(self.aim[1] - self.target[1])
        in_reach = distance <= (1 if self.spread else 0)
        if in_reach and self.rng.random() < self.accuracy:
            self.state = "hit"
            self.note = f"Clean hit on the {self.animal}!"
            return
        self.note = "So close, the shot went wide." if in_reach else "Missed."
        self._end_turn()

    @property
    def pay(self):
        return ANIMALS[self.animal][1] if self.state == "hit" else 0


def check_bet(bet):
    return 1 <= bet <= MAX_BET


# symbol: total paid back, per noodle bet, for three in a row. A pair returns the bet.
SLOTS = {"🍜": 20, "🥟": 12, "🍤": 10, "🥢": 8, "🍥": 5}


def spin(rng=random):
    reels = [rng.choice(list(SLOTS)) for _ in range(3)]
    kinds = len(set(reels))
    return reels, SLOTS[reels[0]] if kinds == 1 else 1 if kinds == 2 else 0


RED = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}


def roulette(pick, rng=random):
    """(number, colour, total paid back per noodle). pick: red, black, even, odd or 0-36."""
    number = rng.randrange(37)
    colour = "green" if number == 0 else "red" if number in RED else "black"
    if pick.isdigit():
        return number, colour, 36 if int(pick) == number else 0
    parity = None if number == 0 else "even" if number % 2 == 0 else "odd"
    return number, colour, 2 if pick in (colour, parity) else 0


CARDS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")


def total(hand):
    value = sum(11 if c == "A" else 10 if c in "JQK" else int(c) for c in hand)
    aces = hand.count("A")
    while value > 21 and aces:
        value, aces = value - 10, aces - 1
    return value


class Blackjack:
    def __init__(self, bet, rng=random):
        self.bet, self.rng = bet, rng
        self.player = [self.draw(), self.draw()]
        self.dealer = [self.draw(), self.draw()]
        self.done = total(self.player) == 21

    def draw(self):
        return self.rng.choice(CARDS)

    def hit(self):
        self.player.append(self.draw())
        self.done = total(self.player) >= 21

    def stand(self):
        self.done = True

    def settle(self):
        """(result text, noodles to pay back). Call once the hand is done."""
        mine = total(self.player)
        if mine > 21:
            return "Bust. You lose.", 0
        natural = mine == 21 and len(self.player) == 2
        while total(self.dealer) < 17:
            self.dealer.append(self.draw())
        theirs = total(self.dealer)
        dealer_natural = theirs == 21 and len(self.dealer) == 2
        if natural and not dealer_natural:
            return "Blackjack!", self.bet + self.bet * 3 // 2
        if dealer_natural and not natural:
            return "The dealer has blackjack.", 0
        if theirs > 21 or mine > theirs:
            return "You win!", self.bet * 2
        if mine == theirs:
            return "Push. Your bet is returned.", self.bet
        return "The dealer wins.", 0
