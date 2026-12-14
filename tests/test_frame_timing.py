import pytest

from frame_test import summary
from switch_test import metrics


def test_occlusion_reports_resume_without_counting_hidden_time_as_a_stall():
    frames = [100, 117, 134, 2023, 2040, 2057]
    result = metrics(frames, [(100,True), (150,False), (2000,True)], 2070)
    assert result["return_ms"] == [23]
    assert result["max_ms"] == 17
    assert result["visible_s"] == .12
    assert result["over_100ms"] == 0


def test_switch_test_retains_visible_stalls_and_failed_resumes():
    result = metrics([100, 117, 1081], [(100,True), (1100,False), (1500,True)], 2500)
    assert result["return_ms"] == [1000]
    assert result["over_100ms"] == 1
    assert result["max_ms"] == 964
    assert metrics([], [(0,False)], 9000)["fps"] is None


def test_frame_timing_detects_one_long_stall_at_high_median_rate():
    stamps = [i*16 for i in range(100)]
    result = summary(stamps + [stamps[-1]+1200])
    assert result['frames'] == 101
    assert result['fps'] == round(1000*100/(99*16+1200), 2)
    assert result['p95_ms'] == result['p99_ms'] == 16
    assert result['max_ms'] == 1200
    assert result['low1_fps'] == .83
    assert result['over_25ms'] == result['over_100ms'] == 1


@pytest.mark.parametrize('stamps', [[], [10, 20], [1, 5, 3], [10, 10, 10]])
def test_reject_invalid_measurements(stamps):
    with pytest.raises(ValueError):
        summary(stamps)


def test_composited_scene_ignores_colored_hud_over_blank_view():
    from PySide6.QtGui import QImage
    from scene_check import scene_colors

    image = QImage(240, 160, QImage.Format.Format_RGB32)
    image.fill(0xff282828)
    for i in range(100):
        image.setPixel(i, 5, 0xff00ff00 + i)
    assert scene_colors(image) == 1
    assert scene_colors(QImage()) == 0
    for y in range(40, 120):
        for x in range(60, 180):
            image.setPixel(x, y, 0xff000000 + 256*x + y)
    assert scene_colors(image) > 100


def test_motion_check_compares_pixels_across_layout_changes():
    from PySide6.QtGui import QImage
    from scene_check import MotionCheck

    image = QImage(48, 32, QImage.Format.Format_RGB32)
    image.fill(0xff001122)
    for x in range(12, 36):
        image.setPixel(x, 10, 0xff003300 + x)
    motion = MotionCheck()
    colors = motion.observe(image, 0)
    assert colors > 4
    # A moving scene can have exactly the same number of colors.
    image.setPixel(12, 10, 0xffaabbcc)
    assert motion.observe(image, 1) == colors
    assert motion.longest_ms == 0
    motion.observe(image.scaled(96, 64), 2)
    image.setPixel(1, 1, 0xffffffff)  # A changing HUD cannot prove motion.
    motion.observe(image, 3)
    assert motion.longest_ms == 2000
