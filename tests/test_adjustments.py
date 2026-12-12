import numpy as np
import pytest

from adjustments import apply_adjustments


def frame(w, h, seed=0):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 4), dtype=np.uint8)


def call(arr, **kw):
    p = dict(b=0.0, c=1.0, g=1.0, s=1.0, hue_val=0.0, temp_val=0.0,
             exposure_mult=1.0, invert_val=0.0, sharpen_val=0.0, blur_val=0.0)
    p.update(kw)
    h, w = arr.shape[:2]
    out = apply_adjustments(arr.tobytes(), w, h, p['b'], p['c'], p['g'], p['s'],
                            p['hue_val'], p['temp_val'], p['exposure_mult'],
                            p['invert_val'], p['sharpen_val'], p['blur_val'])
    return np.frombuffer(out, dtype=np.uint8).reshape(arr.shape)


def test_no_adjustment_is_identity():
    arr = frame(16, 9, 1)
    assert np.array_equal(call(arr), arr)


def test_invert_flips_colour_and_keeps_alpha():
    arr = frame(16, 9, 2)
    out = call(arr, invert_val=1.0)
    assert np.array_equal(out[:, :, :3], 255 - arr[:, :, :3])
    assert np.array_equal(out[:, :, 3], arr[:, :, 3])


def test_brightness_raises_values():
    arr = frame(16, 9, 3)
    out = call(arr, b=40.0)
    assert out[:, :, :3].mean() > arr[:, :, :3].mean()


def test_contrast_and_gamma():
    arr = frame(16, 9, 4)
    out = call(arr, c=1.4, g=1.2)
    assert out[:, :, :3].dtype == np.uint8
    assert not np.array_equal(out[:, :, :3], arr[:, :, :3])


def test_saturation_hue_temperature():
    arr = frame(32, 18, 5)
    out = call(arr, s=0.3, hue_val=45.0, temp_val=-20.0)
    assert not np.array_equal(out[:, :, :3], arr[:, :, :3])
    assert np.array_equal(out[:, :, 3], arr[:, :, 3])


def test_exposure_scales():
    arr = frame(32, 18, 6)
    out = call(arr, exposure_mult=1.5)
    assert out[:, :, :3].mean() > arr[:, :, :3].mean()


def test_blur_and_sharpen_keep_alpha():
    arr = frame(40, 23, 7)
    out = call(arr, blur_val=30.0, sharpen_val=30.0)
    assert np.array_equal(out[:, :, 3], arr[:, :, 3])


def test_everything_at_once_odd_size():
    arr = frame(37, 21, 8)
    out = call(arr, b=12.0, c=1.15, g=1.05, s=1.3, hue_val=12.0, temp_val=8.0,
               exposure_mult=1.1, invert_val=0.0, sharpen_val=25.0, blur_val=15.0)
    assert out.shape == arr.shape
    assert out.dtype == np.uint8


def test_gamma_zero_is_no_gamma_correction():
    arr = frame(24, 14, 9)
    assert np.array_equal(call(arr, b=20.0, g=0.0), call(arr, b=20.0))
    assert np.array_equal(call(arr, c=1.3, g=-2.0), call(arr, c=1.3))


def test_rejects_a_buffer_that_does_not_fit_the_frame():
    with pytest.raises(ValueError):
        apply_adjustments(bytes(12), 2, 2, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0)


def test_rejects_an_empty_frame():
    with pytest.raises(ValueError):
        apply_adjustments(b'', 0, 0, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0)


def test_apply_software_adjustments_inplace():
    from utils import apply_software_adjustments
    arr = frame(20, 12, 10)
    orig_alpha = arr[:, :, 3].copy()
    apply_software_adjustments(arr, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0)
    assert np.array_equal(arr[:, :, 3], orig_alpha)
