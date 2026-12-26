# ZZZ Item Icon

젠레스 존 제로 모드의 토글 아이콘을 **게임 공식 아이템 아이콘과 같은 규격**으로 만드는 도구이자 AI 스킬입니다. 모드 ini에서 부품을 자동으로 꺼내 그립니다.

[English](README.en.md)

**귀중품 스타일** — 굵은 외곽선, 만화풍 음영, 흐르는 원판, 십자 별

![귀중품 스타일](assets/treasure.webp)

**보스 재료 스타일** — 검정에서 붉은색(또는 보라)으로 번지는 바탕, 한 바퀴 회전

![보스 재료 스타일](assets/boss.webp)

## 예시: 캐릭터 무기
게임 속 캐릭터 무기 16종을 같은 규격으로 그린 것입니다. 모양이 다른 물건이 어떻게 나오는지 볼 때 참고하세요.

![귀중품 스타일 무기 16종](assets/weapons_treasure.webp)

![보스 재료 스타일 무기 16종](assets/weapons_boss.webp)

## 왜 만들었나
AI에게 아이콘을 시키면 매번, AI마다 다르게 나옵니다. 그래서 공식 아이콘 119종을 재서 각도·조명·음영·외곽선·바탕·크기를 코드에 고정했습니다.
- **같은 입력이면 같은 그림이 나옵니다.** 같은 PC에서는 파일이 바이트까지 같습니다. 그래픽 카드가 다르면 픽셀 값이 조금 다를 수 있습니다.
- AI가 정하는 것은 "무슨 부품인가"뿐입니다.
- 규격에서 벗어나면 `불합격`이 뜹니다.

## 준비
- Windows, Python 3.10 이상, OpenGL 3.3이 되는 그래픽 카드
- `pip install -r requirements.txt`
- 영상(`--video`)을 뽑을 때만 [ffmpeg](https://ffmpeg.org/)

## 쓰는 법
1. [`references/job-example.json`](references/job-example.json)을 베껴 모드 ini 경로와 토글을 적습니다.
   ```json
   {
    "ini": "C:/Mods/MyMod/Mod.ini",
    "out": "icons",
    "values": {"hat": [0, 1, 2]},
    "icons": [{"name": "hat_1", "toggle": "hat", "value": 1}]
   }
   ```
   `hat = 1`일 때만 그려지는 부품을 알아서 찾습니다.
2. 정지 그림으로 먼저 확인합니다.
   ```
   python -X utf8 scripts/item_icon.py make job.json --style both --still
   ```
   `icons/sheet.png`를 열어 봅니다.
3. `--still`을 빼면 움직이는 장면 전체가 나옵니다.

| 결과 파일 | 내용 |
|---|---|
| `<이름>_treasure.png` | 256px 칸 8×8, 64장 |
| `<이름>_boss.png` | 256px 칸 16열, 120장 |
| `<이름>_<스타일>_still.png` | 대표 한 장 |
| `<이름>_<스타일>.mp4` | `--video`를 붙였을 때 |

부품을 못 찾거나 방향이 틀리면 [`SKILL.md`](SKILL.md)의 표를 보세요. 모드 파일은 읽기만 합니다.

## AI 스킬로 쓰기
이 폴더를 통째로 `~/.claude/skills/zzz-item-icon`(Claude Code) 또는 `~/.agents/skills/zzz-item-icon`(Codex)에 넣고 "토글 아이콘 만들어 줘"라고 하면 됩니다.

## 한계
- 지금은 ZZMI 캐릭터 모드의 3D 부품만 됩니다. **2D 이미지로도 만들 수 있게 하는 것이 다음 목표입니다.**
- ini의 조건문을 전부 흉내 내지는 못합니다. 자동으로 안 되면 그리는 구간을 직접 적습니다.
- 귀중품이 흔들리는 각도와 초당 장수는 파일에 적혀 있지 않아 눈으로 맞춘 값입니다.

## 크레딧
- 맨 위 예시 그림 두 장의 부품: **Kanou Sakura**의 Yidhari Devil Sister 모드
- 무기 예시 그림의 모델: Zenless Zone Zero (HoYoverse)
- 라이브러리: [moderngl](https://github.com/moderngl/moderngl), NumPy, SciPy, Pillow
- 코드는 [Claude Code](https://claude.com/claude-code)와 함께 만들었습니다.

## 라이선스와 주의
코드는 [MIT](LICENSE)입니다. 만든 아이콘은 자유롭게 쓰되, 원래 모드의 이용 조건은 따로 지켜야 합니다.

팬이 만든 비공식 도구이며 HoYoverse와 관계가 없습니다. Zenless Zone Zero와 그 그림의 권리는 HoYoverse에 있습니다. 무기 예시 그림은 게임 속 무기 모델을 이 도구로 그린 것입니다. 게임 모델과 텍스처 파일은 이 저장소에 없습니다.
