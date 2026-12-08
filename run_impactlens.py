
import argparse
import subprocess
import sys
from pathlib import Path


def run_engine(name, script, root, changed=None, message=None):
    """Execute one IMPACTLENS engine."""

    command = [
        sys.executable,
        str(script),
        "--root",
        str(root)
    ]

    if changed:
        command.extend(["--changed", *changed])

    if message:
        command.extend(["--message", message])

    print("\n" + "=" * 55)
    print(f"  RUNNING: {name}")
    print("=" * 55, flush=True)

    try:
        subprocess.run(
            command,
            cwd=Path(__file__).resolve().parent,
            check=True
        )

        print(f"\n[SUCCESS] {name} completed.")

    except subprocess.CalledProcessError as error:
        print(f"\n[ERROR] {name} failed.")
        print(f"[ERROR] Exit code: {error.returncode}")
        print("[STOP] Pipeline stopped. Fix this stage before continuing.")
        sys.exit(error.returncode or 1)


def main():

    parser = argparse.ArgumentParser(
        description="IMPACTLENS Eight-Engine Integration Pipeline"
    )

    parser.add_argument(
        "--root",
        required=True,
        help="Path to the analyzed Git repository"
    )

    parser.add_argument(
        "--changed",
        required=True,
        nargs="+",
        help="One or more changed production file paths"
    )

    parser.add_argument(
        "--message",
        default="",
        help="Optional change description"
    )

    args = parser.parse_args()

    project_dir = Path(__file__).resolve().parent

    root = Path(args.root)

    if not root.is_absolute():
        root = project_dir / root

    root = root.resolve()

    if not root.is_dir():
        parser.error(
            f"Repository directory does not exist: {root}"
        )

    scripts = {
        "Historical Change Analyzer": "change_analyzer.py",
        "Structural Dependency Analyzer": "dependency_analyzer.py",
        "Impact Prediction Engine": "impact_predictor.py",
        "Confidence Analysis Engine": "confidence_analyzer.py",
        "Risk Assessment Engine": "risk_assessor.py",
        "Test Recommendation Engine": "test_recommender.py",
        "Change Intent Understanding Engine": "change_intent_analyzer.py",
        "Test Gap Analysis Engine": "test_gap_analyzer.py"
    }

    print("\n")
    print("=" * 55)
    print("              IMPACTLENS")
    print("       INTEGRATED ANALYSIS PIPELINE")
    print("=" * 55)

    print(f"\n[INFO] Repository: {root}")
    print("[INFO] Changed files:")

    for file in args.changed:
        print(f"       - {file}")

    # Verify that all eight engine scripts exist.
    for name, filename in scripts.items():

        script_path = project_dir / filename

        if not script_path.is_file():
            print(f"\n[ERROR] Missing engine: {filename}")
            sys.exit(1)

    # Stage 1: Historical Change Analysis
    run_engine(
        "Historical Change Analyzer",
        project_dir / "change_analyzer.py",
        root
    )

    # Stage 2: Structural Dependency Analysis
    run_engine(
        "Structural Dependency Analyzer",
        project_dir / "dependency_analyzer.py",
        root
    )

    # Stage 3: Impact Prediction
    run_engine(
        "Impact Prediction Engine",
        project_dir / "impact_predictor.py",
        root,
        args.changed
    )

    # Stage 4: Confidence Analysis
    run_engine(
        "Confidence Analysis Engine",
        project_dir / "confidence_analyzer.py",
        root
    )

    # Stage 5: Risk Assessment
    run_engine(
        "Risk Assessment Engine",
        project_dir / "risk_assessor.py",
        root
    )

    # Stage 6: Test Recommendation
    run_engine(
        "Test Recommendation Engine",
        project_dir / "test_recommender.py",
        root
    )

    # Stage 7: Change Intent Understanding
    run_engine(
        "Change Intent Understanding Engine",
        project_dir / "change_intent_analyzer.py",
        root,
        args.changed,
        args.message
    )

    # Stage 8: Test Gap Analysis
    run_engine(
        "Test Gap Analysis Engine",
        project_dir / "test_gap_analyzer.py",
        root
    )

    report_dir = root / "impactlens_reports"

    print("\n")
    print("=" * 55)
    print("       IMPACTLENS PIPELINE COMPLETED")
    print("=" * 55)

    print("\n[SUCCESS] All eight engines executed successfully.")
    print(f"[REPORTS] {report_dir}")

    print("\nGenerated reports:")

    reports = [
        "cochange_report.csv",
        "structural_dependencies.csv",
        "symbol_definitions.csv",
        "function_calls.csv",
        "dependency_summary.json",
        "impact_predictions.csv",
        "confidence_analysis.csv",
        "risk_assessment.csv",
        "test_recommendations.csv",
        "unmapped_affected_components.csv",
        "change_intent_report.csv",
        "test_gap_analysis.csv"
    ]

    for report in reports:

        report_path = report_dir / report

        if report_path.exists():
            print(f"  [OK] {report}")
        else:
            print(f"  [NOT FOUND] {report}")

    print("\nIMPACTLENS analysis finished.")


if __name__ == "__main__":
    main()
