#! /usr/bin/env python
"""A helper GitHub Action module that computes the outcome."""

import json
import os
import pathlib
import sys
import typing as _t
import urllib.parse

import job_outcome


_T = _t.TypeVar('_T')
FILE_APPEND_MODE = 'a'


class ActionJobInputType(_t.TypedDict):  # noqa: D101
    outputs: dict[str, str]
    # NOTE: Not always one of the documented values, see `job_outcome`.
    result: object


class ActionInputsType(_t.TypedDict):  # noqa: D101
    allowed_failures: list[str]
    allowed_skips: list[str]
    jobs: dict[str, ActionJobInputType]


def write_lines_to_streams(  # noqa: D103
    lines: _t.Iterable[str],
    streams: _t.Iterable[_t.TextIO],
) -> None:
    eoled_lines = [line + os.linesep for line in lines]
    for stream in streams:
        stream.writelines(eoled_lines)
        stream.flush()


def set_gha_output(name: str, value: str) -> None:
    """Set an action output using an environment file.

    Refs:
    * https://hynek.me/til/set-output-deprecation-github-actions/
    * https://docs.github.com/en/actions/using-workflows/workflow-commands-for-github-actions#setting-an-output-parameter
    """
    outputs_file_path = pathlib.Path(os.environ['GITHUB_OUTPUT'])
    # NOTE: typeshed does note cover `OpenTextMode` for pathlib.Path.open()
    with outputs_file_path.open(  # type: ignore[misc]
        mode=FILE_APPEND_MODE,
    ) as outputs_file:
        write_lines_to_streams(
            (f'{name}={value}',),
            (_t.cast('_t.TextIO', outputs_file),),
        )


def set_final_result_outputs(job_matrix_succeeded: bool) -> None:
    """Set action outputs depending on the computed outcome."""
    set_gha_output(name='failure', value=str(not job_matrix_succeeded).lower())
    set_gha_output(
        name='result',
        value='success' if job_matrix_succeeded else 'failure',
    )
    set_gha_output(name='success', value=str(job_matrix_succeeded).lower())


def parse_as_list(input_text: str) -> list[str]:
    """Parse given input as JSON or comma-separated list."""
    try:
        return _t.cast('list[str]', json.loads(input_text))
    except json.decoder.JSONDecodeError:
        return [s.strip() for s in input_text.split(',')]


def drop_empty_from_list(a_list: _t.Iterable[_T]) -> list[_T]:  # noqa: D103
    return [list_element for list_element in a_list if list_element]


def parse_inputs(
    raw_allowed_failures: str,
    raw_allowed_skips: str,
    raw_jobs: str,
) -> ActionInputsType:
    """Normalize the action inputs by turning them into data."""
    allowed_failures_input = drop_empty_from_list(
        parse_as_list(raw_allowed_failures),
    )
    allowed_skips_input = drop_empty_from_list(
        parse_as_list(raw_allowed_skips),
    )

    return {
        'allowed_failures': allowed_failures_input,
        'allowed_skips': allowed_skips_input,
        'jobs': _t.cast('dict[str, ActionJobInputType]', json.loads(raw_jobs)),
    }


_STATUS_LABELS: dict[job_outcome.JobRequirement, str] = {
    job_outcome.JobRequirement.REQUIRED: 'required to succeed',
    job_outcome.JobRequirement.ALLOWED_TO_FAIL: 'allowed to fail',
    job_outcome.JobRequirement.ALLOWED_TO_BE_SKIPPED: (
        'required to succeed or be skipped'
    ),
    job_outcome.JobRequirement.ALLOWED_EITHER: 'allowed to fail',
}

_RESULT_SYMBOLS: dict[job_outcome.JobResult, str] = {
    'success': '🟢',
    'failure': '🔴',
    'skipped': '⬜',
    'cancelled': '⚫',
    'abandoned': '⛓️‍💥',
    'null': '🕳️',
    'missing': '🕵️',
    'unrecognized': '❓',
}

_PLATFORM_BREAKAGE_NOTE = 'possible platform breakage 🦄'
_MISCONFIGURATION_NOTE = 'possible workflow misconfiguration 🔧'
_ISSUE_TRACKER_URL = 'https://github.com/re-actors/alls-green/issues'


class _ResultHint(_t.NamedTuple):
    title: str
    message: str
    headline_note: str
    asks_for_report: bool


