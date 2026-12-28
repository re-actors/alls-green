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
def annotations_file() -> io.StringIO:
    """Make a fresh in-memory workflow-command stream."""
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
    annotations_file: io.StringIO | None = None,
    raw_jobs: _t.Mapping[str, object] | None = None,
    environ: _t.Mapping[str, str] | None = None,
) -> None:
    log_decision_details(
        job_matrix_succeeded=all(verdict.acceptable for verdict in verdicts),
        jobs_allowed_to_fail=frozenset(),
        jobs_allowed_to_be_skipped=frozenset(),
        verdicts=verdicts,
        summary_file=summary_file,
        console_file=console_file,
        annotations_file=annotations_file or io.StringIO(),
        raw_jobs=raw_jobs or {},
        environ=environ or {},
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


def test_hint_is_given_once_per_result_kind(
    summary_file: io.StringIO,
    console_file: io.StringIO,
    annotations_file: io.StringIO,
) -> None:
    """Check jobs with the same unusual result share one hint."""
    _invoke(
        verdicts=[
            _make_verdict(name='one', result='abandoned', raw_result=None),
            _make_verdict(name='two', result='abandoned', raw_result=None),
        ],
        summary_file=summary_file,
        console_file=console_file,
        annotations_file=annotations_file,
    )
    annotation_lines = annotations_file.getvalue().splitlines()
    summary_text = summary_file.getvalue()

    assert len(annotation_lines) == 1
    assert annotation_lines[0].endswith('Affected jobs: `one`, `two`')
    assert summary_text.count('> [!WARNING]') == 1
    assert '> Affected jobs: `one`, `two`' in summary_text


@pytest.mark.parametrize(
    ('acceptable_flags', 'expected_level'),
    (
        pytest.param((True,), 'warning', id='acceptable'),
        pytest.param((False,), 'error', id='unacceptable'),
        pytest.param((True, False), 'error', id='mixed'),
    ),
)
def test_annotation_level_follows_acceptability(
    acceptable_flags: tuple[bool, ...],
    expected_level: str,
    summary_file: io.StringIO,
    console_file: io.StringIO,
    annotations_file: io.StringIO,
) -> None:
    """Check a hint is an error once any of its jobs breaks the gate."""
    _invoke(
        verdicts=[
            _make_verdict(
                name=f'job-{job_number}',
                result='abandoned',
                raw_result='abandoned',
                acceptable=acceptable,
            )
            for job_number, acceptable in enumerate(acceptable_flags)
        ],
        summary_file=summary_file,
        console_file=console_file,
        annotations_file=annotations_file,
    )
    assert annotations_file.getvalue().startswith(
        f'::{expected_level} title=GitHub Actions abandoned some jobs::',
    )


def test_no_hints_for_documented_results(
    summary_file: io.StringIO,
    console_file: io.StringIO,
    annotations_file: io.StringIO,
) -> None:
    """Check documented results don't produce hints."""
    _invoke(
        verdicts=_SAMPLE_UNACCEPTABLE_VERDICTS,
        summary_file=summary_file,
        console_file=console_file,
        annotations_file=annotations_file,
    )
    assert not annotations_file.getvalue()
    assert '[!WARNING]' not in summary_file.getvalue()


def test_annotation_message_is_escaped(
    summary_file: io.StringIO,
    console_file: io.StringIO,
    annotations_file: io.StringIO,
) -> None:
    """Check job names can't break out of the workflow command."""
    _invoke(
        verdicts=[
            _make_verdict(
                name='100%\ndone',
                result='null',
                raw_result=None,
            ),
        ],
        summary_file=summary_file,
        console_file=console_file,
        annotations_file=annotations_file,
    )
    annotation_text = annotations_file.getvalue().rstrip()
    assert annotation_text.endswith('Affected jobs: `100%25%0Adone`')


@pytest.mark.parametrize(
    ('results', 'expected_headline'),
    (
        pytest.param(
            ('failure',),
            '# ❌ Some of the required to succeed jobs failed 😢😢😢\n',
            id='documented',
        ),
        pytest.param(
            ('abandoned', 'unrecognized'),
            '# ❌ Some of the required to succeed jobs failed 😢😢😢'
            ' — possible platform breakage 🦄\n',
            id='platform',
        ),
        pytest.param(
            ('null', 'missing'),
            '# ❌ Some of the required to succeed jobs failed 😢😢😢'
            ' — possible workflow misconfiguration 🔧\n',
            id='misconfiguration',
        ),
        pytest.param(
            ('missing', 'abandoned'),
            '# ❌ Some of the required to succeed jobs failed 😢😢😢'
            ' — possible platform breakage 🦄'
            ' — possible workflow misconfiguration 🔧\n',
            id='both',
        ),
    ),
)
def test_headline_tells_platform_and_misconfiguration_apart(
    results: tuple[JobResult, ...],
    expected_headline: str,
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """Check the headline names the likely culprit of unusual results."""
    _invoke(
        verdicts=[
            _make_verdict(
                name=f'job-{job_number}',
                result=result,
                raw_result=None,
            )
            for job_number, result in enumerate(results)
        ],
        summary_file=summary_file,
        console_file=console_file,
    )
    assert summary_file.getvalue().startswith(expected_headline)


def test_abandoned_hint_links_status_pages(
    summary_file: io.StringIO,
    console_file: io.StringIO,
    annotations_file: io.StringIO,
) -> None:
    """Check abandoned jobs point to both GitHub status pages."""
    _invoke(
        verdicts=[_make_verdict(result='abandoned', raw_result='abandoned')],
        summary_file=summary_file,
        console_file=console_file,
        annotations_file=annotations_file,
    )
    annotation_text = annotations_file.getvalue()
    assert 'https://www.githubstatus.com' in annotation_text
    assert 'https://mrshu.github.io/github-statuses' in annotation_text


_SAMPLE_ENVIRON = {
    'GITHUB_ACTION_PATH': '/home/runner/work/_actions/re-actors/alls-green/v1',
    'GITHUB_REPOSITORY': 'octo/repo',
    'GITHUB_RUN_ATTEMPT': '2',
    'GITHUB_RUN_ID': '123',
    'GITHUB_SERVER_URL': 'https://github.com',
    'RUNNER_ARCH': 'X64',
    'RUNNER_ENVIRONMENT': 'github-hosted',
    'RUNNER_OS': 'Linux',
}


@pytest.mark.parametrize(
    'expected_entry',
    (
        pytest.param(
            '- Action: `/home/runner/work/_actions/re-actors/alls-green/v1`',
            id='action',
        ),
        pytest.param(
            '- Workflow run: '
            'https://github.com/octo/repo/actions/runs/123/attempts/2',
            id='run',
        ),
        pytest.param(
            '- Runner: `Linux` `X64` `github-hosted`',
            id='runner',
        ),
        pytest.param(
            '"broken": {\n    "result": null,\n    "outputs": {}\n  }',
            id='affected-entry',
        ),
        pytest.param(
            'https://github.com/re-actors/alls-green/issues/new?'
            'title=Unexpected+job+results%3A+null&body=',
            id='issue-link',
        ),
    ),
)
def test_report_details_are_in_summary(
    expected_entry: str,
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """Check results worth reporting come with context for the report."""
    _invoke(
        verdicts=[
            _make_verdict(name='broken', result='null', raw_result=None),
            _make_verdict(
                name='fine',
                result='success',
                raw_result='success',
                acceptable=True,
            ),
        ],
        summary_file=summary_file,
        console_file=console_file,
        raw_jobs={
            'broken': {'result': None, 'outputs': {}},
            'fine': {'result': 'success', 'outputs': {'secret': 'sauce'}},
        },
        environ=_SAMPLE_ENVIRON,
    )
    assert expected_entry in summary_file.getvalue()


def test_report_details_leave_out_unaffected_jobs(
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """Check other jobs' outputs don't leak into the report details."""
    _invoke(
        verdicts=[
            _make_verdict(name='broken', result='missing', raw_result=None),
            _make_verdict(
                name='fine',
                result='success',
                raw_result='success',
                acceptable=True,
            ),
        ],
        summary_file=summary_file,
        console_file=console_file,
        raw_jobs={
            'broken': {'outputs': {}},
            'fine': {'result': 'success', 'outputs': {'secret': 'sauce'}},
        },
    )
    assert 'sauce' not in summary_file.getvalue()


def test_report_details_survive_missing_environment(
    summary_file: io.StringIO,
    console_file: io.StringIO,
) -> None:
    """Check the report details don't need the GitHub Actions env vars."""
    _invoke(
        verdicts=[
            _make_verdict(name='odd', result='unrecognized', raw_result=1),
        ],
        summary_file=summary_file,
        console_file=console_file,
    )
    summary_text = summary_file.getvalue()
    assert '- Workflow run: unknown' in summary_text
    assert '- Runner: `unknown` `unknown` `unknown`' in summary_text


@pytest.mark.parametrize(
    ('result', 'expects_report'),
    (
        pytest.param('abandoned', False, id='abandoned'),
        pytest.param('null', True, id='null'),
        pytest.param('missing', True, id='missing'),
        pytest.param('unrecognized', True, id='unrecognized'),
    ),
)
def test_report_is_requested_unless_abandoned(
    result: JobResult,
    expects_report: bool,
    summary_file: io.StringIO,
    console_file: io.StringIO,
    annotations_file: io.StringIO,
) -> None:
    """Check only results we can't explain ask for a report to alls-green."""
    _invoke(
        verdicts=[_make_verdict(result=result, raw_result=None)],
        summary_file=summary_file,
        console_file=console_file,
        annotations_file=annotations_file,
    )
    assert ('<details>' in summary_file.getvalue()) is expects_report
    assert (
        'The job summary has the details to include.'
        in annotations_file.getvalue()
    ) is expects_report
