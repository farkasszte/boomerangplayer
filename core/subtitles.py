"""Subtitle parsing and embedded subtitle extraction helpers."""

import json
import logging
import os
import re
import subprocess

from core.paths import get_ffmpeg_path, get_ffprobe_path

logger = logging.getLogger("BoomerangPlayer")


def clean_subtitle_text(text):
    """Clean subtitle text by removing HTML-like tags and curly-brace style tags."""
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\{[^}]*\}', '', text)
    return text.strip()


def time_to_ms(h, m, s, ms):
    return int(h) * 3600000 + int(m) * 60000 + int(s) * 1000 + int(ms)


def parse_subtitle_file(filepath, fps=30.0):
    """Parse SRT, VTT, SUB, or ASS/SSA files into ``[{'start', 'end', 'text'}]``."""
    if not os.path.exists(filepath):
        return []

    ext = os.path.splitext(filepath)[1].lower()

    content = ""
    for enc in ['utf-8', 'utf-8-sig', 'cp1250', 'iso-8859-2', 'latin-1']:
        try:
            with open(filepath, 'r', encoding=enc) as f:
                content = f.read()
            break
        except Exception:
            continue

    if not content:
        return []

    if ext == '.srt':
        return parse_srt(content)
    if ext == '.vtt':
        return parse_vtt(content)
    if ext == '.sub':
        return parse_sub(content, fps)
    if ext in ('.ssa', '.ass'):
        return parse_ass(content)

    return []


def parse_srt(content):
    subtitles = []
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    pattern = re.compile(
        r'(?:\d+\n)?(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})\n([\s\S]*?)(?=\n\n|\n*$)'
    )
    for match in pattern.finditer(content):
        sh, sm, ss, sms, eh, em, es, ems, text = match.groups()
        start = time_to_ms(sh, sm, ss, sms)
        end = time_to_ms(eh, em, es, ems)
        text_clean = clean_subtitle_text(text)
        if text_clean:
            subtitles.append({'start': start, 'end': end, 'text': text_clean})
    return subtitles


def parse_vtt(content):
    subtitles = []
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    timestamp_pattern = re.compile(
        r'(\d{2}:\d{2}:\d{2}\.\d{3}|\d{2}:\d{2}\.\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}\.\d{3}|\d{2}:\d{2}\.\d{3})\n([\s\S]*?)(?=\n\n|\n*$)'
    )

    def parse_vtt_timestamp(ts):
        parts = ts.split(':')
        if len(parts) == 3:
            h, m, s_ms = parts
            s, ms = s_ms.split('.')
            return time_to_ms(h, m, s, ms)
        if len(parts) == 2:
            m, s_ms = parts
            s, ms = s_ms.split('.')
            return time_to_ms(0, m, s, ms)
        return 0

    for match in timestamp_pattern.finditer(content):
        start_ts, end_ts, text = match.groups()
        start = parse_vtt_timestamp(start_ts)
        end = parse_vtt_timestamp(end_ts)
        text_clean = clean_subtitle_text(text)
        if text_clean:
            subtitles.append({'start': start, 'end': end, 'text': text_clean})
    return subtitles


def parse_sub(content, fps=30.0):
    subtitles = []
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    pattern = re.compile(r'^\{(\d+)\}\{(\d+)\}(.*)$', re.MULTILINE)
    if fps <= 0:
        fps = 30.0
    for match in pattern.finditer(content):
        start_frame, end_frame, text = match.groups()
        start = int(int(start_frame) * 1000 / fps)
        end = int(int(end_frame) * 1000 / fps)
        text_clean = clean_subtitle_text(text.replace('|', '\n'))
        if text_clean:
            subtitles.append({'start': start, 'end': end, 'text': text_clean})
    return subtitles


def parse_ass(content):
    subtitles = []
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    lines = content.split('\n')
    dialogue_pattern = re.compile(
        r'^Dialogue:\s*[^,]*,([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([\s\S]*)$'
    )

    def parse_ass_timestamp(ts):
        parts = ts.split(':')
        if len(parts) == 3:
            h, m, s_cs = parts
            s, cs = s_cs.split('.')
            return int(h) * 3600000 + int(m) * 60000 + int(s) * 1000 + int(cs) * 10
        return 0

    for line in lines:
        match = dialogue_pattern.match(line)
        if match:
            start_ts, end_ts, _, _, _, _, _, _, text = match.groups()
            start = parse_ass_timestamp(start_ts)
            end = parse_ass_timestamp(end_ts)
            clean_text = clean_subtitle_text(text.replace('\\N', '\n').replace('\\n', '\n'))
            if clean_text:
                subtitles.append({'start': start, 'end': end, 'text': clean_text})
    return subtitles


def get_embedded_subtitles_info(filepath):
    """Scan a media file using ffprobe for subtitle streams."""
    try:
        ffprobe_path = get_ffprobe_path()
        cmd = [
            ffprobe_path, "-v", "error",
            "-show_entries", "stream=index,codec_type,codec_name:stream_tags=language,title",
            "-of", "json", filepath
        ]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        result = subprocess.check_output(cmd, creationflags=creationflags).decode('utf-8', errors='ignore')
        data = json.loads(result)
        streams = data.get('streams', [])

        subtitle_streams = []
        for s in streams:
            if s.get('codec_type') == 'subtitle':
                tags = s.get('tags', {})
                subtitle_streams.append({
                    'index': s.get('index'),
                    'codec': s.get('codec_name', 'unknown'),
                    'language': tags.get('language', 'und'),
                    'title': tags.get('title', '')
                })
        return subtitle_streams
    except Exception as e:
        logger.debug(f"Error querying embedded subtitles: {e}")
        return []


def extract_embedded_subtitle(filepath, stream_index):
    """Extract a subtitle stream from video to SRT text using ffmpeg."""
    try:
        ffmpeg_path = get_ffmpeg_path()
        cmd = [
            ffmpeg_path, "-y", "-i", filepath,
            "-map", f"0:{stream_index}",
            "-f", "srt", "-"
        ]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        return subprocess.check_output(cmd, creationflags=creationflags).decode('utf-8', errors='ignore')
    except Exception as e:
        logger.debug(f"Error extracting embedded subtitle stream {stream_index}: {e}")
        return ""
