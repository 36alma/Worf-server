import datetime
import io
import warnings
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from typing import Any, Callable, TypeVar
from uuid import UUID

from PIL import Image, ImageOps, UnidentifiedImageError

from core.errorhandel import FileFormatError
from services.files.main import ObjectStorageClient

T = TypeVar("T")

# SECURITY: decompression-bomb védelem - kis fájlméret, irdatlan felbontás
# elleni limit. Ne csak Pillow beépített (2x-es küszöbű) védelmére hagyatkozz,
# lásd validate_image() explicit ellenőrzését.
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}
IMAGE_MIME_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}

THUMBNAIL_SIZE = (300, 300)
PREVIEW_MAX_WIDTH = 1600
DERIVATIVE_QUALITY = 80
PROCESSING_TIMEOUT_SECONDS = 15.0

# Sikertelen (vagy félbemaradt) generálás után ennyit várunk a következő próbáig;
# az n. elem az n. sikertelen próbálkozás utáni szünet.
THUMBNAIL_RETRY_DELAYS = (
    datetime.timedelta(minutes=10),
    datetime.timedelta(hours=1),
    datetime.timedelta(hours=6),
    datetime.timedelta(hours=24),
)
THUMBNAIL_MAX_ATTEMPTS = len(THUMBNAIL_RETRY_DELAYS) + 1
THUMBNAIL_RETRY_BATCH_SIZE = 20


class ImageProcessingService:
    """Kép-validáció, EXIF-tisztítás és thumbnail/preview generálás.

    A validáció Pillow-alapú (img.verify() + formátum-whitelist), nem a
    kliens Content-Type-jára vagy a fájlkiterjesztésre támaszkodik.
    """

    def validate_image(self, data: bytes) -> tuple[str, int, int]:
        """Ellenőrzi, hogy `data` valóban egy engedélyezett formátumú, ép kép-e.

        Visszaadja: (format, width, height). FileFormatError-t dob, ha nem
        kép, sérült, vagy túllépi a MAX_IMAGE_PIXELS limitet.
        """
        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

        try:
            with Image.open(io.BytesIO(data)) as probe:
                probe.verify()
        except Image.DecompressionBombError as exc:
            raise FileFormatError(
                message="Image exceeds max pixel limit.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                client_code=422,
                client_message="Image resolution too large.",
            )
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise FileFormatError(
                message="Invalid image content.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                client_code=422,
                client_message="Uploaded file is not a valid image.",
            )

        # verify() után az Image objektum nem használható tovább (Pillow-ajánlás
        # szerint) - a formátum/méret kiolvasásához újra kell nyitni.
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as img:
                    fmt = img.format
                    width, height = img.size
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise FileFormatError(
                message="Invalid image content on re-open.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                client_code=422,
                client_message="Uploaded file is not a valid image.",
            )

        if fmt not in ALLOWED_IMAGE_FORMATS:
            raise FileFormatError(
                message="Unsupported image format.",
                extra={"format": str(fmt)},
                client_code=422,
                client_message="Unsupported image format.",
            )

        if width * height > MAX_IMAGE_PIXELS:
            raise FileFormatError(
                message="Image resolution exceeds pixel limit.",
                extra={"width": width, "height": height},
                client_code=422,
                client_message="Image resolution too large.",
            )

        return fmt, width, height

    @staticmethod
    def _strip_exif(img: "Image.Image") -> "Image.Image":
        """Alkalmazza az EXIF orientációt (exif_transpose), majd eldob minden
        maradék EXIF-et (GPS, eszközadatok stb.) - csak a pixel-adat marad."""
        transposed = ImageOps.exif_transpose(img) or img
        transposed.load()
        return Image.frombytes(transposed.mode, transposed.size, transposed.tobytes())

    def generate_derivatives(self, data: bytes) -> tuple[bytes, bytes]:
        """Legenerálja a thumbnail (~300x300) és preview (~1600px széles)
        WebP verziót, EXIF nélkül. Visszaadja: (thumbnail_bytes, preview_bytes)."""
        with Image.open(io.BytesIO(data)) as original:
            clean = self._strip_exif(original).convert("RGBA")

            thumb = clean.copy()
            thumb.thumbnail(THUMBNAIL_SIZE, Image.Resampling.LANCZOS)
            thumb_buf = io.BytesIO()
            thumb.save(thumb_buf, format="WEBP", quality=DERIVATIVE_QUALITY)

            preview = clean
            if preview.width > PREVIEW_MAX_WIDTH:
                ratio = PREVIEW_MAX_WIDTH / preview.width
                preview = preview.resize(  # pyright: ignore[reportUnknownMemberType]
                    (PREVIEW_MAX_WIDTH, max(1, round(preview.height * ratio))),
                    Image.Resampling.LANCZOS,
                )
            preview_buf = io.BytesIO()
            preview.save(preview_buf, format="WEBP", quality=DERIVATIVE_QUALITY)

        return thumb_buf.getvalue(), preview_buf.getvalue()

    @staticmethod
    def derived_object_key(file_id: UUID, kind: str) -> str:
        return f"derived/{file_id}_{kind}.webp"

    def process_upload(
        self,
        storage: ObjectStorageClient,
        object_key: str,
        file_id: UUID,
    ) -> dict[str, Any]:
        """Letölti az eredeti objektumot, legenerálja és feltölti a derivált
        (thumbnail/preview) verziókat. A hívó felelőssége a timeout-védelem
        (lásd run_with_timeout)."""
        data = storage.download_bytes(object_key)
        # SECURITY: a tárolt objektum a feltöltéskori ellenőrzés óta kicserélődhetett
        # (még érvényes presigned URL, későbbi újrapróbálás) - dekódolás előtt újra ellenőrizzük
        self.validate_image(data)
        thumb_bytes, preview_bytes = self.generate_derivatives(data)

        thumb_key = self.derived_object_key(file_id, "thumb")
        preview_key = self.derived_object_key(file_id, "preview")

        storage.upload_bytes(thumb_key, thumb_bytes, content_type="image/webp")
        storage.upload_bytes(preview_key, preview_bytes, content_type="image/webp")

        return {"thumbnail_path": thumb_key, "preview_path": preview_key}


def run_with_timeout(
    fn: Callable[..., T], *args: Any, timeout: float = PROCESSING_TIMEOUT_SECONDS, **kwargs: Any
) -> T:
    """Timeout-tal futtatja fn-t egy külön szálon, hogy egy hibás/rosszindulatú
    fájl ne tudja megakasztani a hívó (worker) szálat.

    Megjegyzés: Python szálat nem lehet erőszakkal megszakítani - timeout esetén
    a háttérszál még lefuthat, de a hívó a timeout leteltével visszakapja az
    irányítást és TimeoutError-t kap.
    """
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        future = pool.submit(fn, *args, **kwargs)
        try:
            return future.result(timeout=timeout)
        except FutureTimeoutError:
            raise TimeoutError(f"Image processing exceeded {timeout}s timeout.")
    finally:
        pool.shutdown(wait=False)
