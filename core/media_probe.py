"""Media metadata probing, hardware decoder detection, and motion-photo helpers."""

import json
import logging
import os
import subprocess
import tempfile
import threading

from core.paths import get_ffmpeg_path, get_ffprobe_path

logger = logging.getLogger("BoomerangPlayer")

AUDIO_EXTS = ('.mp3', '.wav', '.aac', '.flac', '.m4a', '.ogg', '.wma')


def _parse_positive_float(val):
    if val is None or val == 'N/A':
        return None
    try:
        parsed = float(val)
        return parsed if parsed > 0 else None
    except (ValueError, TypeError):
        return None


def probe_media_info(file_path, timeout=10):
    """Probe media metadata using ffprobe.

    Returns a dictionary with ``fps``, ``duration_ms``, ``nb_frames``,
    ``codec``, ``is_audio_only``, ``is_hdr``, ``color_transfer``,
    ``color_primaries``, and ``audio_tracks_info``.
    """
    default_info = {
        'fps': 30.0,
        'duration_ms': 0.0,
        'nb_frames': 0,
        'codec': None,
        'is_audio_only': False,
        'is_hdr': False,
        'color_transfer': '',
        'color_primaries': '',
        'audio_tracks_info': [],
    }
    try:
        ffprobe_path = get_ffprobe_path()
        cmd = [
            ffprobe_path, "-v", "error",
            "-show_entries",
            "stream=index,codec_type,codec_name,avg_frame_rate,r_frame_rate,duration,nb_frames,channels,color_space,color_transfer,color_primaries:stream_disposition=attached_pic:stream_tags=language,title:format=duration",
            "-of", "json", file_path,
        ]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        proc = subprocess.run(
            cmd, creationflags=creationflags, capture_output=True, text=True, timeout=timeout
        )
        if proc.returncode != 0:
            logger.warning(f"ffprobe returned code {proc.returncode}: {proc.stderr}")
            return default_info

        data = json.loads(proc.stdout)
        streams = data.get('streams', [])

        audio_tracks_info = []
        audio_idx = 0
        for s in streams:
            if s.get('codec_type') == 'audio':
                tags = s.get('tags', {})
                audio_tracks_info.append({
                    'index': audio_idx,
                    'stream_index': s.get('index'),
                    'codec': s.get('codec_name', 'unknown'),
                    'language': tags.get('language', 'und'),
                    'title': tags.get('title', ''),
                    'channels': s.get('channels', 2),
                })
                audio_idx += 1

        video_stream = next(
            (s for s in streams
             if s.get('codec_type') == 'video' and not s.get('disposition', {}).get('attached_pic')),
            None,
        )
        audio_stream = next((s for s in streams if s.get('codec_type') == 'audio'), None)

        is_audio_ext = bool(file_path and file_path.lower().endswith(AUDIO_EXTS))
        is_audio_only = (audio_stream is not None and (video_stream is None or is_audio_ext))

        is_hdr = False
        color_transfer = ''
        color_primaries = ''
        if video_stream and not is_audio_only:
            color_transfer = video_stream.get('color_transfer', '')
            color_primaries = video_stream.get('color_primaries', '')
            if color_transfer in ('smpte2084', 'arib-std-b67') or color_primaries == 'bt2020':
                is_hdr = True

        if not is_hdr and not is_audio_only and file_path:
            bn = os.path.basename(file_path).lower()
            if '.hdr.' in bn or '_hdr_' in bn or bn.endswith('hdr') or 'hdr10' in bn:
                is_hdr = True

        stream = audio_stream if is_audio_only else (video_stream if video_stream is not None else audio_stream)
        if not stream:
            default_info['audio_tracks_info'] = audio_tracks_info
            default_info['is_audio_only'] = is_audio_only
            return default_info

        fmt = data.get('format', {})
        if is_audio_only:
            fps = 30.0
        else:
            fps_str = stream.get('avg_frame_rate') or stream.get('r_frame_rate') or '30/1'
            if '/' in fps_str:
                num, den = map(int, fps_str.split('/'))
                fps = num / den if den != 0 else 30.0
            else:
                fps = float(fps_str)

        duration = _parse_positive_float(stream.get('duration'))
        if duration is None:
            duration = _parse_positive_float(fmt.get('duration')) or 0.0

        if is_audio_only:
            nb_frames = max(1, int(round(duration * fps))) if duration > 0 else 0
        else:
            nb_frames_val = stream.get('nb_frames', 0)
            if nb_frames_val == 'N/A' or nb_frames_val is None:
                nb_frames = 0
            else:
                try:
                    nb_frames = int(nb_frames_val)
                except (ValueError, TypeError):
                    nb_frames = 0
            if nb_frames == 0 and duration > 0:
                nb_frames = int(duration * fps)

        codec = stream.get('codec_name', 'unknown')
        return {
            'fps': fps,
            'duration_ms': duration * 1000.0,
            'nb_frames': nb_frames,
            'codec': codec,
            'is_audio_only': is_audio_only,
            'is_hdr': is_hdr,
            'color_transfer': color_transfer,
            'color_primaries': color_primaries,
            'audio_tracks_info': audio_tracks_info,
        }
    except Exception as e:
        logger.error(f"ffprobe error: {e}", exc_info=True)
        return default_info


