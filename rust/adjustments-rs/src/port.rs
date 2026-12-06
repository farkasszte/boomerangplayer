//! The Rust port of `adjustments.py`.
//!
//! Replace each `unimplemented!` with the port of the source function. Return `Err` where
//! the source throws or raises: the caller gets an error there too. After changing a
//! signature, run `rust-anything refresh` to regenerate the bindings. `rust-anything diff` checks
//! behavior against what the source recorded.

#![forbid(unsafe_code)]

use rayon::prelude::*;

/// Port of `apply_adjustments` (`adjustments.py:21`).
#[allow(clippy::too_many_arguments)]
pub fn apply_adjustments(
    buf: Vec<u8>,
    width: i64,
    height: i64,
    b: f64,
    c: f64,
    g: f64,
    s: f64,
    hue_val: f64,
    temp_val: f64,
    exposure_mult: f64,
    invert_val: f64,
    sharpen_val: f64,
    blur_val: f64,
) -> Result<Vec<u8>, String> {
    let (w, h) = shape(width, height, buf.len())?;
    let mut data = buf;
    // One row of RGBA pixels; every step below works per pixel, so the rows split across threads.
    let stride = w * 4;

    if blur_val > 0.0 || sharpen_val > 0.0 {
        data = blur_and_sharpen(&data, w, h, blur_val, sharpen_val);
    }
    if exposure_mult != 1.0 {
        let em = exposure_mult as f32;
        data.par_chunks_mut(stride).for_each(|row| {
            for px in row.as_chunks_mut::<4>().0 {
                for ch in px.iter_mut().take(3) {
                    *ch = clamp_u8(*ch as f32 * em);
                }
            }
        });
    }
    if b != 0.0 || c != 1.0 || g != 1.0 {
        let lut = build_lut(b, c, g);
        data.par_chunks_mut(stride).for_each(|row| {
            for px in row.as_chunks_mut::<4>().0 {
                for ch in px.iter_mut().take(3) {
                    *ch = lut[*ch as usize];
                }
            }
        });
    }
    if s != 1.0 {
        let sf = s as f32;
        data.par_chunks_mut(stride).for_each(|row| {
            for px in row.as_chunks_mut::<4>().0 {
                let blue = px[0] as f32;
                let green = px[1] as f32;
                let red = px[2] as f32;
                let gray = 0.299f32 * red + 0.587f32 * green + 0.114f32 * blue;
                px[0] = clamp_u8(gray + sf * (blue - gray));
                px[1] = clamp_u8(gray + sf * (green - gray));
                px[2] = clamp_u8(gray + sf * (red - gray));
            }
        });
    }
    if hue_val != 0.0 {
        let rad = hue_val * std::f64::consts::PI / 180.0;
        let cos_a = rad.cos();
        let sin_a = rad.sin();
        let one_minus_cos = 1.0 - cos_a;
        data.par_chunks_mut(stride).for_each(|row| {
            for px in row.as_chunks_mut::<4>().0 {
                let blue = px[0] as f32;
                let green = px[1] as f32;
                let red = px[2] as f32;
                // The cross and dot terms are float32 in the original; numpy promotes them to
                // float64 when they meet cos/sin (numpy float64 scalars).
                let cross_b = (0.57735f32 * (red - green)) as f64;
                let cross_g = (0.57735f32 * (blue - red)) as f64;
                let cross_r = (0.57735f32 * (green - blue)) as f64;
                let dot = ((0.333333f32 * (blue + green + red)) as f64) * one_minus_cos;
                px[0] = clamp_u8_64(blue as f64 * cos_a + cross_b * sin_a + dot);
                px[1] = clamp_u8_64(green as f64 * cos_a + cross_g * sin_a + dot);
                px[2] = clamp_u8_64(red as f64 * cos_a + cross_r * sin_a + dot);
            }
        });
    }
    if temp_val != 0.0 {
        let shift = temp_val * 0.15 * 2.55;
        let shift_rb = shift as f32;
        let shift_g = (shift * 0.33) as f32;
        data.par_chunks_mut(stride).for_each(|row| {
            for px in row.as_chunks_mut::<4>().0 {
                px[2] = clamp_u8(px[2] as f32 + shift_rb);
                px[0] = clamp_u8(px[0] as f32 - shift_rb);
                px[1] = clamp_u8(px[1] as f32 + shift_g);
            }
        });
    }
    if invert_val > 0.5 {
        data.par_chunks_mut(stride).for_each(|row| {
            for px in row.as_chunks_mut::<4>().0 {
                for ch in px.iter_mut().take(3) {
                    *ch = 255 - *ch;
                }
            }
        });
    }
    Ok(data)
}

