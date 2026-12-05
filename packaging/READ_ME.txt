VOICE SHELL - 터미널 속 마법사

키보드가 고장 난 낡은 터미널. 마이크에 영어 주문을 외쳐 오류 몬스터를 물리치고 시스템을 복구하세요.

[실행]
VoiceShell.exe를 더블클릭하면 됩니다. Python을 따로 설치할 필요가 없습니다.
- VoiceShell.exe는 python.org의 서명된 공식 Python이라 스마트 앱 컨트롤이 켜진 PC에서도 실행됩니다.
  (아이콘이 Python 모양이에요. 옆의 dll 파일과 python, game 폴더는 지우지 마세요.)
- VoiceShell-demo.exe는 발표 시연용 빠른 모드예요. 몬스터 체력이 줄어 2분 안팎에 끝납니다.
- VoiceShell-auto.exe는 자동 시연이에요. 마이크 없이 컴퓨터가 혼자 주문을 외치며 한 판을 플레이합니다. (Ctrl+C로 중단)
- 창은 자동으로 최대화됩니다. 오프닝은 아무 키나 누르면 건너뜁니다.
- 이 폴더 안의 python 폴더는 python.org에서 받은 공식 Python입니다. 지우면 실행되지 않습니다.

[Windows가 "PC 보호" 경고를 띄울 때]
"추가 정보"를 누른 뒤 "실행"을 누르면 됩니다.
경고를 아예 피하려면, zip 파일을 오른쪽 클릭 > 속성 > 맨 아래 "차단 해제"에 체크한 뒤 압축을 풀어 주세요.

[조작]
타이틀 화면: Enter 시작 / H 주문 목록 / Q 종료
주문을 말하고 잠깐 멈추면 인식됩니다. 10초 안에 주문이 인식되지 않으면 턴이 넘어갑니다.
음성이 안 먹히면 키보드로 주문 이름을 치고 Enter를 눌러도 됩니다. (비상 입력)

  처음부터 쓸 수 있는 주문 (괄호 안은 MP)
  fireball  (fire ball, fire)     공격 (10)
  lightning (thunder)             공격, 가끔 크리티컬 (15)
  shield    (protect, defend)     다음 공격 막기 (5)
  heal      (cure)                체력 회복 (15)

  LEVEL UP 카드로 배우는 주문
  ice       (freeze, frost)       공격 + 몬스터 공격 1번 멈춤 (15)
  meteor                          강한 공격 (30)
  focus     (meditate)            마나 회복 (0)
  drain                           공격하고 그만큼 체력 회복 (20)

몬스터 4마리를 차례로 쓰러뜨리면 시스템이 복구됩니다. 몬스터를 쓰러뜨릴 때마다 LEVEL UP!
최대 체력·마나가 오르고 회복한 뒤, 보상 카드 3장(새 주문 / 공격 강화 / 마력 강화) 중 하나를
one / two / three 로 외치거나 1 / 2 / 3 을 눌러 고르세요. 마나는 몬스터 턴마다 10 회복됩니다.

[마이크가 안 잡힐 때]
1. Windows 설정 > 개인 정보 및 보안 > 마이크 > "데스크톱 앱에서 마이크에 액세스하도록 허용"을 켭니다.
2. Windows 설정 > 시스템 > 소리 > 입력에서 쓸 마이크를 기본 장치로 고릅니다.

소스 코드와 자세한 설명: https://github.com/jihwanqp1o/opensource-sw-project
