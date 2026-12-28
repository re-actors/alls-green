"""Unit tests for ``log_decision_details``'s status-display formatting."""

import io
import typing as _t

import pytest

from job_outcome import (
    MISSING_RESULT,
    JobRequirement,
    JobResult,
    JobVerdict,
)
from normalize_needed_jobs_status import log_decision_details


@pytest.fixture
def summary_file() -> io.StringIO:
    """Make a fresh in-memory summary-file stream."""
    return io.StringIO()


@pytest.fixture
def console_file() -> io.StringIO:
    """Make a fresh in-memory console-file stream."""
    return io.StringIO()


@pytest.fixture
def no_color(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> bool:
    """Indirect fixture: toggle NO_COLOR based on the parametrized value.

    :raises: TypeError
    """  # noqa: DOC501
    enabled = request.param
    if not isinstance(enabled, bool):  # pragma: no cover
        exc_msg = 'Type narrowing the param for MyPy'
        raise TypeError(exc_msg)

    if enabled:
        monkeypatch.setenv('NO_COLOR', '1')
    else:
        monkeypatch.delenv('NO_COLOR', raising=False)
    return enabled


def _invoke(
    *,
    verdicts: list[JobVerdict],
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    log_decision_details(
        job_matrix_succeeded=all(verdict.acceptable for verdict in verdicts),
        jobs_allowed_to_fail=frozenset(),
        jobs_allowed_to_be_skipped=frozenset(),
        verdicts=verdicts,
        summary_file=summary_file,
        console_file=console_file,
    )


@pytest.mark.parametrize(
    ('verdicts', 'expected_symbol'),
    (
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='success',
                    raw_result='success',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=True,
                ),
            ],
            '🟢',
            id='success',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='failure',
                    raw_result='failure',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=False,
                ),
            ],
            '🔴',
            id='failure',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='skipped',
                    raw_result='skipped',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=False,
                ),
            ],
            '⬜',
            id='skipped',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='cancelled',
                    raw_result='cancelled',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=False,
                ),
            ],
            '⚫',
            id='cancelled',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='abandoned',
                    raw_result='abandoned',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=False,
                ),
            ],
            '⛓️‍💥',
            id='abandoned',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='null',
                    raw_result=None,
                    requirement=JobRequirement.REQUIRED,
                    acceptable=False,
                ),
            ],
            '🕳️',
            id='null',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='missing',
                    raw_result=MISSING_RESULT,
                    requirement=JobRequirement.REQUIRED,
                    acceptable=False,
                ),
            ],
            '🕵️',
            id='missing',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='unrecognized',
                    raw_result='queued',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=False,
                ),
            ],
            '❓',
            id='unrecognized',
        ),
    ),
)
def test_result_symbol_appears_in_summary(
    verdicts: list[JobVerdict],
    expected_symbol: str,
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """Every JobResult maps to its expected status symbol."""
    _invoke(
        verdicts=verdicts,
        summary_file=summary_file,
        console_file=console_file,
    )
    assert expected_symbol in summary_file.getvalue()


@pytest.mark.parametrize(
    ('verdicts', 'expected_mark', 'unexpected_mark'),
    (
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='skipped',
                    raw_result='skipped',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=False,
                ),
            ],
            '❌',
            '✓',
            id='unacceptable-skip',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='skipped',
                    raw_result='skipped',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=True,
                ),
            ],
            '✓',
            '❌',
            id='acceptable-skip',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='failure',
                    raw_result='failure',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=True,
                ),
            ],
            '✓',
            '❌',
            id='acceptable-failure',
        ),
        pytest.param(
            [
                JobVerdict(
                    name='job',
                    result='failure',
                    raw_result='failure',
                    requirement=JobRequirement.REQUIRED,
                    acceptable=False,
                ),
            ],
            '❌',
            '✓',
            id='unacceptable-failure',
        ),
    ),
)
def test_accept_mark_follows_acceptable_not_result(
    verdicts: list[JobVerdict],
    expected_mark: str,
    unexpected_mark: str,
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """Ensure The leading mark tracks the acceptable status.

    And it's independent of the literal result.
    """
    _invoke(
        verdicts=verdicts,
        summary_file=summary_file,
        console_file=console_file,
    )
    summary_text = summary_file.getvalue()
    assert expected_mark in summary_text
    assert unexpected_mark not in summary_text


_SAMPLE_UNACCEPTABLE_VERDICTS = [
    JobVerdict(
        name='job',
        result='failure',
        raw_result='failure',
        requirement=JobRequirement.REQUIRED,
        acceptable=False,
    ),
]


@pytest.mark.parametrize(
    'no_color',
    (True, False),
    indirect=True,
    ids=('no-color', 'color'),
)
def test_summary_is_always_plain_regardless_of_no_color(
    no_color: bool,  # noqa: ARG001  # monkey-patches env vars under the hood
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """The markdown summary never contains ANSI escapes, NO_COLOR or not."""
    _invoke(
        verdicts=_SAMPLE_UNACCEPTABLE_VERDICTS,
        summary_file=summary_file,
        console_file=console_file,
    )
    assert '\x1b[' not in summary_file.getvalue()


@pytest.mark.parametrize(
    'no_color',
    (True, False),
    indirect=True,
    ids=('no-color', 'color'),
)
def test_console_is_colorized_unless_no_color(
    no_color: bool,
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """The console stream gets ANSI color unless NO_COLOR is set."""
    _invoke(
        verdicts=_SAMPLE_UNACCEPTABLE_VERDICTS,
        summary_file=summary_file,
        console_file=console_file,
    )
    console_text = console_file.getvalue()
    if no_color:
        assert '\x1b[' not in console_text
    else:
        assert (
            '\x1b[31m❌ job → 🔴 failure [required to succeed]\x1b[0m'
            in console_text
        )


def _make_verdict(
    *,
    name: str = 'job',
    result: JobResult,
    raw_result: object,
    acceptable: bool = False,
) -> JobVerdict:
    return JobVerdict(
        name=name,
        result=result,
        raw_result=raw_result,
        requirement=JobRequirement.REQUIRED,
        acceptable=acceptable,
    )


@pytest.mark.parametrize('result', _t.get_args(JobResult))
def test_every_result_kind_is_rendered(
    result: JobResult,
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """Check that no result kind crashes the job status line."""
    _invoke(
        verdicts=[_make_verdict(result=result, raw_result=result)],
        summary_file=summary_file,
        console_file=console_file,
    )
    assert '❌ job → ' in summary_file.getvalue()


@pytest.mark.parametrize(
    ('result', 'raw_result', 'expected_line'),
    (
        pytest.param(
            'abandoned',
            'abandoned',
            '❌ job → ⛓️‍💥 abandoned [required to succeed]',
            id='abandoned',
        ),
        pytest.param(
            'null',
            None,
            '❌ job → 🕳️ null [required to succeed]',
            id='null',
        ),
        pytest.param(
            'missing',
            MISSING_RESULT,
            '❌ job → 🕵️ missing [required to succeed]',
            id='missing',
        ),
        pytest.param(
            'unrecognized',
            'queued',
            '❌ job → ❓ "queued" (unrecognized) [required to succeed]',
            id='unrecognized-string',
        ),
        pytest.param(
            'unrecognized',
            42,
            '❌ job → ❓ 42 (unrecognized) [required to succeed]',
            id='unrecognized-number',
        ),
    ),
)
def test_undocumented_result_is_labeled(
    result: JobResult,
    raw_result: object,
    expected_line: str,
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """Check undocumented results show up as GitHub sent them."""
    _invoke(
        verdicts=[_make_verdict(result=result, raw_result=raw_result)],
        summary_file=summary_file,
        console_file=console_file,
    )
    assert expected_line in summary_file.getvalue()
