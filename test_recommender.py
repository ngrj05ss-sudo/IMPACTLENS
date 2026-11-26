
import argparse
import csv
import math
import re
from collections import defaultdict
from pathlib import Path


BANNER = """
====================================
          IMPACTLENS
       TEST RECOMMENDATION ENGINE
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


def is_test_file(path):
    normalized = str(path).replace("\\", "/").lower()
    filename = normalized.rsplit("/", 1)[-1]

    return (
        "/tests/" in f"/{normalized}/"
        and filename.startswith("test_")
        and filename.endswith(".py")
    )


def load_impact_data(report_dir):
    rows = read_csv(report_dir / "impact_predictions.csv")

    impact = {}

    for row in rows:
        file_path = normalize_path(row.get("affected_file", ""))

        if not file_path:
            continue

        impact[file_path] = {
            "impact_score": safe_float(row.get("combined_score")),
            "historical_score": safe_float(
                row.get("historical_score")
            ),
            "structural_score": safe_float(
                row.get("structural_score")
            ),
        }

    return impact


def load_risk_data(report_dir):
    rows = read_csv(report_dir / "risk_assessment.csv")

    risk = {}

    for row in rows:
        file_path = normalize_path(row.get("affected_file", ""))

        if not file_path:
            continue

        risk[file_path] = {
            "risk_score": safe_float(row.get("risk_score")),
            "risk_level": row.get("risk_level", "Unknown"),
        }

    return risk


def load_test_relationships(report_dir):
    rows = read_csv(report_dir / "structural_dependencies.csv")

    relationships = defaultdict(
        lambda: defaultdict(set)
    )

    for row in rows:
        test_file = row.get("source_file", "")
        production_file = row.get("target_file", "")

        # Only use direct test-to-production relationships.
        if not is_test_file(test_file):
            continue

        test_key = normalize_path(test_file)
        production_key = normalize_path(production_file)

        # Avoid test-to-test and unrelated relationships.
        if not production_key.startswith("requests/"):
            continue

        if production_key.startswith("tests/"):
            continue

        symbol = row.get("details", "").strip()
        dependency_type = row.get("dependency_type", "").strip()

        evidence = f"{dependency_type}:{symbol}"

        if symbol:
            relationships[test_key][production_key].add(evidence)

    return relationships


def generate_recommendations(impact, risk, relationships):
    recommendations = []
    mapped_components = set()

    for test_file, components in relationships.items():

        relevant_components = []

        for component, evidence in components.items():

            # Recommend only tests connected to predicted
            # affected production components.
            if component not in impact:
                continue

            mapped_components.add(component)

            impact_score = impact[component]["impact_score"]

            risk_info = risk.get(
                component,
                {"risk_score": 0.0, "risk_level": "Unknown"}
            )

            risk_score = risk_info["risk_score"]

            relevant_components.append({
                "component": component,
                "impact_score": impact_score,
                "risk_score": risk_score,
                "risk_level": risk_info["risk_level"],
                "evidence": evidence,
            })

        if not relevant_components:
            continue

        relevant_components.sort(
            key=lambda item: item["risk_score"],
            reverse=True
        )

        highest_risk = max(
            item["risk_score"]
            for item in relevant_components
        )

        highest_impact = max(
            item["impact_score"]
            for item in relevant_components
        )

        component_count = len(relevant_components)

        # Reward tests connected to multiple affected components.
        breadth_score = min(component_count / 3.0, 1.0)

        priority_score = (
            0.55 * highest_risk
            + 0.30 * highest_impact
            + 0.15 * breadth_score
        )

        priority_score = min(max(priority_score, 0.0), 1.0)

        if priority_score >= 0.70:
            priority = "Critical"
        elif priority_score >= 0.50:
            priority = "High"
        elif priority_score >= 0.30:
            priority = "Medium"
        else:
            priority = "Low"

        component_names = [
            item["component"]
            for item in relevant_components
        ]

        evidence_count = sum(
            len(item["evidence"])
            for item in relevant_components
        )

        reasons = (
            f"Direct structural relationships with "
            f"{component_count} affected production component(s); "
            f"highest associated risk score: {highest_risk:.4f}; "
            f"distinct static evidence entries: {evidence_count}"
        )

        recommendations.append({
            "test_file": test_file,
            "priority_score": round(priority_score, 4),
            "priority": priority,
            "affected_components": "; ".join(component_names),
            "component_count": component_count,
            "highest_impact_score": round(highest_impact, 4),
            "highest_risk_score": round(highest_risk, 4),
            "highest_risk_level": relevant_components[0]["risk_level"],
            "evidence_count": evidence_count,
            "recommendation_reason": reasons,
        })

    recommendations.sort(
        key=lambda item: item["priority_score"],
        reverse=True
    )

    unmapped = []

    for component in impact:
        if component not in mapped_components:
            risk_info = risk.get(
                component,
                {"risk_score": 0.0, "risk_level": "Unknown"}
            )

            unmapped.append({
                "affected_component": component,
                "impact_score": round(
                    impact[component]["impact_score"], 4
                ),
                "risk_score": round(
                    risk_info["risk_score"], 4
                ),
                "risk_level": risk_info["risk_level"],
                "status": "No direct test relationship identified",
            })

    unmapped.sort(
        key=lambda item: item["risk_score"],
        reverse=True
    )

    return recommendations, unmapped


def save_csv(rows, output_path):
    if not rows:
        print(f"[WARNING] No records to write: {output_path.name}")
        return

    with open(
        output_path,
        "w",
        encoding="utf-8",
        newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(
        description="IMPACTLENS Test Recommendation Engine"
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
    impact = load_impact_data(report_dir)

    print("[INFO] Loading risk assessments...")
    risk = load_risk_data(report_dir)

    print("[INFO] Loading test relationships...")
    relationships = load_test_relationships(report_dir)

    print("[INFO] Ranking relevant test files...")

    recommendations, unmapped = generate_recommendations(
        impact,
        risk,
        relationships
    )

    recommendation_path = (
        report_dir / "test_recommendations.csv"
    )

    unmapped_path = (
        report_dir / "unmapped_affected_components.csv"
    )

    save_csv(recommendations, recommendation_path)
    save_csv(unmapped, unmapped_path)

    print("\n========== TEST RECOMMENDATION RESULTS ==========")

    print(f"Predicted affected components: {len(impact)}")
    print(f"Test files with direct relationships: {len(relationships)}")
    print(f"Tests recommended: {len(recommendations)}")
    print(f"Components without direct test mapping: {len(unmapped)}")

    priority_counts = defaultdict(int)

    for item in recommendations:
        priority_counts[item["priority"]] += 1

    print("\nPriority distribution:")

    for level in ["Critical", "High", "Medium", "Low"]:
        print(f"{level}: {priority_counts[level]}")

    print("\nTop recommended tests:")

    for index, item in enumerate(recommendations[:10], start=1):
        print(f"\n{index}. {item['test_file']}")
        print(f"   Priority score: {item['priority_score']}")
        print(f"   Priority: {item['priority']}")
        print(f"   Components: {item['component_count']}")
        print(f"   Reason: {item['recommendation_reason']}")

    print("\n[SUCCESS] Test recommendation completed!")
    print(f"[REPORT] {recommendation_path}")
    print(f"[REPORT] {unmapped_path}")
    print("=================================================")


if __name__ == "__main__":
    main()