fn bad_shape(width: i64, height: i64, len: usize) -> String {
    format!("ValueError: cannot reshape array of size {len} into shape ({height},{width},4)")
}

/// The source's preconditions (`adjustments.py`): a positive frame and a buffer that matches it.
/// `np.frombuffer(buf).reshape((height, width, 4))` would otherwise raise on the same inputs.
fn shape(width: i64, height: i64, len: usize) -> Result<(usize, usize), String> {
    let fits = (width as u64)
        .checked_mul(height as u64)
        .and_then(|v| v.checked_mul(4))
        == Some(len as u64);
    if width <= 0 || height <= 0 || !fits {
        return Err(bad_shape(width, height, len));
    }
    Ok((width as usize, height as usize))
}

/// Truncating cast, the way `np.clip(x, 0, 255).astype(np.uint8)` does it.
fn clamp_u8(v: f32) -> u8 {
    if v.is_nan() {
        return 0;
    }
    v.clamp(0.0, 255.0) as u8
}

fn clamp_u8_64(v: f64) -> u8 {
    if v.is_nan() {
        return 0;
    }
    v.clamp(0.0, 255.0) as u8
}

/// The 256-entry table `_lut` builds: brightness, contrast, gamma.
fn build_lut(b: f64, c: f64, g: f64) -> [u8; 256] {
    let bf = b as f32;
    let cf = c as f32;
    let mut values = [0f32; 256];
    for (i, slot) in values.iter_mut().enumerate() {
        *slot = i as f32 * cf + bf;
    }
    if g != 1.0 && g > 0.0 {
        let inv_gamma = (1.0 / g) as f32;
        for slot in values.iter_mut() {
            let clipped = slot.clamp(0.0, 255.0);
            *slot = 255.0f32 * (clipped / 255.0f32).powf(inv_gamma);
        }
    }
    let mut lut = [0u8; 256];
    for (i, slot) in values.iter().enumerate() {
        lut[i] = clamp_u8(*slot);
    }
    lut
}

/// Step 1 of the original: a clamped one-pixel cross convolution, then blur and sharpen.
/// `top` is the row below (y+1) and `bottom` the row above (y-1), as in the numpy slices.
fn blur_and_sharpen(data: &[u8], w: usize, h: usize, blur_val: f64, sharpen_val: f64) -> Vec<u8> {
    let blur_k = (blur_val * 0.01) as f32;
    let sharpen_k = (sharpen_val * 0.01) as f32;
    let at = |x: usize, y: usize, ch: usize| -> f32 { data[(y * w + x) * 4 + ch] as f32 };
    let mut out = data.to_vec();

    out.par_chunks_mut(w * 4).enumerate().for_each(|(y, row)| {
        let below = if y + 1 < h { y + 1 } else { h - 1 };
        let above = y.saturating_sub(1);
        for x in 0..w {
            let right = if x + 1 < w { x + 1 } else { w - 1 };
            let left = x.saturating_sub(1);
            for ch in 0..3 {
                let orig = at(x, y, ch);
                let top = at(x, below, ch);
                let bottom = at(x, above, ch);
                let l = at(left, y, ch);
                let r = at(right, y, ch);
                let mut value = orig;
                if blur_val > 0.0 {
                    let blurred = ((((orig * 4.0f32 + top) + bottom) + l) + r) * 0.125f32;
                    value = orig + blur_k * (blurred - orig);
                }
                if sharpen_val > 0.0 {
                    let sharpened = value * 5.0f32 - (((top + bottom) + l) + r);
                    value += sharpen_k * (sharpened - value);
                }
                row[x * 4 + ch] = clamp_u8(value);
            }
        }
    });
    out
}
