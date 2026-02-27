"""
OCR Engine for extracting text from invoice images.
Uses Tesseract OCR with image preprocessing for better accuracy.
"""

import os
from pathlib import Path

from PIL import Image, ImageFilter, ImageEnhance

try:
    import pytesseract
except ImportError:
    pytesseract = None

try:
    import cv2
    import numpy as np
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

from config import SUPPORTED_IMAGE_FORMATS


def preprocess_image_pil(image: Image.Image) -> Image.Image:
    """
    Preprocess invoice image using Pillow for better OCR results.
    Steps: Convert to grayscale → Enhance contrast → Sharpen → Denoise.
    """
    # Convert to grayscale
    img = image.convert("L")

    # Enhance contrast
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(2.0)

    # Enhance sharpness
    enhancer = ImageEnhance.Sharpness(img)
    img = enhancer.enhance(2.0)

    # Apply slight blur to reduce noise, then sharpen
    img = img.filter(ImageFilter.MedianFilter(size=3))
    img = img.filter(ImageFilter.SHARPEN)

    return img


def preprocess_image_cv2(image_path: str) -> Image.Image:
    """
    Advanced preprocessing using OpenCV for noisy/low-quality images.
    """
    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)

    # Apply adaptive thresholding
    img = cv2.adaptiveThreshold(
        img, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 11, 2
    )

    # Denoise
    img = cv2.fastNlMeansDenoising(img, None, 10, 7, 21)

    # Convert back to PIL Image
    return Image.fromarray(img)


def extract_text(image_path: str) -> str:
    """
    Extract text from an invoice image using Tesseract OCR.

    Args:
        image_path: Path to the invoice image file.

    Returns:
        Extracted raw text string from the image.

    Raises:
        FileNotFoundError: If the image file doesn't exist.
        ValueError: If the file format is not supported.
        RuntimeError: If Tesseract is not installed.
    """
    path = Path(image_path)

    if not path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    if path.suffix.lower() not in SUPPORTED_IMAGE_FORMATS:
        raise ValueError(
            f"Unsupported image format: {path.suffix}. "
            f"Supported: {', '.join(SUPPORTED_IMAGE_FORMATS)}"
        )

    if pytesseract is None:
        raise RuntimeError(
            "pytesseract is not installed. Install it with: pip install pytesseract"
        )

    # Try OpenCV preprocessing first (better for noisy images)
    if HAS_CV2:
        try:
            processed_img = preprocess_image_cv2(image_path)
        except Exception:
            # Fallback to PIL preprocessing
            img = Image.open(image_path)
            processed_img = preprocess_image_pil(img)
    else:
        img = Image.open(image_path)
        processed_img = preprocess_image_pil(img)

    # Configure Tesseract for invoice-like content
    custom_config = r"--oem 3 --psm 6 -l eng"

    try:
        text = pytesseract.image_to_string(processed_img, config=custom_config)
    except Exception as e:
        raise RuntimeError(
            f"Tesseract OCR failed. Make sure Tesseract is installed: {e}"
        )

    return text.strip()


def extract_text_from_folder(folder_path: str) -> dict[str, str]:
    """
    Extract text from all invoice images in a folder.

    Args:
        folder_path: Path to folder containing invoice images.

    Returns:
        Dictionary mapping filename → extracted text.
    """
    folder = Path(folder_path)
    if not folder.is_dir():
        raise NotADirectoryError(f"Not a directory: {folder_path}")

    results = {}
    for file_path in sorted(folder.iterdir()):
        if file_path.suffix.lower() in SUPPORTED_IMAGE_FORMATS:
            try:
                text = extract_text(str(file_path))
                results[file_path.name] = text
            except Exception as e:
                results[file_path.name] = f"ERROR: {str(e)}"

    return results