_RESULT_HINTS: dict[job_outcome.JobResult, _ResultHint] = {
    'abandoned': _ResultHint(
        title='GitHub Actions abandoned some jobs',
        message=(
            'GitHub Actions never ran these jobs, most likely because '
            'no runner picked them up. Check https://www.githubstatus.com '
            'and https://mrshu.github.io/github-statuses for incidents, '
            'then re-run the failed jobs after a while.'
        ),
        headline_note=_PLATFORM_BREAKAGE_NOTE,
        asks_for_report=False,
    ),
    'unrecognized': _ResultHint(
        title='Some jobs have an unrecognized result',
        message=(
            'GitHub Actions reported a result that alls-green does not '
            f'know about yet. Please report it at {_ISSUE_TRACKER_URL}.'
        ),
        headline_note=_PLATFORM_BREAKAGE_NOTE,
        asks_for_report=True,
    ),
    'null': _ResultHint(
        title='Some jobs have a null result',
        message=(
            'GitHub Actions reported a null result for these jobs. This '
            'tends to happen in partially broken workflows; review the '
            '`needs` and `if` conditions around them. If they look right, '
            f'please report it at {_ISSUE_TRACKER_URL}.'
        ),
        headline_note=_MISCONFIGURATION_NOTE,
        asks_for_report=True,
    ),
    'missing': _ResultHint(
        title='Some jobs have no result',
        message=(
            'The `jobs` input has no `result` for these jobs. Make sure '
            'it is set to `${{ toJSON(needs) }}`. If it is, please report '
            f'it at {_ISSUE_TRACKER_URL}.'
        ),
        headline_note=_MISCONFIGURATION_NOTE,
        asks_for_report=True,
    ),
}


def _format_result(verdict: job_outcome.JobVerdict) -> str:
    """Render a job result, showing undocumented raw values verbatim."""
    if verdict.result == 'unrecognized':
        return f'{json.dumps(verdict.raw_result)} (unrecognized)'
    return verdict.result


def _render_report_details(
    *,
    verdicts: _t.Iterable[job_outcome.JobVerdict],
    raw_jobs: _t.Mapping[str, object],
    environ: _t.Mapping[str, str],
) -> list[str]:
    """Collect the context worth posting in a bug report, as Markdown.

    Only the ``needs`` entries of the affected jobs are included so that
    other jobs' outputs don't end up in a public issue by accident.
    """
    unknown = 'unknown'
    run_url = (
        '{GITHUB_SERVER_URL}/{GITHUB_REPOSITORY}/actions/runs/'
        '{GITHUB_RUN_ID}/attempts/{GITHUB_RUN_ATTEMPT}'.format_map(environ)
        if {
            'GITHUB_SERVER_URL',
            'GITHUB_REPOSITORY',
            'GITHUB_RUN_ID',
            'GITHUB_RUN_ATTEMPT',
        }
        <= environ.keys()
        else unknown
    )
    runner = ' '.join(
        f'`{environ.get(name, unknown)}`'
        for name in ('RUNNER_OS', 'RUNNER_ARCH', 'RUNNER_ENVIRONMENT')
    )
    affected_entries = {
        verdict.name: raw_jobs.get(verdict.name) for verdict in verdicts
    }
    return [
        f'- Action: `{environ.get("GITHUB_ACTION_PATH", unknown)}`',
        f'- Workflow run: {run_url}',
        f'- Runner: {runner}',
        '',
        '```json',
        json.dumps(affected_entries, indent=2),
        '```',
    ]


def _escape_workflow_command_data(data: str) -> str:
    """Escape a workflow command message the way the runner expects.

    Refs:
    * https://github.com/actions/toolkit/blob/main/packages/core/src/command.ts
    """
    return data.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')


_ANSI_GREEN = '\x1b[32m'
_ANSI_RED = '\x1b[31m'
_ANSI_RESET = '\x1b[0m'


def _ansi_color_enabled() -> bool:
    """Decide whether to colorize console output.

    Respects `https://no-color.org`__: presence of :envvar:`NO_COLOR`
    disables color regardless of its value.
    """
    return 'NO_COLOR' not in os.environ


def _colorize_line(*, text: str, acceptable: bool) -> str:
    """Wrap a whole line in ANSI color if enabled, based on acceptability."""
    if not _ansi_color_enabled():
        return text
    color = _ANSI_GREEN if acceptable else _ANSI_RED
    return f'{color}{text}{_ANSI_RESET}'


