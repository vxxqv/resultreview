"""Regenerate the tiny, fully synthetic classifier fixtures."""

import csv
import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent / "classifier"


def plot(values: list[tuple[str, int, int]]) -> bytes:
    image = Image.new("RGB", (1040, 324), "#f6f8fa")
    draw = ImageDraw.Draw(image)
    heading = ImageFont.load_default(size=29)
    labels = ImageFont.load_default(size=24)
    numbers = ImageFont.load_default(size=20)
    draw.text((38, 27), "Recall by class", font=heading, fill="#132735")
    left, right = 180, 911
    for index, percent in enumerate((0, 25, 50, 75, 100)):
        x = left + (right - left) * index // 4
        draw.line((x, 88, x, 250), fill="#d4dde2", width=2)
        draw.text((x, 270), f"{percent}%", font=numbers, fill="#425762", anchor="mt")
    for index, (name, correct, total) in enumerate(values):
        y = 110 + index * 79
        end = left + round((right - left) * correct / total)
        draw.text((38, y + 23), name.capitalize(), font=labels, fill="#132735", anchor="lm")
        draw.rounded_rectangle((left, y, end, y + 47), radius=8, fill="#246666")
        draw.text((end + 12, y + 23), f"{correct / total:.1%}", font=numbers, fill="#132735", anchor="lm")
    stream = io.BytesIO()
    image.save(stream, "PNG", optimize=True)
    return stream.getvalue()


def create_bundle(
    name: str, digit: str, values: list[tuple[str, int, int]], *,
    dataset: str = "synthetic-classifier-1000-v1", reverse_rows: bool = False,
) -> None:
    destination = ROOT / name
    destination.mkdir(parents=True, exist_ok=True)
    csv_output = io.StringIO(newline="")
    writer = csv.writer(csv_output, lineterminator="\n")
    writer.writerow(("class", "correct", "cases", "recall"))
    rows = reversed(values) if reverse_rows else values
    for group, correct, count in rows:
        writer.writerow((group, correct, count, f"{correct / count:.6f}"))
    correct = sum(item[1] for item in values)
    count = sum(item[2] for item in values)
    metrics = {"accuracy": correct / count, "correct": correct, "cases": count}
    payloads = {
        "metrics.json": (json.dumps(metrics, indent=2) + "\n").encode("utf-8"),
        "cohorts.csv": csv_output.getvalue().encode("utf-8"),
        "recall.png": plot(values),
    }
    manifest = {
        "version": 1,
        "run_id": f"classifier-{name}",
        "commit": digit * 40,
        "workflow": "classifier-quality",
        "dataset": dataset,
        "evaluation": "classifier-quality-v1",
        "artifacts": {file: hashlib.sha256(data).hexdigest() for file, data in payloads.items()},
    }
    for file, data in payloads.items():
        (destination / file).write_bytes(data)
    (destination / "run.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))


def main() -> None:
    baseline = [("common", 856, 900), ("rare", 74, 100)]
    create_bundle("baseline", "a", baseline)
    create_bundle("candidate", "b", [("common", 871, 900), ("rare", 61, 100)])
    create_bundle("reordered", "c", baseline, reverse_rows=True)
    create_bundle("different-data", "d", baseline, dataset="synthetic-classifier-alternate-v1")


if __name__ == "__main__":
    main()
