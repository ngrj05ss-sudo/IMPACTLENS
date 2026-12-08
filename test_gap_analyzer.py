
import argparse
import csv
from pathlib import Path


REPORT_DIR_NAME = "impactlens_reports"


def read_csv(path):
    """Read a CSV report and return its rows."""
    if not path.exists():
        raise FileNotFoundError(f"Required report not found: {path}")

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        rows = list(reader)

    if not reader.fieldnames:
        raise ValueError(f"CSV has no header: {path}")

    return rows


def normalize(value):
    return str(value or "").strip().lower().replace(" ", "_")


def get_value(row, possible_names, default=""):
    """Find a column using alternative possible column names."""
    normalized = {normalize(key): value for key, value in row.items()}

    for name in possible_names:
        key = normalize(name)
        if key in normalized and normalized[key] not in (None, ""):
            return str(normalized[key]).strip()

    return default


def to_float(value, default=0.0):
    try:
        return float(str(value).strip())
    except (ValueError, TypeError):
        return default


def find_file_key(row):
    return get_value(
        row,
        [
            "affected_component",
            "affected_file",
            "component",
            "file",
            "file_path",
            "source_file",
        ],
    ).replace("\\", "/")


def run_test_gap_analysis(root):
    root = Path(root).resolve()
    report_dir = root / REPORT_DIR_NAME

    unmapped_path = report_dir / "unmapped_affected_components.csv"
    recommendations_path = report_dir / "test_recommendations.csv"
    risk_path = report_dir / "risk_assessment.csv"
    output_path = report_dir / "test_gap_analysis.csv"

    print("\n" + "=" * 65)
    print("IMPACTLENS - TEST GAP ANALYSIS ENGINE")
    print("=" * 65)

    # Load the three existing reports.
    unmapped_rows = read_csv(unmapped_path)
    recommendation_rows = read_csv(recommendations_path)
    risk_rows = read_csv(risk_path)

    print(f"[INFO] Unmapped components: {len(unmapped_rows)}")
    print(f"[INFO] Test recommendations: {len(recommendation_rows)}")
    print(f"[INFO] Risk records: {len(risk_rows)}")

    # Index risk records by production file.
    risk_lookup = {}

    for row in risk_rows:
        file_key = find_file_key(row)

        if not file_key:
            continue

        risk_lookup[file_key] = row

    # Collect recommended test filenames.
    recommended_tests = []

    for row in recommendation_rows:
        test_name = get_value(
            row,
            [
                "recommended_test",
                "test_file",
                "test_path",
                "test_name",
                "recommended_test_file",
                "affected_test",
            ],
        )

        if test_name and test_name not in recommended_tests:
            recommended_tests.append(test_name)

    recommendation_count = len(recommendation_rows)

    results = []

    for component in unmapped_rows:
        affected_file = find_file_key(component)

        if not affected_file:
            continue

        # Read impact and risk evidence from the unmapped report.
        impact_score = to_float(
            get_value(component, ["impact_score", "combined_score"])
        )

        component_risk_score = to_float(
            get_value(component, ["risk_score", "risk_value"])
        )

        component_risk_level = get_value(
            component, ["risk_level", "risk_category"], "Unknown"
        ).title()

        # Enrich with the full risk assessment where available.
        risk_record = risk_lookup.get(affected_file, {})

        if risk_record:
            component_risk_score = to_float(
                get_value(
                    risk_record,
                    ["risk_score", "combined_risk_score", "risk_value"],
                ),
                component_risk_score,
            )

            component_risk_level = get_value(
                risk_record,
                ["risk_level", "risk_category"],
                component_risk_level,
            ).title()

        # Priority combines impact and risk evidence.
        priority_score = (
            0.60 * impact_score
            + 0.40 * component_risk_score
        )

        if component_risk_level == "High" or priority_score >= 0.70:
            priority = "Critical Attention"
            gap_type = "High-Risk Test Coverage Gap"
            action = "Create or strengthen focused tests immediately"

        elif component_risk_level == "Medium" or priority_score >= 0.35:
            priority = "High Attention"
            gap_type = "Potential Test Coverage Gap"
            action = "Review existing tests and add missing test cases"

        else:
            priority = "Normal Attention"
            gap_type = "Potential Test Coverage Gap"
            action = "Review test mapping and consider additional tests"

        existing_status = get_value(
            component,
            ["status", "mapping_status"],
            "No direct test mapping identified",
        )

        results.append({
            "affected_component": affected_file,
            "impact_score": round(impact_score, 4),
            "risk_score": round(component_risk_score, 4),
            "risk_level": component_risk_level,
            "priority_score": round(priority_score, 4),
            "priority": priority,
            "gap_type": gap_type,
            "mapping_status": existing_status,
            "available_recommended_tests": recommendation_count,
            "recommended_test_files_for_review": "; ".join(recommended_tests),
            "suggested_action": action,
        })

    # Highest-priority gaps appear first.
    results.sort(
        key=lambda item: item["priority_score"],
        reverse=True
    )

    fieldnames = [
        "affected_component",
        "impact_score",
        "risk_score",
        "risk_level",
        "priority_score",
        "priority",
        "gap_type",
        "mapping_status",
        "available_recommended_tests",
        "recommended_test_files_for_review",
        "suggested_action",
    ]

    with output_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    # Summary
    high_attention = sum(
        1 for row in results
        if row["priority"] == "Critical Attention"
    )

    medium_attention = sum(
        1 for row in results
        if row["priority"] == "High Attention"
    )

    normal_attention = sum(
        1 for row in results
        if row["priority"] == "Normal Attention"
    )

    print("\n[TEST GAP ANALYSIS SUMMARY]")
    print(f"Potential coverage gaps: {len(results)}")
    print(f"Critical attention: {high_attention}")
    print(f"High attention: {medium_attention}")
    print(f"Normal attention: {normal_attention}")

    print("\n[TOP PRIORITY GAPS]")

    for row in results[:5]:
        print(
            f"{row['affected_component']} | "
            f"Priority: {row['priority']} | "
            f"Score: {row['priority_score']}"
        )

    print(f"\n[OK] Report generated: {output_path}")
    print("[SUCCESS] Test Gap Analysis completed.")

    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="IMPACTLENS Test Gap Analysis Engine"
    )

    parser.add_argument(
        "--root",
        required=True,
        help="Path to the repository being analysed",
    )

    args = parser.parse_args()
    run_test_gap_analysis(args.root)
