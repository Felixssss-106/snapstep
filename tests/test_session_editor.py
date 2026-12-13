"""截图隐私处理测试。"""

from PIL import Image

from snapstep.ui.session_editor import blur_image_region, redact_image_region


def test_blur_image_region_writes_blurred_copy_and_preserves_source(tmp_path):
    source = tmp_path / "source.png"
    destination = tmp_path / "redacted.png"
    image = Image.new("RGB", (64, 64))
    pixels = image.load()
    for y in range(64):
        for x in range(64):
            pixels[x, y] = (0, 0, 0) if (x + y) % 2 else (255, 255, 255)
    image.save(source)

    blur_image_region(source, destination, (0, 0, 64, 64))

    with Image.open(source) as original, Image.open(destination) as redacted:
        assert original.getpixel((32, 32)) in ((0, 0, 0), (255, 255, 255))
        assert redacted.getpixel((32, 32)) not in ((0, 0, 0), (255, 255, 255))


def test_solid_redaction_covers_selection(tmp_path):
    source = tmp_path / "source.png"
    destination = tmp_path / "redacted.png"
    Image.new("RGB", (80, 60), (255, 255, 255)).save(source)

    redact_image_region(source, destination, (10, 10, 50, 35), mode="solid")

    with Image.open(destination) as image:
        assert image.getpixel((30, 20)) == (36, 38, 44)
        assert image.getpixel((5, 5)) == (255, 255, 255)
