from workers.export_worker import build_encode_args, build_atempo_filters, build_loop_ffmpeg_cmd


def test_build_encode_args_variants():
    assert build_encode_args("GIF", "libx264", 80) == []
    h264 = build_encode_args("MP4", "libx264", 100)
    assert h264[:4] == ["-c:v", "libx264", "-crf", "10"]
    h265 = build_encode_args("MKV", "libx265", 50)
    assert h265[:4] == ["-c:v", "libx265", "-crf", "30"]
    nv = build_encode_args("MP4", "av1_nvenc", 75)
    assert nv[:4] == ["-c:v", "av1_nvenc", "-rc", "vbr"]


def test_build_atempo_filters_extremes():
    assert build_atempo_filters(4.0) == ["atempo=2.0", "atempo=2.000"]
    assert build_atempo_filters(0.25) == ["atempo=0.5", "atempo=0.500"]
    assert build_atempo_filters(1.5) == ["atempo=1.500"]


def test_build_loop_ffmpeg_cmd_lossless_and_gif():
    lossless = build_loop_ffmpeg_cmd(
        ffmpeg_path="ffmpeg",
        input_file="in.mp4",
        output_file="out.mp4",
        start_sec=1.5,
        duration_sec=2.0,
        is_lossless=True,
        fmt_text="MP4",
        codec_lib="libx264",
        quality_val=80,
        vf_filters=[],
        apply_speed=False,
        speed_mult=1.0,
        mute_audio=False,
    )
    assert "-c:v" in lossless and "copy" in lossless
    assert "-c:a" in lossless
    assert lossless[-1] == "out.mp4"

    gif = build_loop_ffmpeg_cmd(
        ffmpeg_path="ffmpeg",
        input_file="in.mp4",
        output_file="out.gif",
        start_sec=0.0,
        duration_sec=None,
        is_lossless=False,
        fmt_text="GIF",
        codec_lib="libx264",
        quality_val=80,
        vf_filters=["hflip"],
        apply_speed=False,
        speed_mult=1.0,
        mute_audio=False,
    )
    assert "-an" in gif
    assert any("palettegen" in arg for arg in gif)
    assert "-t" not in gif
