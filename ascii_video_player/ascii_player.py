import cv2
import sys
import os
import time
import argparse
import subprocess
import shutil
import tempfile
import signal

import numpy as np

try:
    import pygame
    import pygame.freetype
except ImportError:
    print("[ERROR] pygame not found.")
    print("Install it with:  pip install pygame")
    sys.exit(1)

# ─── Constants ───────────────────────────────────────────────────────────────

MAX_DURATION = 2 * 60 + 1

ASCII_CHARS_DENSE = "@%#MBENWQgpqbdOo0GCUDXkh8&$S69Z4aemnwuyzrxsftjlivci!;:,. "
ASCII_CHARS_ART   = "█▓▒░@#MBWQgpqbd08&$S69Z4aemuyzrxsftjlvi!;:,. "

# ─── Tool finder ─────────────────────────────────────────────────────────────

def find_tool(name: str):
    found = shutil.which(name)
    if found:
        return found
    if sys.platform == "win32":
        found = shutil.which(name + ".exe")
        if found:
            return found
        common = [
            r"C:\ffmpeg\bin",
            r"C:\Program Files\ffmpeg\bin",
            r"C:\Program Files (x86)\ffmpeg\bin",
            os.path.expanduser(r"~\ffmpeg\bin"),
            os.path.expanduser(r"~\scoop\shims"),
        ]
        for d in common:
            p = os.path.join(d, name + ".exe")
            if os.path.isfile(p):
                return p
    return None

FFPROBE = find_tool("ffprobe")
FFMPEG  = find_tool("ffmpeg")

# ─── Ctrl+C handler ──────────────────────────────────────────────────────────

_cleanup_fn = None

def _signal_handler(sig, frame):
    if _cleanup_fn:
        _cleanup_fn()
    sys.exit(0)

signal.signal(signal.SIGINT, _signal_handler)

# ─── Video info ──────────────────────────────────────────────────────────────

def get_video_info(path: str):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return 0.0, 30.0, 0, 0
    fps    = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w      = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h      = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    cap.release()
    dur = frames / fps if fps > 0 else 0.0
    if FFPROBE:
        try:
            r = subprocess.run(
                [FFPROBE, "-v", "quiet",
                 "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", path],
                capture_output=True, text=True, timeout=10
            )
            dur = float(r.stdout.strip())
        except Exception:
            pass
    return dur, fps, w, h

# ─── Audio helpers ────────────────────────────────────────────────────────────

def extract_audio(video_path: str, audio_path: str) -> bool:
    if not FFMPEG:
        return False
    try:
        r = subprocess.run(
            [FFMPEG, "-y", "-i", video_path,
             "-vn", "-acodec", "libmp3lame", "-q:a", "4", audio_path],
            capture_output=True, timeout=60
        )
        return (r.returncode == 0
                and os.path.exists(audio_path)
                and os.path.getsize(audio_path) > 0)
    except Exception:
        return False

def mux_audio_into_video(silent_video: str, audio_src: str, output: str) -> bool:
    """Combine silent ASCII video + original audio → final mp4."""
    if not FFMPEG:
        return False
    try:
        r = subprocess.run(
            [FFMPEG, "-y",
             "-i", silent_video,
             "-i", audio_src,
             "-c:v", "copy",
             "-c:a", "aac", "-b:a", "192k",
             "-shortest",
             output],
            capture_output=True, timeout=300
        )
        return r.returncode == 0
    except Exception:
        return False