def log_decision_details(
    *,
    job_matrix_succeeded: bool,
    jobs_allowed_to_fail: _t.AbstractSet[str],
    jobs_allowed_to_be_skipped: _t.AbstractSet[str],
    verdicts: list[job_outcome.JobVerdict],
    summary_file: _t.TextIO,
    console_file: _t.TextIO,
    annotations_file: _t.TextIO,
    raw_jobs: _t.Mapping[str, object],
    environ: _t.Mapping[str, str],
) -> None:
    """Record the decisions made into console output."""
    hinted_verdicts = _group_hinted_verdicts(verdicts)

    allowed_to_fail_jobs_succeeded = all(
        verdict.result == 'success'
        for verdict in verdicts
        if verdict.requirement
        in {
            job_outcome.JobRequirement.ALLOWED_TO_FAIL,
            job_outcome.JobRequirement.ALLOWED_EITHER,
        }
    )
    allowed_to_be_skipped_jobs_succeeded = all(
        verdict.result == 'success'
        for verdict in verdicts
        if verdict.requirement
        in {
            job_outcome.JobRequirement.ALLOWED_TO_BE_SKIPPED,
            job_outcome.JobRequirement.ALLOWED_EITHER,
        }
    )

    markdown_summary_lines: list[str] = []

    markdown_summary_lines += {
        (
            '# ✓ All of the required dependency jobs succeeded 🎉🎉🎉'
            if job_matrix_succeeded
            else '# ❌ Some of the required to succeed jobs failed 😢😢😢'
        )
        + _render_headline_notes(hinted_verdicts),
    }
    markdown_summary_lines += {''}

    if jobs_allowed_to_fail and allowed_to_fail_jobs_succeeded:
        markdown_summary_lines += {
            '🛈 All of the allowed to fail dependency jobs succeeded.',
        }
    elif jobs_allowed_to_fail:
        markdown_summary_lines += {
            '🛈 Some of the allowed to fail jobs did not succeed.',
        }

    if jobs_allowed_to_be_skipped and allowed_to_be_skipped_jobs_succeeded:
        markdown_summary_lines += {
            '🛈 All of the allowed to be skipped dependency jobs succeeded.',
        }
    elif jobs_allowed_to_be_skipped:
        markdown_summary_lines += {
            '🛈 Some of the allowed to be skipped jobs did not succeed.',
        }

    markdown_summary_lines += {
        '🔮 Job statuses:',
    }

    write_lines_to_streams(
        markdown_summary_lines,
        (console_file, summary_file),
    )

    plain_job_lines: list[str] = []
    console_job_lines: list[str] = []
    for verdict in verdicts:
        plain_verdict_line = (
            f'{"✓" if verdict.acceptable else "❌"} '
            f'{verdict.name} → {_RESULT_SYMBOLS[verdict.result]} '
            f'{_format_result(verdict)} '
            f'[{_STATUS_LABELS[verdict.requirement]}]'
        )
        plain_job_lines += {plain_verdict_line}
        console_job_lines += {
            _colorize_line(
                text=plain_verdict_line,
                acceptable=verdict.acceptable,
            ),
        }

    write_lines_to_streams(plain_job_lines, (summary_file,))
    write_lines_to_streams(console_job_lines, (console_file,))

    _write_result_hints(
        hinted_verdicts=hinted_verdicts,
        summary_file=summary_file,
        annotations_file=annotations_file,
    )
    _write_report_details(
        hinted_verdicts=hinted_verdicts,
        raw_jobs=raw_jobs,
        environ=environ,
        summary_file=summary_file,
    )


def _group_hinted_verdicts(
    verdicts: _t.Sequence[job_outcome.JobVerdict],
) -> dict[job_outcome.JobResult, list[job_outcome.JobVerdict]]:
    """Group the verdicts of jobs with unusual results by their result."""
    return {
        result: affected_verdicts
        for result in _RESULT_HINTS
        if (
            affected_verdicts := [
                verdict for verdict in verdicts if verdict.result == result
            ]
        )
    }


def _render_headline_notes(
    hinted_verdicts: _t.Mapping[
        job_outcome.JobResult,
        list[job_outcome.JobVerdict],
    ],
) -> str:
    """Point out the likely culprits of unusual results in the headline."""
    notes: list[str] = []
    for result in hinted_verdicts:
        note = _RESULT_HINTS[result].headline_note
        if note not in notes:
            notes.append(note)
    return ''.join(f' — {note}' for note in notes)


