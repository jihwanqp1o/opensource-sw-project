# Copilot 작업 규칙 (마법 음성 전투 게임)

이 저장소는 오픈소스SW 팀 프로젝트로, 마이크에 영어 주문을 말하면 Vosk로 인식해 몬스터와 턴제로 싸우는 Python 터미널 게임이다.
팀원 대부분이 AI 코딩이 처음이므로, 답변은 한국어로 쉽게 설명한다.

## 반드시 지킬 것

1. **요청받은 기능 하나만** 고친다. 요청하지 않은 파일을 새로 만들거나, 옮기거나, 이름을 바꾸지 않는다.
   - 폴더·파일 구조 변경은 지환(@jihwanqp1o) 담당이다. 구조 변경이 필요해 보이면 직접 바꾸지 말고 "지환과 상의하세요"라고 안내한다.
2. **담당 모듈 밖의 파일은 고치지 않는다.** 다른 모듈 수정이 필요하면 그 담당자에게 요청하라고 안내한다.
   - `voice/`, `main.py`, `config.py`: 지환 / `battle/`: 석현 / `ascii_art/`: 태웅 / `ui/`: 수빈
3. **연결 규칙(아래 함수 이름·인자·반환값)을 바꾸지 않는다.** 함수 안쪽만 고친다. 자세한 내용은 `docs/INTERFACES.md`.
4. 기존 코드의 이름 규칙, 주석 밀도(짧은 한국어 주석), 들여쓰기(공백 4칸)를 따른다.
5. 경로나 설정 숫자를 코드에 직접 쓰지 않는다. `config.py`의 값을 쓰거나 거기에 추가하도록 안내한다.
6. Vosk 모델(`models/`), `venv/`, `.env`, API 키는 저장소에 넣지 않는다.
7. 코드를 줄 때는 **실행 명령**과 **정상이면 화면에 무엇이 보이는지**를 함께 알려 준다.
   - 모듈 단독 확인: `python -m battle.engine`, `python -m ascii_art.monster`, `python -m ascii_art.spell_text`, `python -m ui.screen`, `python -m ui.effects`, `python -m ui.menu`, `python -m voice.recognizer`
   - 게임 전체: `python main.py --test` (테스트 모드: 키보드, 바로 전투), `python main.py` (플레이 모드: 타이틀 → 전투 → 결과, 마이크)
8. 커밋 메시지는 접두사를 붙인다: `feat:` 새 기능, `fix:` 버그 수정, `docs:` 문서, `refactor:` 구조 변경. 예: `fix: 주문 이름 대소문자 인식 오류 수정`
9. `main`에 직접 push하지 않는다. `feature/기능이름` 브랜치에서 작업하고 PR을 올린다.
10. PR을 올릴 때는 `.github/pull_request_template.md` 양식을 채우고, 관련 이슈가 있으면 `Closes #이슈번호`를 적는다.

## 연결 규칙 요약

- 모듈끼리 주고받는 주문 값은 주문 key 문자열 (`"fireball"`, `"lightning"`, `"shield"`, `"heal"`). 주문 목록은 `SPELLS`에서 읽고 직접 나열하지 않는다
- `battle.spells.SPELLS: dict[str, Spell]` / `Spell(key, display, kind, power, phrases, mana_cost, starter, desc)` (starter=False면 상점에서 배움)
- `battle.engine`: `STAGES`(4연전), `new_battle(monster_hp_rate=1.0) -> BattleState`, `player_turn(state, spell_key | None) -> str` (None이면 턴 넘김), `monster_turn(state) -> str`, `level_up(state) -> str` (처치 뒤 자동 보상), `get_reward_cards(state) -> list[(값, 제목, 설명)]` (LEVEL UP 카드 3장), `apply_upgrade(state, 카드 값 또는 "1"~"7" 또는 주문 이름) -> str`, `winner(state) -> "player" | "monster" | None` (상태를 바꾸지 않음)
  - `BattleState` 필수 필드: `monster_name, player_hp, player_max_hp, player_mp, player_max_mp, monster_hp, monster_max_hp, shield, turn, stage, awaiting_upgrade, bonus_attack, bonus_heal, bonus_crit, known_spells, monster_frozen, monster_revived`
  - battle은 print하지 않는다
