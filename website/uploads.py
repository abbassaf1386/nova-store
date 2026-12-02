"""Safe handling of user-uploaded images (product photos and profile pictures).

Rules, in plain words:

* only JPEG, PNG and WebP — no SVG (it can carry scripts), no GIF/BMP/TIFF surprises;
* the *content* must decode as an image of the format the extension claims (a ``.jpg`` that is really HTML is refused);
* at most 5 MB and 6000 x 6000 pixels, so a small file cannot unpack into a huge bitmap;
* the stored name is random: the visitor's file name is never used on disk, so it cannot overwrite a file or
  smuggle a path / double extension.
"""
import os
import uuid

from django.core.exceptions import ValidationError
from PIL import Image

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_IMAGE_SIDE = 6000
ALLOWED_FORMATS = {'JPEG': {'.jpg', '.jpeg'}, 'PNG': {'.png'}, 'WEBP': {'.webp'}}
EXTENSION_FOR_FORMAT = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp'}


def validate_image_upload(upload):
    """Django validator for ``ImageField``; safe to call on already-saved files (it then does nothing)."""
    # Check _committed first: touching ``seek`` on a stored/default FieldFile would open the file from disk.
    if getattr(upload, '_committed', False) or not hasattr(upload, 'seek'):
        return
    if upload.size > MAX_UPLOAD_BYTES:
        raise ValidationError('حجم تصویر باید حداکثر ۵ مگابایت باشد.', code='too_large')
    extension = os.path.splitext(upload.name or '')[1].lower()
    try:
        upload.seek(0)
        with Image.open(upload) as image:
            image_format = image.format
            width, height = image.size
            if image_format not in ALLOWED_FORMATS or extension not in ALLOWED_FORMATS[image_format]:
                raise ValidationError('فقط تصویر JPG، PNG یا WebP مجاز است.', code='bad_format')
            if not width or not height or width > MAX_IMAGE_SIDE or height > MAX_IMAGE_SIDE:
                raise ValidationError('ابعاد تصویر بیش از حد مجاز است.', code='too_big_dimensions')
            image.verify()  # reads the whole file structure: truncated / crafted files fail here
    except ValidationError:
        raise
    except Exception as exc:  # noqa: BLE001 - untrusted bytes can make a decoder fail in many ways; all mean "refuse"
        raise ValidationError('فایل انتخاب‌شده تصویر معتبر نیست.', code='not_an_image') from exc
    finally:
        upload.seek(0)


def _random_name(filename):
    extension = os.path.splitext(filename or '')[1].lower()
    extension = extension if extension in {'.jpg', '.jpeg', '.png', '.webp'} else '.jpg'
    return f'{uuid.uuid4().hex}{extension}'


def product_image_path(instance, filename):
    return f'images/{_random_name(filename)}'


def profile_image_path(instance, filename):
    return f'profile_pics/{_random_name(filename)}'
