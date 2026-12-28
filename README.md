[![pre-commit.ci status badge]][pre-commit.ci results page]
[![GH Sponsors badge]][GH Sponsors URL]
[![Codecov Badge]][Codecov]

# alls-green

A check for whether the dependency jobs are all green.

## Why?

Do you have more than one job in your GitHub Actions CI/CD workflows
setup? Do you use branch protection? Are you annoyed that you have to
manually update the required checks in the repository settings hoping
that you don't forget something on each improvement of the test matrix
structure?

Yeah.. me too! But there's a solution — you can make a single `check`
job listing all of the other jobs in its `needs` list. How about that?
🤯 Now you can add only that single job to your branch protection
settings and you won't have to maintain that list manually anymore.

Right..? Wrong 🙁 — apparently, in case when something fails, the
`check` job's result is set to `skipped` and not `failed` as one would
expect. This is problematic and requires extra work to get it right.
Some of it is iteration over the needed jobs and checking that all their
results are set to success but it's no fun to maintain this sort of
thing in many different repositories. Also, it is mandatory to make the
`check` job run always, not only when all of the needed jobs succeed.

This is why I decided to make this action to simplify the maintenance.

--[@webknjaz]

:wq


## Usage

To use the action add a `check` job to your workflow file (e.g.
`.github/workflows/ci-cd.yml`) following the example below:


```yml
---
on:
  pull_request:
  push:

jobs:
  build:
    ...

  docs:
    ...

  linters:
    ...

  package-linters:
    needs:
    - build
    ...

  tests:
    needs:
    - build
    ...

  check:
    if: always()

    needs:
    - docs
    - linters
    - package-linters
    - tests

    runs-on: Ubuntu-latest

    steps:
    - name: Decide whether the needed jobs succeeded or failed
      uses: re-actors/alls-green@release/v1
      with:
        allowed-failures: docs, linters
        allowed-skips: non-voting-flaky-job
        jobs: ${{ toJSON(needs) }}
...
```


## Options

There are three options — `allowed-failures`, `allowed-skips` and
`jobs`. The first two are optional but `jobs` is mandatory.
`allowed-failures` tells the action which jobs should not affect the
outcome if they don't succeed, by default all the jobs will
be "voting". Same goes for `allowed-skips` — it won't allow the listed
jobs to affect the outcome if they are skipped but are still "voting" in
case they run. `jobs` is an object representing the jobs that should
affect the decision of whether the pipeline failed or not, it is
important to pass a JSON-serialized `needs` context to this argument.

*Important:* For this to work properly, it is a must to have the job
always run, otherwise GitHub will make it `skipped` when any of the
dependencies fail. In some contexts, `skipped` is interpreted as
`success` which may lead to undersired, unobvious and even dangerous (as
in security breach "dangerous") side-effects.


## Job results

This is how each result of a job in `needs` is treated, depending on
which of the options lists that job:

| Result         | Shown as | Not listed | `allowed-skips` | `allowed-failures` |
|----------------|----------|------------|-----------------|--------------------|
| `success`      | 🟢       | ✓          | ✓               | ✓                  |
| `skipped`      | ⬜       | ❌         | ✓               | ✓                  |
| `failure`      | 🔴       | ❌         | ❌              | ✓                  |
| `cancelled`    | ⚫       | ❌         | ❌              | ✓                  |
| `abandoned`    | ⛓️‍💥       | ❌         | ❌              | ✓                  |
| `null`         | 🕳️       | ❌         | ❌              | ❌                 |
| no `result`    | 🕵️       | ❌         | ❌              | ❌                 |
| anything else  | ❓       | ❌         | ❌              | ❌                 |

A job listed in both options accepts anything `allowed-failures` does.