def detect_best_hwaccel_async(config):
    """Detect the best hardware decoding method supported by system ffmpeg."""
    current_accel = config.get('detected_hwaccel', 'auto')
    if current_accel and current_accel != 'auto' and current_accel in ('cuda', 'd3d11va', 'dxva2'):
        logger.debug(f"[GPU Detect] Already configured with verified hwaccel: {current_accel}. Skipping probe.")
        return

    def worker():
        try:
            ffmpeg_path = get_ffmpeg_path()
            dummy_file = os.path.join(tempfile.gettempdir(), "boomerang_dummy.mp4")

            if os.path.exists(dummy_file):
                try:
                    os.remove(dummy_file)
                except OSError as err:
                    logger.warning(f"[GPU Detect] Failed to delete existing dummy file {dummy_file}: {err}")

            creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            gen_cmd = [
                ffmpeg_path, "-y", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=1",
                "-t", "1", "-pix_fmt", "yuv420p", dummy_file
            ]
            res = subprocess.run(
                gen_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=creationflags, timeout=5
            )
            if res.returncode != 0 or not os.path.exists(dummy_file):
                logger.warning("[GPU Detect] Failed to generate dummy video for testing.")
                return

            best_accel = 'auto'
            for accel in ('cuda', 'd3d11va', 'dxva2'):
                test_cmd = [
                    ffmpeg_path, "-y", "-hwaccel", accel, "-i", dummy_file, "-f", "null", "-"
                ]
                try:
                    res_test = subprocess.run(
                        test_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=creationflags, timeout=3
                    )
                    if res_test.returncode == 0:
                        best_accel = accel
                        logger.info(f"[GPU Detect] Hardware acceleration '{accel}' is verified and working.")
                        break
                except Exception:
                    continue

            if os.path.exists(dummy_file):
                try:
                    os.remove(dummy_file)
                except OSError as err:
                    logger.warning(f"[GPU Detect] Failed to delete dummy file {dummy_file}: {err}")

            config['detected_hwaccel'] = best_accel
        except Exception as e:
            logger.error(f"[GPU Detect] Error during detection: {e}")

    threading.Thread(target=worker, daemon=True).start()


def get_embedded_video_offset(file_path):
    """Return byte offset of an appended MP4 clip in a JPEG Motion Photo, or None."""
    if not file_path.lower().endswith(('.jpg', '.jpeg')):
        return None
    try:
        if not os.path.exists(file_path):
            return None

        file_size = os.path.getsize(file_path)
        if file_size < 16:
            return None

        chunk_size = 1024 * 1024
        overlap = 16
        with open(file_path, 'rb') as f:
            offset = 0
            prev_tail = b''
            while offset < file_size:
                f.seek(offset)
                chunk = prev_tail + f.read(chunk_size)
                if not chunk:
                    break

                idx = chunk.find(b'ftyp')
                while idx != -1:
                    box_start_in_chunk = idx - 4
                    if box_start_in_chunk >= 0:
                        box_size = int.from_bytes(chunk[box_start_in_chunk:idx], 'big')
                        if 8 <= box_size <= 1024:
                            actual_file_offset = (offset - len(prev_tail)) + box_start_in_chunk
                            if 0 <= actual_file_offset < file_size:
                                return actual_file_offset
                    idx = chunk.find(b'ftyp', idx + 4)

                prev_tail = chunk[-overlap:] if len(chunk) >= overlap else chunk
                offset += chunk_size
    except Exception as e:
        logger.debug(f"Error checking embedded video: {e}")
    return None
