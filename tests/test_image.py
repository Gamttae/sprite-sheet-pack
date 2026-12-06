import pytest

from sprite_sheet_pack.image import Image

RED = (255, 0, 0, 255)
GREEN = (0, 255, 0, 255)
CLEAR = (0, 0, 0, 0)


def test_blank_image_is_transparent():
    image = Image.blank(3, 2)
    assert len(image.data) == 3 * 2 * 4
    assert image.pixel(2, 1) == CLEAR


def test_blank_image_with_color():
    image = Image.blank(2, 2, RED)
    assert image.pixel(0, 0) == RED


def test_set_and_get_pixel():
    image = Image.blank(2, 2)
    image.set_pixel(1, 0, 10, 20, 30, 40)
    assert image.pixel(1, 0) == (10, 20, 30, 40)
    assert image.pixel(0, 0) == CLEAR


def test_out_of_bounds_pixel_raises():
    image = Image.blank(2, 2)
    with pytest.raises(IndexError):
        image.pixel(2, 0)
    with pytest.raises(IndexError):
        image.set_pixel(-1, 0, 0, 0, 0, 0)


def test_crop_returns_region():
    image = Image.from_rgba(3, 2, [[RED, GREEN, RED], [GREEN, RED, GREEN]])
    cropped = image.crop(1, 0, 3, 2)
    assert (cropped.width, cropped.height) == (2, 2)
    assert cropped.pixel(0, 0) == GREEN
    assert cropped.pixel(1, 1) == GREEN


def test_crop_rejects_bad_box():
    image = Image.blank(3, 3)
    with pytest.raises(ValueError):
        image.crop(0, 0, 4, 2)
    with pytest.raises(ValueError):
        image.crop(2, 2, 2, 3)


def test_paste_copies_pixels():
    canvas = Image.blank(4, 4)
    stamp = Image.blank(2, 2, GREEN)
    canvas.paste(stamp, 1, 2)
    assert canvas.pixel(1, 2) == GREEN
    assert canvas.pixel(2, 3) == GREEN
    assert canvas.pixel(0, 0) == CLEAR


def test_paste_clips_at_edges():
    canvas = Image.blank(3, 3)
    stamp = Image.blank(2, 2, RED)
    canvas.paste(stamp, 2, 2)
    assert canvas.pixel(2, 2) == RED
    assert canvas.pixel(0, 0) == CLEAR


def test_alpha_bbox():
    image = Image.blank(5, 4)
    image.set_pixel(1, 1, 9, 9, 9, 255)
    image.set_pixel(3, 2, 8, 8, 8, 255)
    assert image.alpha_bbox() == (1, 1, 4, 3)


def test_alpha_bbox_of_empty_image_is_none():
    assert Image.blank(3, 3).alpha_bbox() is None


def test_alpha_bbox_threshold_ignores_faint_pixels():
    image = Image.blank(3, 3)
    image.set_pixel(0, 0, 0, 0, 0, 5)
    image.set_pixel(2, 2, 0, 0, 0, 200)
    assert image.alpha_bbox(threshold=10) == (2, 2, 3, 3)


def test_invalid_image_buffer_length():
    with pytest.raises(ValueError):
        Image(2, 2, bytearray(3))