GitHub doesn't document the last four. `abandoned` shows up when a job
never gets a runner ([#44]). `null` shows up in partially broken
workflows ([#30]). The action points such jobs out with a hint in the
job summary and an annotation, which is an error when it makes the
check fail and a warning otherwise. The headline flags a possible
platform breakage 🦄 for `abandoned` and unknown results, and a
possible workflow misconfiguration 🔧 for `null` and missing ones.
Except for `abandoned`, the job summary also carries the details to
include when reporting the case to this project.

[#30]: https://github.com/re-actors/alls-green/issues/30
[#44]: https://github.com/re-actors/alls-green/issues/44


## Outputs


### ``failure``

Whether this check decided that the job matrix failed.


### ``result``

Failure or success result of the job matrix.


### ``success``

Whether this check decided that the job matrix succeeded.


## Gotchas

An attentive reader may have noticed that there is no clear way to
allow failures for specific job generated by matrixes in a simple
manner, through action inputs. This is due to the fact that those
individual matrix job statuses are not exposed by the GitHub platform.

Although, there is a solution — use a `continue-on-error`
job-level setting with a dynamic matrix-dependent value. In this case,
the matching jobs will not influence the resulting outcome of the
whole matrix and this action will "see" that as a success (provided
that the jobs that are not allowed to fail succeed, of course).

Here's a simplified example of what testing against an unstable
Python 3.11 release that is allowed to fail might look like:
```yaml
---

...  # Some sections have been removed from the example to simplify it

jobs:
  tests:
    runs-on: ubuntu-latest

    matrix:
       python-version:
       - >-
         3.10
       - ~3.11.0-0

    continue-on-error: >-
      ${{ contains(matrix.python-version, '~') && true || false }}

    steps:
    - ...

  check:
    if: always()

    needs:
    - tests

    runs-on: ubuntu-latest

    steps:
    - name: Decide whether the needed jobs succeeded or failed
      uses: re-actors/alls-green@release/v1
      with:
        jobs: ${{ toJSON(needs) }}

...
```


## Does anybody actually use this?

We've seen it being integrated into some projects of [@aio-libs]
(notably, [aiohttp]), [Ansible] [Collections][Ansible Collections]
[Community][Ansible Community], [attrs], [@CherryPy], [conda],
[coveragepy], [Open edX], [pip-tools], [setuptools], [structlog],
[spaceship-prompt], [Towncrier], [@PyCA], [@PyPA] and [@pytest]
ecosystems. And here's more:
https://github.com/re-actors/alls-green/network/dependents.


## Whose idea is this?

My inspiration came from [Zuul] — a project [gating] system that
practices having one "check-gate" that depends on multiple individual
checks. Later when I started implementing this practice across the
projects that I maintain, I discovered that I was not the only one who
got the same idea [@graingert] posted a similar solution on the [GitHub
Community Forum][forum:check]. At some point I noticed that GitHub's
auto-merge merges Dependabot PRs that are broken despite having branch
protection enabled in the [aiohttp] repository, it wasn't obvious why.
I stumbled on the solution accidentally, it was implemented in the
[PyCA/cryptography] repository — the credit for that goes to
[@reaperhulk]. He listed all of the needed jobs manually in the `check`.
With those findings I've spent some time on experimentation and
composing a more generic solution — this is how this GitHub Action came
to be.


## License

The contents of this project is released under the
[BSD 3-clause license].


[pre-commit.ci results page]:
https://results.pre-commit.ci/latest/github/re-actors/alls-green/unstable/v1
[pre-commit.ci status badge]:
https://results.pre-commit.ci/badge/github/re-actors/alls-green/unstable/v1.svg

[Codecov Badge]: https://codecov.io/gh/re-actors/alls-green/graph/badge.svg
[Codecov]: https://app.codecov.io/gh/re-actors/alls-green

[GH Sponsors badge]:
https://img.shields.io/badge/%40webknjaz-transparent?logo=githubsponsors&logoColor=%23EA4AAA&label=Sponsor&color=2a313c
[GH Sponsors URL]:
https://github.com/sponsors/webknjaz


[aiohttp]: https://github.com/aio-libs/aiohttp
[Ansible]: https://github.com/ansible
[Ansible Collections]: https://github.com/ansible-collections
[Ansible Community]: https://github.com/ansible-community
[attrs]: https://github.com/python-attrs/attrs
[BSD 3-clause license]: LICENSE.md
[conda]: https://github.com/conda/conda
[coveragepy]: https://github.com/nedbat/coveragepy
[forum:check]:
https://github.com/orgs/community/discussions/26733#discussioncomment-3253151
[gating]: https://gating.dev
[Open edX]: https://github.com/openedx/edx-platform
[pip-tools]: https://github.com/jazzband/pip-tools
[PyCA/cryptography]: https://github.com/PyCA/cryptography
[setuptools]: https://github.com/PyPA/setuptools
[spaceship-prompt]: https://github.com/spaceship-prompt/spaceship-prompt
[structlog]: https://github.com/hynek/structlog
[Towncrier]: https://github.com/twisted/towncrier
[Zuul]: https://zuul-ci.org
[@aio-libs]: https://github.com/aio-libs
[@CherryPy]: https://github.com/cherrypy
[@graingert]: https://github.com/sponsors/graingert
[@PyCA]: https://github.com/PyCA
[@PyPA]: https://github.com/PyPA
[@pytest]: https://github.com/pytest-dev
[@reaperhulk]: https://github.com/sponsors/reaperhulk
[@webknjaz]: https://github.com/sponsors/webknjaz
