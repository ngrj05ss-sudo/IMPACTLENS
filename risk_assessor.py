
import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path


BANNER = """
====================================
          IMPACTLENS
        RISK ASSESSMENT
====================================
"""


def normalize_path(path):
    path = str(path).replace("\\", "/").strip("/")
    if path.startswith("src/"):
        path = path[4:]
    return path.lower()


def read_csv(path):
    if not path.exists():
        raise FileNotFoundError(f"Required report not found: {path}")

    with open(path, "r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def safe_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def safe_int(value, default=0):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def load_impact_data(report_dir):
    rows = read_csv(report_dir / "impact_predictions.csv")

    required = {
        "affected_file",
        "historical_score",
        "structural_score",
        "combined_score",
        "risk_level",
        "shared_commits",
        "structural_relationships",
    }

    if rows and not required.issubset(rows[0].keys()):
        raise ValueError("impact_predictions.csv has an unexpected format.")

    return rows


def load_structural_data(report_dir):
    rows = read_csv(report_dir / "structural_dependencies.csv")

    degree = defaultdict(int)

    for row in rows:
        source = normalize_path(row.get("source_file", ""))
        target = normalize_path(row.get("target_file", ""))

        if source:
            degree[source] += 1

        if target and target != source:
            degree[target] += 1

    return degree


def load_historical_data(report_dir):
    rows = read_csv(report_dir / "cochange_report.csv")

    activity = defaultdict(int)
    coupling = defaultdict(list)

    for row in rows:
        file_a = normalize_path(row.get("file_a", ""))
        file_b = normalize_path(row.get("file_b", ""))

        commits_a = safe_int(row.get("commits_file_a"))
        commits_b = safe_int(row.get("commits_file_b"))
        shared = safe_int(row.get("shared_commits"))
        jaccard = safe_float(row.get("jaccard_similarity"))

        if file_a:
            activity[file_a] = max(activity[file_a], commits_a)

        if file_b:
            activity[file_b] = max(activity[file_b], commits_b)

        # Give more weight to relationships supported by
        # multiple shared commits.
        if file_a and shared > 0:
            coupling[file_a].append((jaccard, shared))

        if file_b and shared > 0:
            coupling[file_b].append((jaccard, shared))

    return activity, coupling


def normalize_log(value, maximum):
    if maximum <= 0 or value <= 0:
        return 0.0

    return min(
        math.log1p(value) / math.log1p(maximum),
        1.0
    )


def classify_risk(score):
    if score >= 0.85:
        return "Critical"
    elif score >= 0.65:
        return "High"
    elif score >= 0.35:
        return "Medium"
    else:
        return "Low"


def build_reasons(row, impact, structural, historical, coupling):
    reasons = []

    if impact >= 0.70:
        reasons.append("Strong predicted impact")
    elif impact >= 0.35:
        reasons.append("Moderate predicted impact")

    if structural >= 0.70:
        reasons.append("High structural dependency exposure")
    elif structural >= 0.35:
        reasons.append("Moderate structural dependency exposure")

    if historical >= 0.70:
        reasons.append("High historical change activity")

    if coupling >= 0.50:
        reasons.append("Strong historical co-change evidence")

    if not reasons:
        reasons.append("Limited available risk evidence")

    return "; ".join(reasons)


def assess_risks(impact_rows, degree, activity, coupling):
    max_degree = max(degree.values(), default=0)
    max_activity = max(activity.values(), default=0)

    results = []

    for row in impact_rows:
        file_path = normalize_path(row["affected_file"])

        impact_score = safe_float(row.get("combined_score"))
        historical_score = safe_float(row.get("historical_score"))
        structural_score = safe_float(row.get("structural_score"))

        # Normalize dependency exposure and historical activity.
        dependency_exposure = normalize_log(
            degree.get(file_path, 0),
            max_degree
        )

        historical_activity = normalize_log(
            activity.get(file_path, 0),
            max_activity
        )

        # Use the strongest supported historical relationship,
        # while discounting relationships with very few shared commits.
        relationships = coupling.get(file_path, [])

        if relationships:
            supported_values = [
                jaccard * min(shared / 5.0, 1.0)
                for jaccard, shared in relationships
            ]
            historical_coupling = max(supported_values)
        else:
            historical_coupling = 0.0

        # Weighted risk model.
        risk_score = (
            0.40 * impact_score
            + 0.25 * dependency_exposure
            + 0.20 * historical_activity
            + 0.15 * historical_coupling
        )

        risk_score = min(max(risk_score, 0.0), 1.0)

        risk_level = classify_risk(risk_score)

        reasons = build_reasons(
            row,
            impact_score,
            dependency_exposure,
            historical_activity,
            historical_coupling,
        )

        results.append({
            "affected_file": row["affected_file"],
            "impact_score": round(impact_score, 4),
            "dependency_exposure": round(dependency_exposure, 4),
            "historical_activity": round(historical_activity, 4),
            "historical_coupling": round(historical_coupling, 4),
            "risk_score": round(risk_score, 4),
            "risk_level": risk_level,
            "historical_commits": activity.get(file_path, 0),
            "dependency_count": degree.get(file_path, 0),
            "reasons": reasons,
        })

    results.sort(
        key=lambda item: item["risk_score"],
        reverse=True
    )

    return results


def save_report(results, output_path):
    if not results:
        print("[WARNING] No affected files found.")
        return

    fieldnames = list(results[0].keys())

    with open(
        output_path,
        "w",
        encoding="utf-8",
        newline=""
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)


def main():
    parser = argparse.ArgumentParser(
        description="IMPACTLENS Risk Assessment Engine"
    )

    parser.add_argument(
        "--root",
        required=True,
        help="Path to the analyzed repository"
    )

    args = parser.parse_args()

    root = Path(args.root).resolve()
    report_dir = root / "impactlens_reports"

    print(BANNER)

    print("[INFO] Loading impact predictions...")
    impact_rows = load_impact_data(report_dir)

    print("[INFO] Loading structural dependencies...")
    degree = load_structural_data(report_dir)

    print("[INFO] Loading historical change evidence...")
    activity, coupling = load_historical_data(report_dir)

    print("[INFO] Calculating component risk scores...")

    results = assess_risks(
        impact_rows,
        degree,
        activity,
        coupling
    )

    output_path = report_dir / "risk_assessment.csv"

    save_report(results, output_path)

    counts = defaultdict(int)

    for row in results:
        counts[row["risk_level"]] += 1

    print("\n========== RISK ASSESSMENT RESULTS ==========")
    print(f"Files assessed: {len(results)}")

    for level in ["Critical", "High", "Medium", "Low"]:
        print(f"{level} risk: {counts[level]}")

    print("\nTop 10 highest-risk files:")

    for index, row in enumerate(results[:10], start=1):
        print(f"\n{index}. {row['affected_file']}")
        print(f"   Risk score: {row['risk_score']}")
        print(f"   Risk level: {row['risk_level']}")
        print(f"   Reasons: {row['reasons']}")

    print("\n[SUCCESS] Risk assessment completed!")
    print(f"[REPORT] {output_path}")
    print("=============================================")


if __name__ == "__main__":
    main()