- `voice.recognizer`: `VoiceListener(model_path, SPELLS, min_confidence=..., reject_unknown=..., device=..., timeout=..., on_status=...).listen(choices=None)`, `KeyboardListener(SPELLS).listen(choices=None)` → 주문 key 또는 None (`choices={말: key}`를 주면 그 말만 들음, LEVEL UP 카드 one/two/three용). 전투 중 Esc나 `menu` 입력이면 `MENU`(`"menu"`) → main.py가 전투 중 메뉴를 연다
- `voice.autopilot`: `AutoPilot(SPELLS, on_status=None, speak_delay=0.08)` (자동 시연 `--auto`). `listen()` 모양이 같고, `pilot.state`를 보고 주문을 고른다. `listen(choices)`면 새 주문 카드를 먼저 고른다
- 몬스터 그림: 스테이지별 파일 이름은 `config.STAGE_MONSTER_IMAGES` (`assets/monsters/slime.png`, `goblin.png`, `zombie.png`, `dragon.png`). 파일만 넣으면 `main.py`가 연결하고, 없으면 슬라임 그림으로 대신 보여 준다
- `ascii_art.monster.image_to_ascii(path, width=40) -> MonsterArt` (str처럼 쓰고 `.colors`에 글자별 색), `ascii_art.spell_text.spell_banner(text) -> str` (영어만), `ascii_art.intro.boot_lines() -> list[(str, float)]`, `ascii_art.intro.ending_lines(won)` (엔딩 로그)
- `ui.screen.render(state, monster_art, banner=None, logs=(), hit=False, prompt="", banner_style=None, art_style=None, player_hit=False, popup=None, popup_style=None)`, `ui.screen.show(...)`·`ui.screen.show_frame(...)` 같은 인자, `ui.screen.privilege_name(stage) -> "guest" | "user" | "admin" | "root"`, `ui.screen.room_path(stage) -> "/home" 등`, `ui.screen.monster_art_lines() -> 줄 수`, `ui.screen.monster_art_cols() -> 칸 수`. 화면 글자에 ■ █ ╔ ─ → · 같은 문자를 쓰지 않는다 (한국어 콘솔에서 두 칸으로 그려져 테두리가 밀림). `\` 도 쓰지 않는다 (한국어 콘솔 글꼴이 ₩로 그림)
- `ui.effects.spell_frames(spell_key, log, art, width) -> list[Frame]`, `ui.effects.monster_frames(log, art, width) -> list[Frame]`: 주문·몬스터 연출 프레임 (화면에 그리지 않음, 결과는 기록 문장에서 읽기만 함). 턴 안내 카드: `cast_frames(...)`, `enemy_frames(name)`, `result_frames(log, name, before, after)`
- `ui.menu.level_up_screen(state, before, cards, total_stages, next_target="", selected=None)`: 처치 뒤 LEVEL UP 화면 (외칠 말 `ui.menu.CARD_WORDS`). `title_screen(demo, auto, reveal=None)`, `mission_screen(auto=False)`, `stage_intro_screen(stage, art="")`, `gallery_screen(SPELLS, monster_words, back="시작 화면으로")` (도감 `--gallery`, 나가면 시작 화면), `pause_screen(state, total_stages)` (전투 중 메뉴)
- `ui.screen.route_line(stage, cleared=0)`: 진행도 줄 (`STAGE_PATHS` 사용). `ui.sound.play(name)`: 효과음 (Windows만, `SOUND=0`이면 끔)
  - ui는 게임 로직을 계산하지 않는다
