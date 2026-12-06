# 연결 규칙 (모듈 인터페이스)

각 모듈은 아래 함수 **이름, 인자, 반환값**을 지켜야 `main.py`에서 서로 연결됩니다.
함수 **안쪽**은 담당자가 자유롭게 고쳐도 되지만, 아래 모양을 바꾸려면 먼저 지환(@jihwanqp1o)과 상의하세요.
(이 문서를 바꾸면 `.github/copilot-instructions.md`의 요약도 같이 고칩니다.)

## 전체 흐름 (`main.py`, 담당: 지환)

```
(플레이 모드) 오프닝 → 타이틀(큰 글씨가 써지는 연출, 목표와 진행도) → menu.mission_screen() 미션 안내
   ↓
menu.stage_intro_screen(stage, 그림)  스테이지 시작 카드 (스테이지마다, LEVEL UP 뒤에도). 끝나면 엔딩 로그(intro.ending_lines) → 결과 화면
   ↓
listener.listen()            → 주문 key (예: "fireball") 또는 None  (--auto면 AutoPilot이 골라 줌)
                             → "menu"(recognizer.MENU)면 전투 중 메뉴 menu.pause_screen(...) (main.pause_menu)
                               Enter 계속 / H 주문 목록 / G 도감 / T 시작 화면으로 (이번 판은 결과 없이 끝) / Q 게임 종료
   ↓
player_turn(state, key)      → 전투 기록 문장 (state가 바뀜, key가 None이면 턴 넘김)
   ↓
effects.cast_frames(...) + spell_frames(key, 기록, 그림, 폭) + result_frames(...)
                             → 프레임마다 screen.show_frame(... banner=, banner_style=, art_style=, popup=)
   ↓                            (EFFECT_DELAY가 0이면 연출 없이 screen.show(... banner=spell_banner(...)))
(state.awaiting_upgrade가 True면) LEVEL UP 화면: level_up(state) → get_reward_cards(state)
                             → listener.listen({"one": 값, "1": 값, ...}) → apply_upgrade(state, 값) → 다음 스테이지로
                             → "[ OK ] cd /tmp", "[ OK ] PERMISSION GRANTED: guest -> user" 기록 (권한 상승 배너)
   ↓
monster_turn(state)          → 전투 기록 문장 → effects.enemy_frames + monster_frames + result_frames 재생
   ↓
winner(state)                → "player"(마지막 스테이지 처치) / "monster" / None  (None이면 처음으로)
```

모듈끼리 주고받는 주문 값은 항상 **주문 key 문자열**(`"fireball"`, `"lightning"`, `"shield"`, `"heal"`)입니다. 주문 목록은 `battle/spells.py`의 `SPELLS`가 기준이며, 다른 모듈은 key를 직접 나열하지 말고 `SPELLS`에서 읽습니다.

## battle — 전투 로직 (담당: 석현)

`battle/spells.py`
| 이름 | 모양 | 설명 |
|---|---|---|
| `Spell` | `key, display, kind, power, phrases, mana_cost, starter, desc` | `kind`는 `"attack"` / `"shield"` / `"heal"` / `"freeze"` / `"mana"` / `"drain"`, `display`는 영어 대문자, `phrases`는 음성으로 인식할 영어 말, `starter=False`면 상점에서 배워야 함 |
| `SPELLS` | `dict[str, Spell]` | 주문 key → Spell. 다른 모듈은 이 표만 보고 주문 목록을 안다 |

