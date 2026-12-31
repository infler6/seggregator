# Integrated release readiness

Status: **blocked**. The `design-` review branch contains provisional implementation through P21. No new version, tag, installer or website deployment has been selected or published. The existing public release is v3.19.

## Verified locally

- The local Python 3.12 suite passes with one symlink privilege skip (see the latest run in the review branch).
- `python tools/build_site.py --check` confirms both root HTML files match `site/source.html`.
- Headless Chrome smoke passed for both pages, mobile navigation, reduced motion and download controls. This does not measure a universal frame rate or replace a visible keyboard review.
- The v3.19 installer asset downloads successfully; its 51,433,546 bytes have SHA-256 `7a73e5f3520d325a8ed49941953230a0222457523db30aef12ef3059b947a15a`. The repository setup copy has the same hash and ProductVersion 3.19.
- The Python 3.12 dependency advisory scan reported zero known vulnerabilities on 2026-12-30 UTC.
- [Windows CI run 52846449325](https://github.com/infler6/sorting-machine/actions/runs/52846449325) passed all 61 tests (one symlink-privilege skip), built and launched the installer, and installed the branch build over published v3.19 while retaining seeded settings and history.
- A real Windows junction in either undo path is rejected by the production redirect helper locally and in [Windows run 52932299115](https://github.com/infler6/seggregator/actions/runs/52932299115). That run passed 62 tests (one symlink-privilege skip), installer build, install/launch and the upgrade check.

## Open gates

| Gate | Required evidence |
| --- | --- |
| P04–P16 GUI/failure checks | The task-specific manual and fault checks listed in the [plan](../plan/README.md). A real junction check passes locally; the symlink privilege skip, denied-access and installed GUI checks remain open. |
| P17–P18 deployed website | Verify both public URLs, visible keyboard/mobile behavior, reduced motion and released download bytes after deployment. |
| P19 upgrade | The disposable runner passed a v3.19-to-branch-build install with retained settings/history and startup. Repeat for a distinct next-version candidate before publication. |
| P20 signing | Explicitly deferred by D04 until a publisher, provider and custodian are selected. A future unsigned release must say so accurately. |
| P21 workflow/build | The Windows check workflow passed. Refresh the advisory scan immediately before a future release. |
| P22 candidate identity | Choose the next version, update APP_VERSION, changelog and setup/release copy together, build and verify the candidate, and record rollback/data compatibility. |
| P23 publication | Only after P22 passes: publish tag, installer and checksum; deploy both website URLs; download and compare bytes and install the published artifact. |

## Recovery plan for a future candidate

Keep the v3.19 release assets and website source available. If a new website deployment fails, restore the previous HTML deployment and keep its download link pointed at the still-published v3.19 asset. If a desktop candidate fails, stop distribution and retain the previous installer. Do not assume installing an older executable reverses filesystem moves or database schema changes; use tested backups and inspect state before any downgrade.

The next action is to collect the remaining GUI/browser and fault checks. Publication stays blocked until the gate evidence is recorded.
