# 🎬 ASCII Video Player

Converts any video into colored ASCII characters drawn in a **borderless window** at the video's own resolution. Audio plays in sync.

```
@%#MBE░▒▓█  ← your video, drawn with these characters
```

---

## 📁 Folder Structure

```
ascii_video_player/
├── ascii_player.py   ← Main program
├── video/            ← Put your video here
│   └── (add your video file here)
├── render/           ← Your rendered video
└── README.md
```

---

## ⚙️ Requirements

### Python libraries
```bash
pip install opencv-python pygame numpy
```

### System tools (for audio)

**Windows:**
```powershell
winget install Gyan.FFmpeg
```
Or download from https://ffmpeg.org/download.html and add `bin/` to PATH.

**Linux:**
```bash
sudo apt install ffmpeg
```

**macOS:**
```bash
brew install ffmpeg
```

---

## 🚀 Usage

1. Drop a video into the `video/` folder (**max 2 minutes 1 second**)
2. Run:

```bash
python ascii_player.py
```

3. Press **Enter** to start. Close with **Ctrl+C** in the terminal.

### Options

```bash
# Smaller font = more characters = more detail
python ascii_player.py --font-size 7

# Skip every 2nd frame (faster on slower machines)
python ascii_player.py --skip 2

# Grayscale mode
python ascii_player.py --no-color

# Use unicode block characters (█▓▒░)
python ascii_player.py --charset art

# Loop the video
python ascii_player.py --loop

# Disable audio
python ascii_player.py --no-audio

# Specific video file
python ascii_player.py --video path/to/video.mp4

# Combined
python ascii_player.py --font-size 8 --skip 2 --color
```

---

## 🎨 How It Works

1. Each video frame is resized to fit the character grid
2. Every pixel's brightness maps to an ASCII character:
   - Dark pixel → `@`, `#`, `M`, `B` (dense characters)
   - Mid tone   → `s`, `f`, `t`, `j`
   - Bright pixel → `.`, ` ` (space)
3. In color mode each character is painted with the original pixel's RGB color
4. Audio is extracted with ffmpeg and played via pygame.mixer

---

## 🔧 Troubleshooting

| Problem | Solution |
|---|---|
| Too slow / choppy | Add `--skip 2` or `--skip 3` |
| Image too small | Decrease `--font-size` (e.g. `--font-size 7`) |
| No colors | Make sure your terminal/OS supports True Color |
| No audio | Install ffmpeg and make sure it's on PATH |
| Duration error | Video must be under 2 min 1 sec |

---

## 📋 Supported Formats

`.mp4` `.mov` `.avi` `.mkv` `.webm` `.m4v` `.flv`