`battle/engine.py`
| 함수 | 인자 → 반환 | 설명 |
|---|---|---|
| `STAGES` | `dict[int, (이름, 체력, 기본 공격, 강화 공격)]` | 4연전 몬스터 표. 이름은 docs/CONCEPT.md를 따름 |
| `new_battle(monster_hp_rate=1.0)` | → `BattleState` | 1스테이지부터 시작하는 새 전투 상태. `monster_hp_rate`로 모든 몬스터 체력을 줄임 (시연 모드 0.4) |
| `player_turn(state, spell_key)` | → `str` | 주문 효과 적용, 기록 문장 반환. `spell_key`가 `None`이거나 없는 주문이면 턴을 넘기는 문장 반환. 중간 스테이지 몬스터를 쓰러뜨리면 `state.awaiting_upgrade = True` |
| `monster_turn(state)` | → `str` | 몬스터 반격, 기록 문장 반환 |
| `level_up(state)` | → `str` | 중간 스테이지 처치 뒤 자동 보상: 최대 체력·마나 +10, 체력 +40·마나 +30 회복(최대치까지). `awaiting_upgrade`가 아니면 `ValueError`. 보상 카드보다 먼저 부름 |
| `get_reward_cards(state)` | → `list[(값, 제목, 설명)]` | LEVEL UP 보상 카드 3장: 아직 안 배운 첫 주문(ice → meteor → focus → drain), 공격 강화(`"1"`), 마력 강화(`"3"`). 값은 `apply_upgrade`에 그대로 넘김 |
| `apply_upgrade(state, choice)` | → `str` | 스탯 강화 또는 주문 설치(번호나 주문 이름) 후 다음 스테이지로. 없는 선택·이미 배운 주문이면 `ValueError` |
| `winner(state)` | → `"player"` / `"monster"` / `None` | 승부 판정. 상태를 바꾸지 않음. 마지막 스테이지를 깨야 `"player"` |

`BattleState`에 반드시 있어야 하는 필드 (UI가 읽음):
`monster_name, player_hp, player_max_hp, player_mp, player_max_mp, monster_hp, monster_max_hp, shield, turn, stage, awaiting_upgrade, bonus_attack, bonus_heal, bonus_crit, known_spells, monster_frozen`

마나 규칙: 주문을 쓰면 `mana_cost`만큼 줄고, 몬스터 턴마다 `MP_REGEN`(10) 회복. 모자라거나 안 배운 주문이면 `player_turn`이 `[FAIL]` 문장을 돌려주고 턴이 넘어감.

규칙: battle은 **화면에 출력하지 않습니다** (`print` 금지, 단독 실행 테스트 제외).

## voice — 음성 주문 인식 (담당: 지환)

`voice/recognizer.py`
| 클래스 | 만들기 | `listen()` 반환 |
|---|---|---|
| `VoiceListener` | `VoiceListener(model_path, SPELLS, min_confidence=0.0, reject_unknown=False, device=None, timeout=None, on_status=None)` | 주문 key, 또는 `timeout`초 안에 주문이 인식되지 않으면 `None`. 듣는 중에 Esc를 누르거나 `menu`(`m`)를 치고 Enter면 `MENU`(`"menu"`, 전투 중 메뉴). 듣는 중에 키보드로 주문을 치고 Enter를 눌러도 발동(비상 입력, Windows). 어떻게 입력됐는지는 `listener.last_source`(`"voice"` / `"keyboard"`). 지금 들어오는 소리 크기는 `listener.level`(0~1, 화면의 마이크 막대용) |
| `KeyboardListener` | `KeyboardListener(SPELLS)` | 주문 key 또는 `None`. `menu`(`m`, `메뉴`)를 치면 `MENU` (`listen(choices)`일 때는 아님) |

`voice/autopilot.py` (자동 시연 `--auto`)
| 클래스 | 만들기 | `listen()` 반환 |
|---|---|---|
| `AutoPilot` | `AutoPilot(SPELLS, on_status=None, speak_delay=0.08)` | `pilot.state`(main.py가 전투 시작 때 넣음)를 보고 고른 주문 key. 체력이 낮으면 회복, 아니면 안 써 본 주문을 먼저 고른다. `listen(choices)`(LEVEL UP 카드)면 새 주문 카드를 먼저 고른다 (`pilot.card_choice(값 목록)`) |

