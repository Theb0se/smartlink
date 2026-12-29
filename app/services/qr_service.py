import io

import qrcode
from qrcode.constants import ERROR_CORRECT_M


class QRGenerationError(RuntimeError):
    """Raised when local QR code generation fails."""


def generate_qr_png(target_url: str, box_size: int = 10, border: int = 3) -> io.BytesIO:
    """Generate a PNG QR code image in memory for the given URL."""
    if not target_url or not target_url.strip():
        raise QRGenerationError("Cannot generate a QR code for an empty URL.")

    try:
        qr = qrcode.QRCode(
            version=None,
            error_correction=ERROR_CORRECT_M,
            box_size=box_size,
            border=border,
        )
        qr.add_data(target_url.strip())
        qr.make(fit=True)

        img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        return buffer
    except Exception as exc:
        raise QRGenerationError(f"QR code generation failed: {exc}") from exc
