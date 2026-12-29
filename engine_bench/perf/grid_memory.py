"""单进程长页 RGB 网格统计。比较版本时请对每个版本分别启动新进程。"""
import statistics
import sys
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.pixel_calibrator import GRID_X, GRID_Y, _grid_stats_np  # noqa: E402


def main():
    image = Image.effect_noise((1440, 9000), 32).convert("RGB")
    cw, ch = image.width // GRID_X, image.height // GRID_Y
    elapsed = []
    for _ in range(7):
        start = time.perf_counter()
        cells = _grid_stats_np(image, cw, ch)
        elapsed.append((time.perf_counter() - start) * 1000)
        assert len(cells) == GRID_Y and all(len(row) == GRID_X for row in cells)
    print(f"grid median (7 runs) = {statistics.median(elapsed):.2f} ms")
    if sys.platform in ("linux", "darwin"):
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(f"process peak RSS = {peak / (1048576 if sys.platform == 'darwin' else 1024):.1f} MiB")


if __name__ == "__main__":
    main()