`on_status(heard, remaining)`: 듣는 동안 약 0.2초마다 불립니다. `heard`는 지금까지 들린 말, `remaining`은 남은 초(시간 제한이 없으면 `None`)입니다. 화면에 듣는 중 상태를 보여 줄 때 씁니다. `main.py`는 여기에 `listener.level`을 더해 `소리 [####......]` 막대를 그립니다. (`AutoPilot`은 '말하는' 글자를 한 글자씩 넘기고 `remaining`은 `None`)

`listen(choices)`: `choices`(`{말: key}`, 예: LEVEL UP 카드 `{"one": "ice", "1": "ice", "two": "1", ...}`)를 주면 그 말만 듣고 그 key를 돌려줍니다. 고를 것이 적어서 `[unk]` 필터는 쓰지 않습니다.

세 클래스는 `listen()` 모양이 같아서 `main.py`는 어느 쪽인지 신경 쓰지 않습니다. 음성 모델이나 마이크가 없어 `VoiceListener`를 만들지 못하면 `main.make_listener`가 `[WARN]` 안내 뒤 `KeyboardListener`로 바꿉니다.

## ascii_art — 이미지·글씨 아스키 변환 (담당: 태웅)

| 함수 | 인자 → 반환 | 설명 |
|---|---|---|
| `monster.image_to_ascii(path, width=40)` | → `MonsterArt` (`str`처럼 쓰는 여러 줄 문자열) | 이미지 → 아스키 아트 (픽셀 하나 = `#` 하나, 투명·검은 픽셀은 빈칸). 여백을 잘라 내고 줄 길이를 맞춘다. `.colors`에 줄마다 글자별 원래 색(`"#rrggbb"`, 빈칸은 None)이 있어 화면이 그림 색으로 칠한다 |
| `spell_text.spell_banner(text)` | → `str` (여러 줄) | 영어 글자 → 큰 아스키 글씨 (한글 불가) |
| `intro.boot_lines()` | → `list[(str, float)]` | 부팅 오프닝 (한 줄, 그 줄 뒤에 기다릴 초). 글자에 rich 색 표시 가능. 화면에 찍는 건 main.py |
| `intro.ending_lines(won)` | → `list[(str, float)]` | 엔딩 로그. 이기면 몬스터 제거와 "키보드 응답 확인", 지면 커널 패닉. 결과 화면 앞에 나옴 |

## ui — 화면 (담당: 수빈)

`ui/screen.py`
| 함수 | 인자 → 반환 | 설명 |
|---|---|---|
| `render(state, monster_art, banner=None, logs=(), hit=False, prompt="", banner_style=None, art_style=None, player_hit=False, popup=None, popup_style=None)` | → rich 렌더러블 | 화면 한 장 만들기 (위 ENEMY: 왼쪽 몬스터 그림과 HP, 오른쪽 TARGET 칸(정체·특징·다음 행동 예고·상태·남은 적, 창 폭 90칸 미만이면 그림 아래 배지 한 줄), 가운데 MESSAGE, 아래 PLAYER와 COMMAND, 창 높이를 끝까지 씀). `banner_style`부터는 연출용 (메시지 창 색, 몬스터 그림 색, 플레이어 피격 표시, 몬스터 위에 띄울 큰 글씨와 색) |
| `show(...)` | 인자는 `render`와 같음 | 화면 지우고 그리기 |
| `show_frame(...)` | 인자는 `render`와 같음 | 연출 프레임: 지우지 않고 덮어써서 깜빡임 줄이기 |
| `privilege_name(stage)` | → `"guest"` / `"user"` / `"admin"` / `"root"` | 스테이지별 권한 등급 |
| `room_path(stage)` | → `"/home"` 등 | 스테이지 몬스터가 있는 경로 (`ui.screen.STAGE_PATHS`에서 읽음) |
| (명령 칸 TIP) | - | 명령 칸 첫 줄 오른쪽에 상황별 도움말: 체력 30% 이하면 heal/drain, 공격 주문 MP가 모자라면 focus/shield, 다음 공격이 강하면 shield/ice. `state`를 읽기만 함 |
| `route_line(stage, cleared=0)` | → rich `Text` | 진행도 줄 `GOAL [v] /home -> [>] /tmp -> [ ] /var/log -> [ ] /root BOSS`. `cleared`는 쓰러뜨린 수 (0이면 `stage - 1`, -1이면 아무것도 안 깸). 전투 화면 ENEMY 칸 맨 위, 타이틀·스테이지 소개·결과 화면에 쓰임 |
| `STAGE_PATHS`, `TRAIT_HINTS` | `dict[int, str]` | 스테이지별 경로(`/home` 등)와 몬스터 특징 문구 |
| `monster_art_lines()` | → 줄 수 | 지금 창에서 몬스터 그림에 쓸 수 있는 줄 수. `main.py`가 그림 크기를 정할 때 씀 |
| `monster_art_cols()` | → 칸 수 | 몬스터 그림에 쓸 수 있는 폭 (오른쪽 TARGET 정보 칸을 뺀 폭) |
| `colored_art(art, style=None)` | → rich `Text` | 몬스터 그림을 원래 색으로 칠한 글자 (스테이지 소개 카드 등). 전투 화면도 `art_style`이 없으면 그림 원래 색으로 칠함 |

