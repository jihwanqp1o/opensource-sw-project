# CLAUDE.md

이 저장소에서 AI(Claude 등)가 작업할 때 따르는 규칙입니다. 사람용 프로젝트 안내는 [README.md](README.md)를 보세요.

## 프로젝트 요약

- 오픈소스SW 팀 프로젝트: **마법 음성 전투 게임** (터미널 게임, Python)
- 플레이어가 마이크에 주문(파이어볼, 실드 등)을 말하면 Vosk로 텍스트로 인식하고, 그 주문으로 몬스터와 턴제로 싸운다.
- 사용 라이브러리: Vosk(음성 인식, 로컬 모델), Pillow(몬스터 이미지 → 아스키), pyfiglet(주문 이름 큰 글씨), rich(화면 UI)
- 저장소: https://github.com/jihwanqp1o/opensource-sw-project

## 작업 규칙

1. **한 번에 기능 하나.** 요청받은 기능 하나만 구현한다. 요청하지 않은 파일 구조 변경(파일 이동·이름 변경·폴더 신설)은 하지 않는다.
   - 프로젝트 구조 구축과 변경은 jihwanqp1o가 담당한다. 다른 팀원의 작업 중 구조 변경이 필요해 보이면 직접 바꾸지 말고, jihwanqp1o와 상의하라고 안내한다.
2. **기존 스타일을 따른다.** 기존 코드의 이름 규칙, 주석 밀도, 들여쓰기 방식을 그대로 따른다.
3. **실행·확인 방법을 함께 설명한다.** 코드를 줄 때는 실행 명령과, 무엇이 보여야 정상인지(확인 방법)를 함께 적는다.
4. **올리면 안 되는 것은 넣지 않는다.** Vosk 모델 파일, 가상환경 폴더(`venv/`), `.env`, API 키는 저장소에 넣지 않는다. 이 항목들은 `.gitignore`에 들어가야 한다.
5. **경로를 하드코딩하지 않는다.** 모델 경로 등은 설정값이나 환경 변수로 받는다.
6. **정해지지 않은 것은 임의로 정하지 않고 작업자에게 먼저 묻는다.** 지금까지 결정된 것:
   - 마이크 입력 라이브러리: sounddevice
   - 음성 인식 언어: 영어 (`vosk-model-small-en-us-0.15`, 인식 단어를 주문 목록으로 제한)
   - 전투 로직 범위: 주문 8종(처음 4개 + 상점에서 배우는 ice, meteor, focus, drain), 마나, 4연전과 처치 후 LEVEL UP 화면(자동 최대치 증가·회복 + 보상 카드 3장 중 하나를 one/two/three로 고름), 인식 실패 시 턴 넘김. 갈림길 던전 탐험은 2026-12-06에 게임 흐름에서 뺌
   - 주문 단어를 늘릴 때는 음성 모델 어휘에 있는지 확인하고, `python -m voice.experiment --wav-dir`로 정확도를 다시 잰다 (docs/experiments)
   - 게임 콘셉트: "터미널 속 마법사" (docs/CONCEPT.md). 새 이름과 문구는 이 문서의 이름 규칙을 따른다
7. **연결 규칙을 지킨다.** 모듈 간 함수 이름·인자·반환값은 [docs/INTERFACES.md](docs/INTERFACES.md)를 따른다. 바꿀 때는 이 문서와 [.github/copilot-instructions.md](.github/copilot-instructions.md)의 요약을 함께 고친다. 팀원은 VS Code Copilot을 쓰므로 팀원용 규칙은 copilot-instructions.md에 있다.
8. **커밋 메시지는 접두사 규칙을 따른다.**
   - `feat`: 새 기능 / `fix`: 버그 수정 / `docs`: 문서 / `refactor`: 구조 변경
   - 예: `fix: 주문 이름 대소문자 인식 오류 수정`

## 팀 협업 규칙 (AI도 동일하게 따름)

- `main`에 직접 push하지 않는다. 기능별 브랜치(예: `feature/voice-input`)에서 작업하고 PR을 올린다.
- 팀원 1명 이상 리뷰 후 jihwanqp1o가 merge한다. merge 후 `main`을 pull 받고 작업 브랜치는 삭제한다.
- PR 설명에는 **무엇을 바꿨는지**, **어떻게 확인했는지**를 적는다.
