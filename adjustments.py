"""Software image adjustments on an RGBA byte buffer.

One call handles one whole frame: the caller passes the frame's raw bytes
(width * height * 4, ARGB32/QImage order: B, G, R, A) and gets the adjusted
bytes back. Keeping the API at frame granularity lets the heavy pixel work move
to native code without touching the Qt rendering path.
"""

import numpy as np


def _lut(b, c, g):
    x = np.arange(256, dtype=np.float32)
    lut = x * c + b
    # A zero (or negative) gamma means "no gamma", the same rule the GPU shader uses.
    if g != 1.0 and g > 0:
        lut = np.clip(lut, 0, 255)
        lut = 255.0 * np.power(lut / 255.0, 1.0 / g)
    return np.clip(lut, 0, 255).astype(np.uint8)


def apply_adjustments(buf: bytes, width: int, height: int,
                      b: float, c: float, g: float, s: float,
                      hue_val: float, temp_val: float,
                      exposure_mult: float, invert_val: float,
                      sharpen_val: float, blur_val: float) -> bytes:
    """Apply brightness/contrast/gamma/saturation/hue/temperature/exposure/invert/blur/sharpen to a frame."""
    if width <= 0 or height <= 0 or len(buf) != width * height * 4:
        raise ValueError(
            f"frame buffer of {len(buf)} bytes does not match {width}x{height} RGBA"
        )

    arr = np.frombuffer(buf, dtype=np.uint8).reshape((height, width, 4)).copy()

    # 1. Blur & Sharpen (slice convolution)
    if blur_val > 0 or sharpen_val > 0:
        orig = arr[:, :, :3].astype(np.float32)
        top = np.empty_like(orig)
        top[:-1, :] = orig[1:, :]
        top[-1, :] = orig[-1, :]

        bottom = np.empty_like(orig)
        bottom[1:, :] = orig[:-1, :]
        bottom[0, :] = orig[0, :]

        left = np.empty_like(orig)
        left[:, :-1] = orig[:, 1:]
        left[:, -1] = orig[:, -1]

        right = np.empty_like(orig)
        right[:, 1:] = orig[:, :-1]
        right[:, 0] = orig[:, 0]

        if blur_val > 0:
            blurred = (orig * 4.0 + top + bottom + left + right) * 0.125
            orig = orig + (blur_val * 0.01) * (blurred - orig)
        if sharpen_val > 0:
            sharpened = orig * 5.0 - (top + bottom + left + right)
            orig = orig + (sharpen_val * 0.01) * (sharpened - orig)

        arr[:, :, :3] = np.clip(orig, 0, 255).astype(np.uint8)

    # 2. Exposure
    if exposure_mult != 1.0:
        arr[:, :, :3] = np.clip(arr[:, :, :3].astype(np.float32) * exposure_mult, 0, 255).astype(np.uint8)

    # 3. Brightness, Contrast & Gamma
    if b != 0 or c != 1.0 or g != 1.0:
        arr[:, :, :3] = _lut(b, c, g)[arr[:, :, :3]]

    # 4. Saturation
    if s != 1.0:
        b_chan = arr[:, :, 0].astype(np.float32)
        g_chan = arr[:, :, 1].astype(np.float32)
        r_chan = arr[:, :, 2].astype(np.float32)
        gray = 0.299 * r_chan + 0.587 * g_chan + 0.114 * b_chan
        arr[:, :, 0] = np.clip(gray + s * (b_chan - gray), 0, 255).astype(np.uint8)
        arr[:, :, 1] = np.clip(gray + s * (g_chan - gray), 0, 255).astype(np.uint8)
        arr[:, :, 2] = np.clip(gray + s * (r_chan - gray), 0, 255).astype(np.uint8)

    # 5. Hue Rotation (Rodrigues' rotation formula)
    if hue_val != 0:
        rgb = arr[:, :, :3].astype(np.float32)
        b_ch = rgb[:, :, 0]
        g_ch = rgb[:, :, 1]
        r_ch = rgb[:, :, 2]

        rad = hue_val * np.pi / 180.0
        cos_a = np.cos(rad)
        sin_a = np.sin(rad)
        one_minus_cos = 1.0 - cos_a

        cross_b = 0.57735 * (r_ch - g_ch)
        cross_g = 0.57735 * (b_ch - r_ch)
        cross_r = 0.57735 * (g_ch - b_ch)

        dot_term = 0.333333 * (b_ch + g_ch + r_ch) * one_minus_cos

        arr[:, :, 0] = np.clip(b_ch * cos_a + cross_b * sin_a + dot_term, 0, 255).astype(np.uint8)
        arr[:, :, 1] = np.clip(g_ch * cos_a + cross_g * sin_a + dot_term, 0, 255).astype(np.uint8)
        arr[:, :, 2] = np.clip(r_ch * cos_a + cross_r * sin_a + dot_term, 0, 255).astype(np.uint8)

    # 6. Temperature (Warmth)
    if temp_val != 0:
        shift = temp_val * 0.15 * 2.55
        arr[:, :, 2] = np.clip(arr[:, :, 2].astype(np.float32) + shift, 0, 255).astype(np.uint8)
        arr[:, :, 0] = np.clip(arr[:, :, 0].astype(np.float32) - shift, 0, 255).astype(np.uint8)
        arr[:, :, 1] = np.clip(arr[:, :, 1].astype(np.float32) + shift * 0.33, 0, 255).astype(np.uint8)

    # 7. Invert / Negative
    if invert_val > 0.5:
        arr[:, :, :3] = 255 - arr[:, :, :3]

    return arr.tobytes()


def apply_adjustments_inplace(buf: bytearray, width: int, height: int,
                              b: float, c: float, g: float, s: float,
                              hue_val: float, temp_val: float,
                              exposure_mult: float, invert_val: float,
                              sharpen_val: float, blur_val: float) -> None:
    """Apply adjustments to an RGBA bytearray in-place (Python fallback)."""
    out = apply_adjustments(
        bytes(buf), width, height, b, c, g, s, hue_val, temp_val,
        exposure_mult, invert_val, sharpen_val, blur_val,
    )
    buf[:] = out


# >>> rust-anything: adjustments-rs is on. `rust-anything disable ./rust/adjustments-rs` removes this block.
def _rust_anything_adjustments_rs():
    import importlib, os, sys
    mode = os.environ.get("RUST_ANYTHING_MODE")
    if mode == "old" or os.environ.get("RUST_ANYTHING_UNIT_ADJUSTMENTS") == "original":
        return
    at = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "./rust/adjustments-rs/python"))
    sys.path.insert(0, at)
    try:
        native = importlib.import_module("adjustments_rs")
    except ImportError:
        if mode == "new":
            raise
        return
    finally:
        sys.path.remove(at)
    updates = {}
    for name in ["apply_adjustments", "apply_adjustments_inplace"]:
        fn = getattr(native, name, None)
        if fn is not None:
            updates[name] = fn
    globals().update(updates)


_rust_anything_adjustments_rs()
del _rust_anything_adjustments_rs
# <<< rust-anything: adjustments-rs
