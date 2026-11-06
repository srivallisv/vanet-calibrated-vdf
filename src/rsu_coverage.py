"""RSU placement and coverage calculator for VANET C1+C2 project.

Specification:
- Guide Step 1: 3 RSUs with ids 0, 1, 2. Radio range: 300 m.
- Computes road length coverage in the SUMO coordinate frame.
"""

from pathlib import Path
import json
import sys
import numpy as np

# Add SUMO tools to sys.path to import sumolib
SUMO_HOME = Path("tools/sumo-1.20.0").resolve()
sys.path.append(str(SUMO_HOME / "tools"))
import sumolib


def get_road_sample_points(net_file: Path, sample_interval: float = 5.0):
    """Sample points along all directed edges of the SUMO network."""
    net = sumolib.net.readNet(str(net_file))
    edges = net.getEdges()
    points = []

    for e in edges:
        shape = e.getShape()
        length = e.getLength()
        if length <= 0:
            continue
        num_pts = max(2, int(np.ceil(length / sample_interval)))
        # Sample points along polyline
        for frac in np.linspace(0, 1, num_pts):
            px = shape[0][0] + frac * (shape[-1][0] - shape[0][0])
            py = shape[0][1] + frac * (shape[-1][1] - shape[0][1])
            points.append((px, py, length / num_pts))

    pts_x = np.array([p[0] for p in points])
    pts_y = np.array([p[1] for p in points])
    pts_len = np.array([p[2] for p in points])
    return pts_x, pts_y, pts_len


def calculate_coverage(rsu_positions, pts_x, pts_y, pts_len, radio_range: float = 300.0) -> float:
    """Calculate the percentage of total road length within radio_range of at least one RSU."""
    rsus = np.array(rsu_positions)
    # Distance from each sampled road point to nearest RSU
    min_dist_sq = np.full(pts_x.shape, np.inf)
    for r in rsus:
        d_sq = (pts_x - r[0]) ** 2 + (pts_y - r[1]) ** 2
        min_dist_sq = np.minimum(min_dist_sq, d_sq)

    covered_mask = min_dist_sq <= (radio_range ** 2)
    covered_length = np.sum(pts_len[covered_mask])
    total_length = np.sum(pts_len)
    coverage_pct = (covered_length / total_length) * 100.0
    return coverage_pct, covered_length, total_length


def get_optimal_rsus_for_1250m_grid():
    """Optimal RSU placement on 1250m x 1250m grid maximizing geometric coverage."""
    # Placed near major internal arterial junctions to maximize coverage across quadrants
    return [
        {"id": 0, "x": 500.0, "y": 250.0, "name": "RSU_0"},
        {"id": 1, "x": 250.0, "y": 1000.0, "name": "RSU_1"},
        {"id": 2, "x": 1000.0, "y": 750.0, "name": "RSU_2"},
    ]


def generate_coverage_report(net_file: Path = Path("sim/grid.net.xml"), output_json: Path = Path("sim/rsu_positions.json")):
    """Compute and save RSU coverage report."""
    pts_x, pts_y, pts_len = get_road_sample_points(net_file)
    rsus = get_optimal_rsus_for_1250m_grid()
    rsu_coords = [[r["x"], r["y"]] for r in rsus]

    cov_pct, cov_len, tot_len = calculate_coverage(rsu_coords, pts_x, pts_y, pts_len, radio_range=300.0)

    report = {
        "network_file": str(net_file),
        "radio_range_m": 300.0,
        "total_road_length_m": float(tot_len),
        "covered_road_length_m": float(cov_len),
        "coverage_percentage": float(cov_pct),
        "rsus": rsus,
    }

    output_json.parent.mkdir(parents=True, exist_ok=True)
    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    return report


if __name__ == "__main__":
    rep = generate_coverage_report()
    print(f"Total Road Length: {rep['total_road_length_m']:.1f} m")
    print(f"Covered Road Length: {rep['covered_road_length_m']:.1f} m")
    print(f"RSU Coverage: {rep['coverage_percentage']:.2f}%")
    for r in rep["rsus"]:
        print(f"  RSU {r['id']}: ({r['x']}, {r['y']}) in SUMO frame")

