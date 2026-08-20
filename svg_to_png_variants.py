#!/usr/bin/env python3
# Usage: python3 svg_to_png_variants.py chemin/vers/icone.svg
# Usage: python3 svg_to_png_variants.py chemin/vers/icone.svg --output-dir Resources/Images/Buttons
"""Generate light, dark, 1x, and 2x PNG variants from one SVG on macOS."""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


DARK_MEDIA_START = re.compile(
    r"@media\s*\(\s*prefers-color-scheme\s*:\s*dark\s*\)\s*\{",
    re.IGNORECASE,
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate PNG light/dark and 1x/2x variants from an SVG."
    )
    parser.add_argument("svg", type=Path, help="Source SVG file")
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Directory for generated PNGs (defaults to the SVG directory)",
    )
    return parser.parse_args()


def require_sips() -> str:
    executable = shutil.which("sips")
    if executable is None:
        raise RuntimeError("This script requires macOS 'sips' to rasterize SVG files.")
    return executable


def svg_dimensions(sips: str, source: Path) -> tuple[int, int]:
    result = subprocess.run(
        [sips, "-g", "pixelWidth", "-g", "pixelHeight", str(source)],
        check=True,
        capture_output=True,
        text=True,
    )
    dimensions = dict(re.findall(r"(pixelWidth|pixelHeight):\s*([0-9.]+)", result.stdout))
    try:
        return int(float(dimensions["pixelWidth"])), int(float(dimensions["pixelHeight"]))
    except KeyError as error:
        raise RuntimeError(f"Could not determine SVG dimensions for {source}.") from error


def force_dark_css(svg: str) -> str:
    """Makes dark-mode media blocks unconditional for rasterizers that ignore them."""
    result: list[str] = []
    cursor = 0

    while match := DARK_MEDIA_START.search(svg, cursor):
        result.append(svg[cursor : match.start()])
        depth = 1
        index = match.end()
        content_start = index

        while index < len(svg) and depth:
            if svg[index] == "{":
                depth += 1
            elif svg[index] == "}":
                depth -= 1
            index += 1

        if depth:
            raise RuntimeError("Unclosed dark-mode CSS media block in SVG.")

        result.append(svg[content_start : index - 1])
        cursor = index

    result.append(svg[cursor:])
    return "".join(result)


def rasterize(sips: str, source: Path, destination: Path, width: int, height: int) -> None:
    subprocess.run(
        [sips, "-s", "format", "png", "-z", str(height), str(width), str(source), "--out", str(destination)],
        check=True,
    )


def main() -> int:
    arguments = parse_arguments()
    source = arguments.svg.expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".svg":
        raise ValueError(f"Expected an existing SVG file, got: {arguments.svg}")

    sips = require_sips()
    output_dir = (arguments.output_dir or source.parent).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    width, height = svg_dimensions(sips, source)
    base_name = source.stem

    with tempfile.TemporaryDirectory() as temporary_directory:
        dark_source = Path(temporary_directory) / source.name
        dark_source.write_text(force_dark_css(source.read_text(encoding="utf-8")), encoding="utf-8")

        variants = (
            (source, output_dir / f"{base_name}.png", width, height),
            (dark_source, output_dir / f"{base_name}_dark.png", width, height),
            (source, output_dir / f"{base_name}@2x.png", width * 2, height * 2),
            (dark_source, output_dir / f"{base_name}@2x_dark.png", width * 2, height * 2),
        )
        for variant_source, destination, variant_width, variant_height in variants:
            rasterize(sips, variant_source, destination, variant_width, variant_height)
            print(destination)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(1)
