"""Spreadsheet-safe CSV serialization regressions."""

from app.services.rbac import access_control_report_csv


def test_access_control_csv_neutralizes_formula_cells():
    report = access_control_report_csv(
        [
            {
                "user_id": "1",
                "email": "person@example.test",
                "display_name": "=1+1",
                "roles": "viewer",
                "permissions": "files.view",
            }
        ]
    )

    assert ",'=1+1," in report
    assert ",=1+1," not in report