def _write_result_hints(
    *,
    hinted_verdicts: _t.Mapping[
        job_outcome.JobResult,
        list[job_outcome.JobVerdict],
    ],
    summary_file: _t.TextIO,
    annotations_file: _t.TextIO,
) -> None:
    """Explain unusual results in annotations and the job summary."""
    for result, affected_verdicts in hinted_verdicts.items():
        hint = _RESULT_HINTS[result]
        affected_job_names = ', '.join(
            f'`{verdict.name}`' for verdict in affected_verdicts
        )
        annotation_level = (
            'warning'
            if all(verdict.acceptable for verdict in affected_verdicts)
            else 'error'
        )
        report_note = (
            ' The job summary has the details to include.'
            if hint.asks_for_report
            else ''
        )
        annotation_message = _escape_workflow_command_data(
            f'{hint.message}{report_note} Affected jobs: {affected_job_names}',
        )
        annotation_line = (
            f'::{annotation_level} title={hint.title}::{annotation_message}'
        )
        write_lines_to_streams((annotation_line,), (annotations_file,))
        write_lines_to_streams(
            (
                '',
                '> [!WARNING]',
                f'> **{hint.title}**',
                '>',
                f'> {hint.message}',
                '>',
                f'> Affected jobs: {affected_job_names}',
            ),
            (summary_file,),
        )


def _write_report_details(
    *,
    hinted_verdicts: _t.Mapping[
        job_outcome.JobResult,
        list[job_outcome.JobVerdict],
    ],
    raw_jobs: _t.Mapping[str, object],
    environ: _t.Mapping[str, str],
    summary_file: _t.TextIO,
) -> None:
    """Add context and a pre-filled issue link for reporting to us."""
    reported_results = [
        result
        for result in hinted_verdicts
        if _RESULT_HINTS[result].asks_for_report
    ]
    if not reported_results:
        return

    report_details = _render_report_details(
        verdicts=(
            verdict
            for result in reported_results
            for verdict in hinted_verdicts[result]
        ),
        raw_jobs=raw_jobs,
        environ=environ,
    )
    issue_query = urllib.parse.urlencode(
        {
            'title': f'Unexpected job results: {", ".join(reported_results)}',
            'body': '\n'.join(
                (
                    '<!-- Check that nothing private is left below. -->',
                    '',
                    *report_details,
                ),
            ),
        },
    )
    issue_url = f'{_ISSUE_TRACKER_URL}/new?{issue_query}'
    write_lines_to_streams(
        (
            '',
            '<details>',
            '<summary>🩺 Details for reporting this to alls-green</summary>',
            '',
            *report_details,
            '',
            f'[📝 Open a pre-filled issue]({issue_url})',
            '',
            '</details>',
        ),
        (summary_file,),
    )


def main(argv: list[str]) -> int:
    """Decide whether the needed jobs got satisfactory results."""
    inputs = parse_inputs(
        raw_allowed_failures=argv[1],
        raw_allowed_skips=argv[2],
        raw_jobs=argv[3],
    )
    summary_file_path = pathlib.Path(os.environ['GITHUB_STEP_SUMMARY'])

    jobs = inputs['jobs'] or {}
    jobs_allowed_to_fail = set(inputs['allowed_failures'] or [])
    jobs_allowed_to_be_skipped = set(inputs['allowed_skips'] or [])

    if not jobs:
        with summary_file_path.open(  # type: ignore[misc]
            mode=FILE_APPEND_MODE,
        ) as summary_file:
            write_lines_to_streams(
                (
                    # NOTE: ISC004 Unparenthesized implicit string
                    # NOTE: concatenation in collection
                    '# ❌ Invalid input jobs matrix, '  # noqa: ISC004
                    'please provide a non-empty `needs` context',
                ),
                (
                    _t.cast('_t.TextIO', sys.stderr),
                    _t.cast('_t.TextIO', summary_file),
                ),
            )
        return 1

    job_results = {
        name: job.get('result', job_outcome.MISSING_RESULT)
        for name, job in jobs.items()
    }
    verdicts = job_outcome.evaluate_jobs(
        jobs=job_results,
        jobs_allowed_to_fail=jobs_allowed_to_fail,
        jobs_allowed_to_be_skipped=jobs_allowed_to_be_skipped,
    )
    job_matrix_succeeded = all(verdict.acceptable for verdict in verdicts)
    set_final_result_outputs(job_matrix_succeeded)

    with summary_file_path.open(  # type: ignore[misc]
        mode=FILE_APPEND_MODE,
    ) as summary_file:
        log_decision_details(
            job_matrix_succeeded=job_matrix_succeeded,
            jobs_allowed_to_fail=jobs_allowed_to_fail,
            jobs_allowed_to_be_skipped=jobs_allowed_to_be_skipped,
            verdicts=verdicts,
            summary_file=_t.cast('_t.TextIO', summary_file),
            console_file=_t.cast('_t.TextIO', sys.stderr),
            # NOTE: The runner picks up workflow commands from stdout.
            annotations_file=_t.cast('_t.TextIO', sys.stdout),
            raw_jobs=jobs,
            environ=os.environ,
        )

    return int(not job_matrix_succeeded)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