`ui/effects.py` (주문·몬스터 연출. 화면을 그리지 않고 프레임 목록만 돌려줌)
| 함수 | 인자 → 반환 | 설명 |
|---|---|---|
| `spell_frames(spell_key, log, art, width, seed=None)` | → `list[Frame]` | 플레이어 차례 연출. `spell_key`가 None이면 인식 실패, `log`가 `[FAIL]`이면 주문 실패 연출. 기록에 `크리티컬`, `되살아났다`가 있으면 추가 연출 |
| `monster_frames(log, art, width, seed=None)` | → `list[Frame]` | 몬스터 차례 연출 (피격, 방화벽, 빗나감, 일시정지, 폭주, 메모리 누수) |
| `cast_frames(spell_key, log, source, SPELLS, before, after, width)` | → `list[Frame]` | 플레이어 차례 시작 카드: [1] 입력 → [2] 주문 인식 → [3] MP 사용이 하나씩 켜짐. `source`는 `"voice"` / `"keyboard"` / `"auto"` |
| `enemy_frames(monster_name)` | → `list[Frame]` | 몬스터 차례 시작 카드 |
| `result_frames(log, monster_name, before, after)` | → `list[Frame]` | 결과 카드: 체력·마나 게이지가 `before`에서 `after`로 조금씩 움직이고, 몬스터가 맞으면 그림 위에 데미지 숫자. `before`/`after`는 `{"monster_hp", "player_hp", "player_mp"}` |
| `glitch(art, rng, amount=0.3)` | → 그림 (`MonsterArt`면 색 유지) | 오류 생물이 깨지는 모양: 줄 일부가 어긋나고 글자 일부가 16진수로 바뀜. 몬스터가 맞는 프레임과 드래곤 폭주 공격에 쓰임 |
| `Frame` | `banner, style, art, art_style, hit, player_hit, hold, popup, popup_style, shown` | 프레임 하나. `hold`는 보여 줄 시간 배율 (기본 시간 = `EFFECT_DELAY / 6`초), `shown`은 이 프레임에서만 다르게 보여 줄 state 값 |

주문을 새로 만들면 `effects.py`의 `SPELL_COLORS`와 `_SPELL_EFFECTS`에 연출 함수를 하나 추가합니다.

