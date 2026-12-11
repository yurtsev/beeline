from src.core.errors import AppError, CoreError, ErrorLayer, ErrorReport, InternalError


class DomainFailure(AppError):
    code = "domain_failure"
    layer = ErrorLayer.DOMAIN


def test_app_error_keeps_code_and_safe_context() -> None:
    error = DomainFailure(context={"plan_id": "42"})
    report = ErrorReport.from_exception(error)

    assert report.code == "domain_failure"
    assert report.layer is ErrorLayer.DOMAIN
    assert report.chain[0].context == {"plan_id": "42"}


def test_unknown_exception_is_reported_as_internal() -> None:
    report = ErrorReport.from_exception(ValueError("secret value"))

    assert report.code == InternalError.code
    assert "secret value" not in str(report.to_log())


def test_core_error_is_marked_untranslated_and_keeps_cause_chain() -> None:
    try:
        raise ConnectionError("database is down")
    except ConnectionError as exc:
        try:
            raise CoreError(context={"operation": "select"}) from exc
        except CoreError as wrapped:
            report = ErrorReport.from_exception(wrapped)

    assert report.untranslated is True
    assert report.code == "app_error"
    assert [link.exception for link in report.chain] == [
        "core.errors.base.CoreError",
        "ConnectionError",
    ]