def play_audio_external(audio_path: str):
    candidates = []
    ffplay = find_tool("ffplay")
    if ffplay:
        candidates.append([ffplay, "-nodisp", "-autoexit",
                            "-loglevel", "quiet", audio_path])
    mpv = find_tool("mpv")
    if mpv:
        candidates.append([mpv, "--no-video", "--really-quiet", audio_path])
    vlc = find_tool("vlc")
    if vlc:
        candidates.append([vlc, "--intf", "dummy", "--play-and-exit", audio_path])
    for cmd in candidates:
        try:
            return subprocess.Popen(cmd,
                                    stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
        except Exception:
            continue
    return None

# ─── Video finder ─────────────────────────────────────────────────────────────

def find_video(video_dir: str):
    exts = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv")
    for fname in sorted(os.listdir(video_dir)):
        if fname.lower().endswith(exts):
            return os.path.join(video_dir, fname)
    return None

def make_output_path(video_path: str) -> str:
    """e.g. video/myvideo.mp4  →  render/myvideo.mp4"""
    script_dir  = os.path.dirname(os.path.abspath(__file__))
    render_dir  = os.path.join(script_dir, "render")
    os.makedirs(render_dir, exist_ok=True)
    basename    = os.path.splitext(os.path.basename(video_path))[0]
    return os.path.join(render_dir, basename + ".mp4")

# ─── Argument parser ─────────────────────────────────────────────────────────

def build_parser():
    p = argparse.ArgumentParser(
        description="ASCII Video Player — borderless pygame window + saves ASCII video"
    )
    p.add_argument("--video",     default=None)
    p.add_argument("--font-size", type=int, default=10,
                   help="Font size in pixels (default: 10)")
    p.add_argument("--skip",      type=int, default=1,
                   help="Process every Nth frame (1=all, 2=half…)")
    p.add_argument("--color",     action="store_true", default=True)
    p.add_argument("--no-color",  dest="color", action="store_false")
    p.add_argument("--charset",   choices=["dense", "art"], default="dense")
    p.add_argument("--loop",      action="store_true", default=False)
    p.add_argument("--no-audio",  action="store_true", default=False)
    p.add_argument("--no-export", action="store_true", default=False,
                   help="Skip saving the ASCII video file")
    return p

# ─── Render one frame to a numpy BGR image ───────────────────────────────────

def render_ascii_frame(frame_bgr, font, chars: str, n_chars: int,
                       COLS: int, ROWS: int,
                       CELL_W: int, CELL_H: int,
                       WIN_W: int, WIN_H: int,
                       use_color: bool,
                       gray_cache: dict,
                       surface: pygame.Surface) -> np.ndarray:
    """
    Draws ASCII art onto `surface` and returns it as a BGR numpy array
    suitable for cv2.VideoWriter.
    """
    small = cv2.resize(frame_bgr, (COLS, ROWS), interpolation=cv2.INTER_LINEAR)
    gray  = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

    surface.fill((0, 0, 0))

    for row in range(ROWS):
        y = row * CELL_H
        for col in range(COLS):
            intensity = int(gray[row, col])
            ch        = chars[int(intensity / 255 * n_chars)]
            if use_color:
                b, g, r = small[row, col]
                surf = font.render(ch, True, (int(r), int(g), int(b)))
            else:
                surf = gray_cache[intensity]
            surface.blit(surf, (col * CELL_W, y))

    # Convert pygame surface → numpy BGR for VideoWriter
    rgb_array = pygame.surfarray.array3d(surface)   # shape: (W, H, 3) RGB
    rgb_array = np.transpose(rgb_array, (1, 0, 2))  # → (H, W, 3)
    bgr_array = cv2.cvtColor(rgb_array, cv2.COLOR_RGB2BGR)
    return bgr_array

# ─── Main player + exporter ──────────────────────────────────────────────────

def play(video_path: str, args):
    global _cleanup_fn

    dur, fps, vid_w, vid_h = get_video_info(video_path)

    if dur > MAX_DURATION:
        print(f"[ERROR] Video is {dur:.1f}s > {MAX_DURATION}s (2 min 1 sec limit).")
        sys.exit(1)

    WIN_W = vid_w if vid_w > 0 else 1095
    WIN_H = vid_h if vid_h > 0 else 546

    chars   = ASCII_CHARS_DENSE if args.charset == "dense" else ASCII_CHARS_ART
    n_chars = len(chars) - 1

    # ─ Pygame init — borderless window
    pygame.init()
    screen = pygame.display.set_mode((WIN_W, WIN_H), pygame.NOFRAME)
    pygame.display.set_caption("ASCII Video Player")

    # ─ Font
    font      = None
    font_size = args.font_size
    for fname in ["Consolas", "Courier New", "Lucida Console",
                  "DejaVu Sans Mono", "Liberation Mono", "Courier"]:
        try:
            f = pygame.font.SysFont(fname, font_size, bold=False)
            if f:
                font = f
                break
        except Exception:
            continue
    if font is None:
        font = pygame.font.Font(None, font_size)

    char_surf = font.render("@", True, (255, 255, 255))
    CELL_W    = char_surf.get_width()
    CELL_H    = char_surf.get_height()
    COLS      = max(1, WIN_W // CELL_W)
    ROWS      = max(1, WIN_H // CELL_H)

    print(f"  Window   : {WIN_W}x{WIN_H} px  (borderless)")
    print(f"  Font     : {font_size}px  →  cell {CELL_W}x{CELL_H}px")
    print(f"  Grid     : {COLS} cols × {ROWS} rows")

    gray_cache = {}
    if not args.color:
        for intensity in range(256):
            ch   = chars[int(intensity / 255 * n_chars)]
            surf = font.render(ch, True, (intensity, intensity, intensity))
            gray_cache[intensity] = surf

    # ─ Audio setup
    audio_proc = None
    tmp_dir    = tempfile.mkdtemp()
    tmp_audio  = os.path.join(tmp_dir, "audio.mp3")
    has_audio  = False

    if not args.no_audio:
        if not FFMPEG:
            print("[WARNING] ffmpeg not found — audio disabled.")
        else:
            has_audio = extract_audio(video_path, tmp_audio)
            if has_audio:
                try:
                    pygame.mixer.init()
                    pygame.mixer.music.load(tmp_audio)
                    pygame.mixer.music.play()
                except Exception:
                    audio_proc = play_audio_external(tmp_audio)
            else:
                print("[WARNING] No audio track found or extraction failed.")

    # ─ VideoWriter setup (silent; audio muxed later)
    output_path        = make_output_path(video_path)
    tmp_silent_video   = os.path.join(tmp_dir, "silent.mp4")
    writer             = None

    if not args.no_export:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(tmp_silent_video, fourcc, fps, (WIN_W, WIN_H))
        if not writer.isOpened():
            print("[WARNING] VideoWriter could not be opened — export disabled.")
            writer = None
        else:
            print(f"  Exporting: {os.path.basename(output_path)}")

    # ─ Open video
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"[ERROR] Cannot open video: {video_path}")
        sys.exit(1)

    # ─ Cleanup
    def cleanup():
        cap.release()
        if writer:
            writer.release()
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
        if audio_proc:
            try: audio_proc.terminate()
            except Exception: pass
        pygame.quit()

    _cleanup_fn = cleanup

    frame_idx  = 0
    start_time = time.perf_counter()
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    running    = True

    print(f"  Playing…   (Ctrl+C to stop)")

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        if not running:
            break

        ret, frame_bgr = cap.read()
        if not ret:
            if args.loop:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                frame_idx = 0
                start_time = time.perf_counter()
                if pygame.mixer.get_init():
                    pygame.mixer.music.rewind()
                    pygame.mixer.music.play()
                elif audio_proc and tmp_audio:
                    try: audio_proc.terminate()
                    except Exception: pass
                    audio_proc = play_audio_external(tmp_audio)
                continue
            break

        # Render ASCII frame onto pygame surface + get BGR array
        bgr_frame = render_ascii_frame(
            frame_bgr, font, chars, n_chars,
            COLS, ROWS, CELL_W, CELL_H, WIN_W, WIN_H,
            args.color, gray_cache, screen
        )

        # Write to video file
        if writer:
            writer.write(bgr_frame)

        pygame.display.flip()

        # Progress indicator
        if total_frames > 0 and frame_idx % 30 == 0:
            pct = min(100, int(frame_idx / total_frames * 100))
            print(f"\r  Progress : {pct:3d}%  frame {frame_idx}/{total_frames}", end="", flush=True)

        # Timing sync
        target_t = frame_idx / fps
        elapsed  = time.perf_counter() - start_time
        wait_ms  = int((target_t - elapsed) * 1000)
        if wait_ms > 1:
            pygame.time.wait(min(wait_ms, 50))

        frame_idx += 1

    print()  # newline after progress

    cleanup()

    # ─ Mux audio into exported video
    if writer and not args.no_export:
        if has_audio and FFMPEG:
            print(f"  Muxing audio into export…")
            ok = mux_audio_into_video(tmp_silent_video, video_path, output_path)
            if ok:
                print(f"  ✓ Saved: {output_path}")
            else:
                # fallback: just copy silent video
                shutil.copy2(tmp_silent_video, output_path)
                print(f"  ✓ Saved (no audio): {output_path}")
        else:
            shutil.copy2(tmp_silent_video, output_path)
            print(f"  ✓ Saved (no audio): {output_path}")

    # Cleanup temp
    shutil.rmtree(tmp_dir, ignore_errors=True)

    print("[ASCII Player] Done.")

# ─── Entry point ─────────────────────────────────────────────────────────────

def main():
    parser = build_parser()
    args   = parser.parse_args()

    if args.video is None:
        video_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "video")
        if not os.path.isdir(video_dir):
            print("[ERROR] 'video/' folder not found.")
            sys.exit(1)
        video_path = find_video(video_dir)
        if video_path is None:
            print("[ERROR] No video file found in 'video/' folder.")
            print("Supported: .mp4  .mov  .avi  .mkv  .webm  .m4v  .flv")
            sys.exit(1)
    else:
        video_path = os.path.abspath(args.video)
        if not os.path.isfile(video_path):
            print(f"[ERROR] File not found: {video_path}")
            sys.exit(1)

    dur, fps, vid_w, vid_h = get_video_info(video_path)
    output_path = make_output_path(video_path)

    print(f"\n╔══════════════════════════════╗")
    print(f"║     ASCII Video Player       ║")
    print(f"╚══════════════════════════════╝\n")
    print(f"  Video    : {os.path.basename(video_path)}")
    print(f"  Size     : {vid_w}x{vid_h}  ({fps:.1f} fps)")
    print(f"  Duration : {dur:.1f}s  (Max: {MAX_DURATION}s)")
    print(f"  Font     : {args.font_size}px")
    print(f"  Color    : {'On' if args.color else 'Off'}")
    print(f"  Audio    : {'Off' if args.no_audio else 'On'}")
    print(f"  Export   : {'Off (--no-export)' if args.no_export else os.path.basename(output_path)}")
    print(f"  ffmpeg   : {FFMPEG or 'NOT FOUND'}")
    print(f"\n  Close    : Ctrl+C in this terminal")

    if dur > MAX_DURATION:
        print(f"\n[ERROR] Video {dur:.1f}s exceeds {MAX_DURATION}s limit.")
        sys.exit(1)

    print(f"\nPress Enter to start…")
    try:
        input()
    except KeyboardInterrupt:
        sys.exit(0)

    play(video_path, args)


if __name__ == "__main__":
    main()