`ui/menu.py` (전투 밖 화면, 플레이 모드용)
| 함수 | 인자 → 반환 | 설명 |
|---|---|---|
| `title_screen(demo=False, auto=False, reveal=None)` | → rich 렌더러블 | 타이틀(메인) 화면: 큰 글씨, 목표(`GOAL`), 진행도, 메뉴 안내. `demo=True`면 `DEMO`, `auto=True`면 `AUTO DEMO` 표시. `reveal`(0~1)을 주면 등장 연출용으로 큰 글씨를 그만큼만 보여 줌 |
| `mission_screen(auto=False)` | → rich 렌더러블 | 시작 전 미션 안내: 목표, 4연전 표(경로, 몬스터, 특징, 처치 후 권한), 플레이 방법 4단계 |
| `stage_intro_screen(stage, art="")` | → rich 렌더러블 | 스테이지 시작 카드: 큰 `STAGE n`, 진행도, `$ cd 경로`, 몬스터 이름과 그림, 특징. 4스테이지는 빨간 `WARNING: BOSS` |
| `spell_list_screen(SPELLS)` | → rich 렌더러블 | 주문 목록 |
| `gallery_screen(SPELLS, monster_words, back="시작 화면으로")` | → rich 렌더러블 | 도감 목록: 주문(1~8)과 몬스터(9~12, `monster_words`는 `{스테이지: "slime"}` 같은 입력 이름). 고른 것은 `main.py`의 `gallery_mode`가 실제 엔진과 연출로 보여 줌 (몬스터별 행동은 `GALLERY_MONSTER_SHOWS`). `back`은 Enter 안내 (전투 중 메뉴에서 열면 `"전투로 돌아가기"`). 하나를 본 뒤 `T`면 시작 화면으로 |
| `pause_screen(state, total_stages)` | → rich 렌더러블 | 전투 중 메뉴(일시정지): 스테이지·몬스터 체력, 마법사 체력·마나, 키 안내(Enter 계속 / H / G / T / Q) |
| `level_up_screen(state, before, cards, total_stages, next_target="", selected=None)` | → rich 렌더러블 | 스테이지를 깬 뒤 LEVEL UP 화면: 권한 상승, 능력치 이전 -> 지금, 보상 카드(`get_reward_cards`), 다음 목적지. `selected`(0부터)를 주면 고른 카드를 강조. 외칠 말은 `CARD_WORDS` (`"one"`, `"two"`, `"three"`) |
| `result_screen(won, stats)` | → rich 렌더러블 | 결과 화면 (이겼는지 한 줄 이야기와 진행도 포함). `stats`: `seconds`, `turns`(내가 명령한 횟수), `spells`(Counter), `recognized`, `missed`, `stage`(예: `"3/4"`), `hp_left`(예: `"70/130"`), `rank`(`"S"`~`"C"`, `main.rank()`가 계산: 이기면 인식률·남은 체력으로 S/A/B, 지면 C) |
| `test_banner(state, input_mode)` | → rich 렌더러블 | 테스트 모드 화면 맨 위에 붙는 노란 줄 |

`ui/sound.py` (효과음, Windows에서만 소리가 남)
| 이름 | 설명 |
|---|---|
| `play(name)` | 효과음을 튼다 (기다리지 않음). `SOUNDS`에 있는 이름: `boot`, `select`, `ok`, `error`, `stage`, `boss`, `cast`, `heal`, `shield`, `freeze`, `mana`, `fail`, `hit`, `damage`, `block`, `levelup`, `victory`, `defeat`. Windows가 아니거나 `SOUND=0`이거나 `EFFECT_DELAY=0`이면 아무것도 안 함 |
| `KIND_SOUNDS` | 주문 종류(`Spell.kind`) → 효과음 이름 |
| `prepare()` | 모든 효과음 파일을 미리 만든다 (게임 시작 때 한 번) |

소리는 코드로 합성해 처음 쓸 때 임시 폴더에 wav로 만듭니다 (소리 파일을 저장소에 넣지 않음).

플레이 모드와 테스트 모드 흐름은 `main.py`가 정하고, ui는 화면만 만듭니다.

규칙: ui는 **게임 로직을 계산하지 않습니다**. 받은 `state` 값을 보여 주기만 합니다.

## 설정 (`config.py`, 담당: 지환)

경로와 숫자 설정은 여기서 가져다 씁니다. 코드 안에 경로를 직접 쓰지 않습니다.

