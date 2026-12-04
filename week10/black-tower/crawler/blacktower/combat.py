"""Rules-faithful combat, estimated by Monte Carlo.

The runtime in ``game/server/engine`` scores every enemy's Strike Power but only
applies the *last* wounding enemy's damage.  ``game-rules.md`` says every enemy
whose Strike Power beats yours wounds you, so this module sums the wounds.  It
also implements LOYALTY, multi-round parries, and the Copy spell.

A fight is reduced to two numbers the search can use:

* ``win_probability`` — the fraction of simulated fights won;
* ``strength_after`` — the median STRENGTH among the wins, which is what the
  path is costed at.  The report re-runs the chosen fights with many more
  samples and prints the full distribution.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

PLAYER_WOUND = 2
MAX_ROUNDS = 250
COMBAT_SPELLS = ("Copy", "Dexterity", "Weakness")


@dataclass(frozen=True)
class Enemy:
    name: str
    dexterity: int
    strength: int
    loyalty: int | None = None
    wound_dmg: int = PLAYER_WOUND

    @classmethod
    def from_dict(cls, raw: dict) -> "Enemy":
        return cls(
            name=raw.get("name", "ENEMY"),
            dexterity=int(raw.get("dexterity", 8)),
            strength=int(raw.get("strength", 8)),
            loyalty=raw.get("loyalty"),
            wound_dmg=int(raw.get("wound_dmg", PLAYER_WOUND)),
        )


@dataclass(frozen=True)
class FightResult:
    win_probability: float
    strength_after: int | None
    p25: int | None
    p75: int | None
    samples: int

    def as_dict(self) -> dict:
        return {
            "win_probability": round(self.win_probability, 6),
            "strength_after": self.strength_after,
            "p25": self.p25,
            "p75": self.p75,
            "samples": self.samples,
        }


class _Mob:
    __slots__ = ("name", "dex", "strength", "loyalty", "wound", "parries", "fled")

    def __init__(self, enemy: Enemy, dex_delta: int = 0):
        self.name = enemy.name
        self.dex = max(1, enemy.dexterity + dex_delta)
        self.strength = enemy.strength
        self.loyalty = enemy.loyalty
        self.wound = enemy.wound_dmg
        self.parries = 0
        self.fled = False

    @property
    def alive(self) -> bool:
        return self.strength > 0 and not self.fled

    def copy(self) -> "_Mob":
        return _Mob(Enemy(self.name, self.dex, self.strength), 0)


def _roll(rng: random.Random) -> int:
    return rng.randint(1, 6)


def simulate(
    strength: int,
    dexterity: int,
    enemies: tuple[Enemy, ...],
    combo: frozenset[str],
    rng: random.Random,
) -> tuple[bool, int]:
    """Play one fight.  Returns ``(won, strength_remaining)``."""
    mobs = [_Mob(enemy) for enemy in enemies]
    if not mobs:
        return True, strength

    dex = dexterity + (2 if "Dexterity" in combo else 0)

    # Weakness: the strongest enemy is made clumsy for the whole fight.
    if "Weakness" in combo:
        target = max((m for m in mobs if m.alive), key=lambda m: (m.strength, m.dex))
        target.dex = max(1, target.dex - 2)

    # Copy: of the strongest enemy, fought by the copy instead of the player.
    copy: _Mob | None = None
    copy_target: _Mob | None = None
    if "Copy" in combo:
        strongest = max((m for m in mobs if m.alive), key=lambda m: (m.strength, m.dex))
        copy = strongest.copy()
        copy_target = strongest

    for _ in range(MAX_ROUNDS):
        living = [m for m in mobs if m.alive]
        if not living:
            return True, strength

        target = min(living, key=lambda m: (m.strength, m.dex))

        # -- the Copy exchanges blows with its target ---------------------
        busy: _Mob | None = None
        if copy is not None and copy.alive and copy_target is not None and copy_target.alive:
            busy = copy_target
            copy_sp = 2 * _roll(rng) + copy.dex
            enemy_sp = 2 * _roll(rng) + copy_target.dex
            if copy_sp > enemy_sp:
                copy_target.strength -= 2
                if copy_target.loyalty is not None:
                    copy_target.loyalty -= 2
            elif enemy_sp > copy_sp:
                copy.strength -= copy_target.wound
                if copy.strength <= 0:
                    copy = None
            else:
                pass
            if copy_target.strength <= 0:
                copy = None
                busy = None
        elif copy is not None and (not copy.alive or copy_target is None or not copy_target.alive):
            copy = None

        if not any(m.alive for m in mobs):
            return True, strength

        player_sp = 2 * _roll(rng) + dex
        rolls = {id(m): 2 * _roll(rng) + m.dex for m in mobs if m.alive}

        damage = 0

        # -- the player's chosen opponent ---------------------------------
        if target.alive:
            if player_sp > rolls[id(target)]:
                target.strength -= 2
                target.parries = 0
                if target.loyalty is not None:
                    target.loyalty -= 2
            elif player_sp < rolls[id(target)]:
                damage += target.wound + (1 if (target.loyalty or 0) > 18 else 0)
                target.parries = 0
                if target.loyalty is not None:
                    target.loyalty += 1
            else:
                target.parries += 1
                if target.parries >= 2 and target.loyalty is not None:
                    target.loyalty -= 1
                    target.parries = 0

        # -- every other opponent attacks too -----------------------------
        for mob in mobs:
            if not mob.alive or mob is target or mob is busy:
                continue
            if rolls[id(mob)] > player_sp:
                damage += mob.wound + (1 if (mob.loyalty or 0) > 18 else 0)
                if mob.loyalty is not None:
                    mob.loyalty += 1

        if damage:
            strength -= damage
            if strength <= 0:
                return False, 0

        # -- morale --------------------------------------------------------
        for mob in mobs:
            if mob.loyalty is not None and mob.loyalty <= 3 and mob.alive:
                mob.fled = True

    return False, 0


class FightSimulator:
    """Memoised Monte Carlo over ``(strength, dex, enemies, combo)``."""

    def __init__(self, samples: int = 140, seed: int = 655, god_mode: bool = False):
        self.samples = samples
        self.seed = seed
        self.god_mode = god_mode
        self._cache: dict[str, FightResult] = {}

    @staticmethod
    def key(
        strength: int,
        dexterity: int,
        enemies: tuple[Enemy, ...],
        combo: frozenset[str],
        samples: int,
    ) -> str:
        enemy_key = ";".join(
            f"{e.name}/{e.dexterity}/{e.strength}/{e.loyalty}/{e.wound_dmg}" for e in enemies
        )
        return f"{strength}|{dexterity}|{enemy_key}|{','.join(sorted(combo))}|{samples}"

    def result(
        self,
        strength: int,
        dexterity: int,
        enemies: tuple[Enemy, ...],
        combo: frozenset[str] = frozenset(),
        samples: int | None = None,
    ) -> FightResult:
        samples = samples or self.samples
        key = self.key(strength, dexterity, enemies, combo, samples)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        if self.god_mode:
            out = FightResult(
                win_probability=1.0,
                strength_after=strength,
                p25=strength,
                p75=strength,
                samples=samples,
            )
            self._cache[key] = out
            return out
        # Deterministic seed per signature so the search is reproducible.
        rng = random.Random(f"{self.seed}:{key}")
        wins: list[int] = []
        for _ in range(samples):
            won, remaining = simulate(strength, dexterity, enemies, combo, rng)
            if won:
                wins.append(remaining)
        if not wins:
            out = FightResult(0.0, None, None, None, samples)
        else:
            wins.sort()
            out = FightResult(
                win_probability=len(wins) / samples,
                strength_after=wins[len(wins) // 2],
                p25=wins[len(wins) // 4],
                p75=wins[(3 * len(wins)) // 4],
                samples=samples,
            )
        self._cache[key] = out
        return out

    # -- persistence ------------------------------------------------------

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {key: value.as_dict() for key, value in self._cache.items()}
        path.write_text(json.dumps(payload, indent=1), encoding="utf-8")

    def load(self, path: Path) -> None:
        if not path.exists():
            return
        payload = json.loads(path.read_text(encoding="utf-8"))
        for key, value in payload.items():
            self._cache[key] = FightResult(
                win_probability=value["win_probability"],
                strength_after=value["strength_after"],
                p25=value.get("p25"),
                p75=value.get("p75"),
                samples=value["samples"],
            )
