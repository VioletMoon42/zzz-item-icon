# ZZZ Item Icon

A tool and AI skill that renders toggle icons for Zenless Zone Zero mods **to the same spec as the game's own item icons**. It pulls the parts straight out of your mod's ini.

[한국어](README.md)

**Treasure style**: thick outline, cel shading, scrolling disc, four-point sparkles

![Treasure style](assets/treasure.webp)

**Boss material style**: black-to-red (or purple) backdrop, one full turn

![Boss material style](assets/boss.webp)

## Examples: character weapons
Sixteen in-game character weapons rendered to the same spec, to show how differently shaped items turn out.

![Sixteen weapons, treasure style](assets/weapons_treasure.webp)

![Sixteen weapons, boss material style](assets/weapons_boss.webp)

## Why
Ask an AI for icons and you get a different look every time, and a different one from every AI. So I measured 119 official icons and fixed the camera, lighting, shading, outline, backdrop and size in code.
- **Same input, same picture.** Files are byte-identical on the same PC. Pixel values may differ slightly on another GPU.
- The AI only decides *which part* to show.
- Anything outside the spec is reported as `불합격` (fail).

## Requirements
- Windows, Python 3.10+, a GPU with OpenGL 3.3
- `pip install -r requirements.txt`
- [ffmpeg](https://ffmpeg.org/), only for `--video`

## Usage
1. Copy [`references/job-example.json`](references/job-example.json) and fill in your mod's ini path and toggles.
   ```json
   {
    "ini": "C:/Mods/MyMod/Mod.ini",
    "out": "icons",
    "values": {"hat": [0, 1, 2]},
    "icons": [{"name": "hat_1", "toggle": "hat", "value": 1}]
   }
   ```
   It finds the part that is only drawn when `hat = 1`.
2. Check stills first, then open `icons/sheet.png`.
   ```
   python -X utf8 scripts/item_icon.py make job.json --style both --still
   ```
3. Drop `--still` to render every frame.

| Output | Contents |
|---|---|
| `<name>_treasure.png` | 64 frames, 8x8 cells of 256 px |
| `<name>_boss.png` | 120 frames, 16 columns of 256 px |
| `<name>_<style>_still.png` | One representative frame |
| `<name>_<style>.mp4` | With `--video` |

If a part is missing or faces the wrong way, see the option table in [`SKILL.md`](SKILL.md) (Korean). Mod files are only read, never changed. Console messages are in Korean.

## Use it as an AI skill
Put this folder in `~/.claude/skills/zzz-item-icon` (Claude Code) or `~/.agents/skills/zzz-item-icon` (Codex) and ask for toggle icons.

## Limits
- Works on 3D parts from ZZMI character mods only. **Support for 2D images is the next goal.**
- It does not emulate every ini condition. When automatic lookup fails, list the draw ranges yourself.
- The treasure swing angle and the frame rate are not stored in the game files, so they are matched by eye.

## Credits
- Parts in the two sample images at the top: Yidhari Devil Sister mod by **Kanou Sakura**
- Models in the weapon examples: Zenless Zone Zero (HoYoverse)
- Libraries: [moderngl](https://github.com/moderngl/moderngl), NumPy, SciPy, Pillow
- Written with [Claude Code](https://claude.com/claude-code)

## License and notes
Code is [MIT](LICENSE). Icons you make are yours to use, but the original mod's terms still apply.

This is an unofficial fan tool, not affiliated with HoYoverse. Zenless Zone Zero and its artwork belong to HoYoverse. The weapon examples are renders of in-game weapon models made with this tool. The repository contains no game model or texture files.