| 이름 | 환경 변수 | 기본값 |
|---|---|---|
| `VOSK_MODEL_PATH` | `VOSK_MODEL_PATH` | `models/vosk-model-small-en-us-0.15` |
| `INPUT_MODE` | `INPUT_MODE` | `voice` (또는 `keyboard`) |
| `MONSTER_IMAGE` | `MONSTER_IMAGE` | `assets/monsters/slime.png` (스테이지 그림이 없을 때 대신 쓰는 기본 그림) |
| `MONSTER_IMAGE_DIR` | `MONSTER_IMAGE_DIR` | `assets/monsters` |
| `STAGE_MONSTER_IMAGES` | - | `{1: slime.png, 2: goblin.png, 3: zombie.png, 4: dragon.png}`. 이 이름으로 그림 파일을 `assets/monsters/`에 넣으면 그 스테이지에 바로 나옵니다 |
| `MONSTER_ART_WIDTH` | `MONSTER_ART_WIDTH` | `40` |
| `EFFECT_DELAY` | `EFFECT_DELAY` | `1.2` (초) |
| `DEMO_HP_RATE` | `DEMO_HP_RATE` | `0.4` (`--demo`일 때 몬스터 체력 배율) |
| `AUTO_HP_RATE` | `AUTO_HP_RATE` | `0.3` (`--auto`일 때 몬스터 체력 배율, 2분 30초 안팎) |
| `SOUND` | `SOUND` | `1` (효과음, `0`이면 끔) |
| `VOICE_MIN_CONFIDENCE` | `VOICE_MIN_CONFIDENCE` | `0.4` (이보다 낮은 신뢰도는 버림, 0이면 끔) |
| `VOICE_REJECT_UNKNOWN` | `VOICE_REJECT_UNKNOWN` | `1` (주문 옆에 모르는 말이 섞이면 버림, `0`이면 끔) |
| `VOICE_TIMEOUT` | `VOICE_TIMEOUT` | `10` (초, 이 안에 주문이 인식되지 않으면 턴 넘김, 0이면 제한 없음) |
| `MIC_DEVICE` | `MIC_DEVICE` | 비어 있음 (Windows 기본 마이크). 번호는 `python -m voice.recognizer --devices`로 확인 |

## 모듈별 단독 실행 (내 모듈만 확인하기)

프로젝트 루트에서 실행합니다.

| 명령 | 정상이면 보이는 것 |
|---|---|
| `python -m battle.engine` | 턴별 전투 기록과 `[... 확인] ... 정상` 줄들이 출력되고 오류 없이 끝남 |
| `python -m ascii_art.monster` | 그림 색으로 칠한 슬라임 모양 아스키 아트 |
| `python -m ascii_art.spell_text` | 큰 글씨 `FIREBALL` |
| `python -m ascii_art.intro` | 부팅 오프닝, 승리 엔딩, 패배 엔딩이 한 줄씩 찍힘 |
| `python -m ui.screen` | 가짜 값으로 그린 전투 화면과 주문 8종·몬스터 공격 연출이 차례로 재생됨 |
| `python -m ui.effects` | 연출마다 프레임 수와 중간 프레임, 마지막에 `[ OK ] 모든 연출 프레임 생성 정상` |
| `python -m ui.menu` | 타이틀(등장 중·완성), 미션 안내, 스테이지 소개, 주문 목록, 결과(승리·패배), LEVEL UP 화면, 전투 중 메뉴, TEST MODE 줄 |
| `python -m ui.sound` | 효과음 이름이 하나씩 찍히며 소리가 차례로 남 (Windows) |
| `python -m voice.recognizer` | 마이크에 "fireball"이라고 말하면 `인식 결과: fireball` |
| `python -m voice.recognizer --devices` | 마이크 번호와 이름 목록 (`*`가 기본 마이크) |
| `python -m voice.autopilot` | 화면 없이 자동 시연 두 판의 전투 기록, 마지막에 `[ OK ] 자동 시연 정상` |
