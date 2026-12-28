"""Unit tests for the job-outcome state-mapping abstraction."""

import pytest

from job_outcome import (
    MISSING_RESULT,
    JobRequirement,
    JobResult,
    JobVerdict,
    classify_job_requirement,
    evaluate_jobs,
    job_outcome_is_acceptable,
    normalize_job_result,
)


ALL_RESULTS = (
    'success',
    'failure',
    'cancelled',
    'skipped',
    'abandoned',
    'null',
    'missing',
    'unrecognized',
)

# What the README (allowed-failures/allowed-skips semantics) and the
# pre-regression v1.2.2 behavior say should be acceptable for each policy.
# On top of that, `abandoned` (#44) is treated like `cancelled`, while
# `null` (#30), missing and unrecognized results are never acceptable:
_EXPECTED_ACCEPTABLE_RESULTS = {
    JobRequirement.REQUIRED: {'success'},
    JobRequirement.ALLOWED_TO_BE_SKIPPED: {'success', 'skipped'},
    JobRequirement.ALLOWED_TO_FAIL: {
        'success',
        'failure',
        'cancelled',
        'skipped',
        'abandoned',
    },
    JobRequirement.ALLOWED_EITHER: {
        'success',
        'failure',
        'cancelled',
        'skipped',
        'abandoned',
    },
}


@pytest.mark.parametrize(
    ('raw_result', 'expected_result'),
    (
        pytest.param('success', 'success', id='success'),
        pytest.param('failure', 'failure', id='failure'),
        pytest.param('cancelled', 'cancelled', id='cancelled'),
        pytest.param('skipped', 'skipped', id='skipped'),
        pytest.param('abandoned', 'abandoned', id='abandoned'),
        pytest.param(None, 'null', id='null'),
        pytest.param(MISSING_RESULT, 'missing', id='missing'),
        pytest.param('queued', 'unrecognized', id='unknown-string'),
        pytest.param('', 'unrecognized', id='empty-string'),
        pytest.param('Success', 'unrecognized', id='wrong-case'),
        pytest.param('null', 'unrecognized', id='null-string'),
        pytest.param('missing', 'unrecognized', id='missing-string'),
        pytest.param(42, 'unrecognized', id='number'),
        pytest.param({}, 'unrecognized', id='object'),
    ),
)
def test_normalize_job_result(
    raw_result: object,
    expected_result: JobResult,
) -> None:
    """Check any raw JSON result value maps to a known result kind."""
    assert normalize_job_result(raw_result) == expected_result


@pytest.mark.parametrize('requirement', list(JobRequirement))
@pytest.mark.parametrize('result', ALL_RESULTS)
def test_job_outcome_is_acceptable_matches_contract(
    result: JobResult,
    requirement: JobRequirement,
) -> None:
    """Exhaustively check every (requirement, result) combination."""
    expected = result in _EXPECTED_ACCEPTABLE_RESULTS[requirement]
    assert (
        job_outcome_is_acceptable(
            result=result,
            requirement=requirement,
        )
        is expected
    )


@pytest.mark.parametrize(
    (
        'job_name',
        'jobs_allowed_to_fail',
        'jobs_allowed_to_be_skipped',
        'expected',
    ),
    (
        pytest.param(
            'job',
            frozenset(),
            frozenset(),
            JobRequirement.REQUIRED,
            id='neither-list',
        ),
        pytest.param(
            'job',
            frozenset({'job'}),
            frozenset(),
            JobRequirement.ALLOWED_TO_FAIL,
            id='allowed-to-fail-only',
        ),
        pytest.param(
            'job',
            frozenset(),
            frozenset({'job'}),
            JobRequirement.ALLOWED_TO_BE_SKIPPED,
            id='allowed-to-be-skipped-only',
        ),
        pytest.param(
            'job',
            frozenset({'job'}),
            frozenset({'job'}),
            JobRequirement.ALLOWED_EITHER,
            id='both-lists',
        ),
    ),
)
def test_classify_job_requirement(
    job_name: str,
    jobs_allowed_to_fail: frozenset[str],
    jobs_allowed_to_be_skipped: frozenset[str],
    expected: JobRequirement,
) -> None:
    """Check the 4 set-membership combinations map to the right policy."""
    assert (
        classify_job_requirement(
            job_name=job_name,
            jobs_allowed_to_fail=jobs_allowed_to_fail,
            jobs_allowed_to_be_skipped=jobs_allowed_to_be_skipped,
        )
        == expected
    )


def test_evaluate_jobs_produces_one_verdict_per_job() -> None:
    """Check the whole-matrix aggregate over a small mixed example."""
    jobs: dict[str, object] = {
        'required-job': 'success',
        'failing-but-allowed': 'failure',
        'skipped-but-required': 'skipped',
        'broken-workflow': None,
    }

    verdicts = evaluate_jobs(
        jobs=jobs,
        jobs_allowed_to_fail=frozenset(
            {'failing-but-allowed', 'broken-workflow'},
        ),
        jobs_allowed_to_be_skipped=frozenset(),
    )

    assert verdicts == [
        JobVerdict(
            name='required-job',
            result='success',
            raw_result='success',
            requirement=JobRequirement.REQUIRED,
            acceptable=True,
        ),
        JobVerdict(
            name='failing-but-allowed',
            result='failure',
            raw_result='failure',
            requirement=JobRequirement.ALLOWED_TO_FAIL,
            acceptable=True,
        ),
        JobVerdict(
            name='skipped-but-required',
            result='skipped',
            raw_result='skipped',
            requirement=JobRequirement.REQUIRED,
            acceptable=False,
        ),
        JobVerdict(
            name='broken-workflow',
            result='null',
            raw_result=None,
            requirement=JobRequirement.ALLOWED_TO_FAIL,
            acceptable=False,
        ),
    ]
