"""자동 시연(python main.py --auto): 사람 대신 주문을 골라 '말하는' 입력. 마이크 없이 혼자 한 판을 끝까지 플레이한다.

VoiceListener, KeyboardListener와 같은 listen(choices=None) 모양이라 main.py의 게임 흐름을 그대로 쓴다.
주문 연출이 골고루 나오도록 아직 안 쓴 주문을 먼저 고르고, 체력·마나에 맞춰 회복도 한다.
발표 때 마이크나 소음 문제로 시연이 어려울 때의 백업용이다.
"""
from collections import Counter
import time

# 상점에서 배울 주문 순서 (battle.engine.SHOP_SPELL_NUMBERS 번호: ice=4, meteor=5, focus=6, drain=7)
SHOP_ORDER = ("ice", "meteor", "drain", "focus")
# 공격 주문 우선순위 (센 것부터)
ATTACK_ORDER = ("meteor", "fireball", "drain", "ice", "lightning")


class AutoPilot:
    def __init__(self, spells, on_status=None, speak_delay=0.08):
        self.spells = spells
        self.on_status = on_status        # on_status(지금까지 말한 글자, None): 화면 아래 줄에 보여 준다
        self.speak_delay = speak_delay    # 한 글자 '말하는' 시간 (0이면 바로)
        self.state = None                 # main.py가 전투를 시작할 때 넣어 준다
        self.used = Counter()             # 쓴 주문 횟수 (안 쓴 주문을 먼저 보여 주려고)
        self.last_source = "voice"
        self._fork = 0

    # ---------- listen: 주문 또는 방향 ----------

    def listen(self, choices=None):
        if choices:
            # 갈림길: 회복 샘과 보물을 번갈아 고른다 (보스 앞에서는 첫 번째 길)
            directions = list(dict.fromkeys(choices.values()))
            key = directions[self._fork % len(directions)]
            self._fork += 1
            word = next(phrase for phrase, value in choices.items() if value == key)
        else:
            key = self.pick_spell()
            word = self.spells[key].phrases[0]
            self.used[key] += 1
        self._say(word)
        return key

    def _say(self, word):
        """한 글자씩 '말하는' 것처럼 화면 아래 줄에 보여 준다."""
        if not self.on_status:
            return
        for end in range(1, len(word) + 1):
            self.on_status(word[:end], None)
            time.sleep(self.speak_delay)
        time.sleep(self.speak_delay * 4)

    def pick_spell(self):
        """지금 상태에서 쓸 주문을 고른다. 이기는 것이 먼저고, 그다음 안 써 본 주문을 보여 준다."""
        s = self.state
        known = list(s.known_spells)
        castable = [k for k in known if s.player_mp >= self.spells[k].mana_cost]
        hp_rate = s.player_hp / max(1, s.player_max_hp)

        empowered = getattr(s, "monster_is_empowered", False)
        heal_cost = self.spells["heal"].mana_cost
        if hp_rate <= 0.45 and "heal" in castable:
            return "heal"
        if hp_rate <= 0.6 and "drain" in castable:
            return "drain"
        if "focus" in known and s.player_mp < 10:
            return "focus"
        if hp_rate <= 0.6 and empowered and "shield" in castable and not s.shield:
            return "shield"
        if hp_rate <= 0.7:
            # 체력이 줄었으면 다음 턴 힐 마나를 남기고 공격한다 (몬스터 턴마다 마나 +10)
            castable = [k for k in castable if k in ("heal", "shield", "focus")
                        or s.player_mp - self.spells[k].mana_cost + 10 >= heal_cost] or castable
        # 아직 안 써 본 주문을 보여 준다. 방화벽은 강화 공격이 올 때, 회복은 체력·마나가 줄었을 때만
        for key in known:
            if key not in castable or self.used[key]:
                continue
            if key == "shield" and not empowered:
                continue
            if key == "heal" and hp_rate > 0.8:
                continue
            if key == "focus" and s.player_mp > s.player_max_mp - 20:
                continue
            return key
        for key in ATTACK_ORDER:
            if key in castable:
                return key
        # 마나가 모자라면 실패 연출이 나오고 턴이 넘어간다 (몬스터 턴마다 마나 회복)
        return "focus" if "focus" in known else "fireball"

    # ---------- 전투 밖 화면의 선택 ----------

    def shop_choice(self, state):
        """상점에서 고를 번호. 안 배운 주문을 순서대로 설치한다."""
        from battle.engine import SHOP_SPELL_NUMBERS

        numbers = {key: number for number, key in SHOP_SPELL_NUMBERS.items()}
        for key in SHOP_ORDER:
            if key not in state.known_spells:
                return numbers[key]
        return "1"


if __name__ == "__main__":
    # 단독 실행: python -m voice.autopilot  (화면 없이 엔진만으로 한 판을 자동으로 끝까지 해 본다)
    from battle.engine import apply_upgrade, monster_turn, new_battle, player_turn, room_event, winner
    from battle.spells import SPELLS
    from world import dungeon

    for rate in (1.0, 0.4):
        pilot = AutoPilot(SPELLS, speak_delay=0)
        state = pilot.state = new_battle(rate)
        here = dungeon.START
        while winner(state) is None:
            print(" ", player_turn(state, pilot.listen()))
            if winner(state):
                break
            if state.awaiting_upgrade:
                print(" ", apply_upgrade(state, pilot.shop_choice(state)))
                while True:  # main.explore와 같은 던전 이동
                    exits = dungeon.get_room(here).exits
                    if len(exits) == 1:
                        here = next(iter(exits.values()))
                    else:
                        choices = {p: d for p, d in dungeon.DIRECTION_PHRASES.items() if d in exits}
                        here = exits[pilot.listen(choices)]
                    room = dungeon.get_room(here)
                    if room.kind in ("monster", "boss"):
                        break
                    print(" ", room_event(state, room.kind))
                continue
            print(" ", monster_turn(state))
        print(f"[체력 배율 {rate}] 승자: {winner(state)}, 턴 {state.turn}, 쓴 주문 {len(pilot.used)}종: "
              f"{dict(pilot.used)}")
        assert winner(state) == "player"
    print("[ OK ] 자동 시연 정상 (두 배율 모두 승리)")
