"""Time formatting, Qt log routing, and software image-adjustment bridge."""

import logging
import sys


def format_time(ms):
    if ms is None:
        return "0:00"
    ms = int(ms)
    seconds = (ms // 1000) % 60
    minutes = (ms // (1000 * 60)) % 60
    hours = ms // (1000 * 60 * 60)
    if hours > 0:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"


def format_chrono_time(ms):
    """Format milliseconds as MM:SS.mmm for chronometer display."""
    if ms is None:
        return "00:00.000"
    ms = int(ms)
    minutes = (ms // (1000 * 60)) % 60
    seconds = (ms // 1000) % 60
    millis = ms % 1000
    return f"{minutes:02}:{seconds:02}.{millis:03d}"


def qt_message_handler(mode, context, message):
    suppressed = [
        "QFont::setPointSize: Point size <= 0",
    ]
    if any(s in message for s in suppressed):
        return
    if not message.strip():
        return
    qt_logger = logging.getLogger("Qt")

    mode_str = str(mode)
    if "Debug" in mode_str or mode == 0:
        qt_logger.debug(message)
    elif "Info" in mode_str or mode == 4:
        qt_logger.info(message)
    elif "Warning" in mode_str or mode == 1:
        qt_logger.warning(message)
    else:
        qt_logger.error(message)


def log_debug(msg):
    if "--debug" in sys.argv:
        logging.getLogger("BoomerangPlayer").debug(msg)


def apply_software_adjustments(
    arr, b, c, g, s, hue_val, temp_val, exposure_mult, invert_val, sharpen_val, blur_val
):
    """Apply software image adjustments to a 4-channel uint8 array (H, W, 4) in-place."""
    import numpy as np
    import adjustments

    height, width = arr.shape[:2]
    inplace_fn = getattr(adjustments, 'apply_adjustments_inplace', None)
    if inplace_fn is not None:
        buf = bytearray(arr.data)
        inplace_fn(
            buf, width, height, b, c, g, s, hue_val, temp_val,
            exposure_mult, invert_val, sharpen_val, blur_val,
        )
        arr[:] = np.frombuffer(buf, dtype=np.uint8).reshape(arr.shape)
        return

    out = adjustments.apply_adjustments(
        arr.tobytes(), width, height, b, c, g, s, hue_val, temp_val,
        exposure_mult, invert_val, sharpen_val, blur_val,
    )
    arr[:] = np.frombuffer(out, dtype=np.uint8).reshape(arr.shape)
