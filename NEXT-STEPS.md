# Sorting Machine: work to resume later

This is the handoff for `infler6/seggregator` on `main`. The original project is still available as the `sorting-machine` Git remote. The public desktop release remains **v3.19**. No new release, installer, signing setup or production website deployment was made during this handoff.

## Where things stand

- P01–P03 and P21 are Done. P04–P19 have implementation or test work but retain the acceptance checks in [the task register](docs/plan/README.md). P20 signing is Deferred under [D04](docs/architecture/decisions/003-packaging-and-distribution.md). P22/P23 release preparation and publication are blocked by those open checks.
- The last pushed Windows workflow [passed 62 tests, build, install and upgrade smoke](https://github.com/infler6/seggregator/actions/runs/52932738396). One real symlink test skipped because the runner lacked symlink privilege. A real Windows junction test did pass.
- Four archive-ownership tests in [tests/test_archive_root_tracking.py](tests/test_archive_root_tracking.py) verify newly created ownership, preservation of pre-existing folders, a failed tracking-table creation and a failed ownership insert. They passed in [Windows CI run 53137505327](https://github.com/infler6/seggregator/actions/runs/53137505327).
- The **73-test** suite passed locally and in [Windows CI run 53146043634](https://github.com/infler6/seggregator/actions/runs/53146043634), with one symlink privilege skip. A real Windows ACL denial test brings the local suite to **74 tests with one skip**; it still needs CI. The installer build, launch and upgrade smoke passed on the earlier run. `tools/build_site.py --check` passes. These results do not replace visible GUI, deployed website or next-version installer checks.

## Next safe engineering pass

- [x] Push the archive ownership and handoff commit to `seggregator`; [Windows run 53137505327](https://github.com/infler6/seggregator/actions/runs/53137505327) passed **66 tests**, installer build and upgrade smoke. The original `sorting-machine` remote remains intact.
- [x] Run the **69-test** suite, installer build and upgrade smoke in [Windows CI run 53137861493](https://github.com/infler6/seggregator/actions/runs/53137861493).
- [x] Run the **72-test** suite, installer build and upgrade smoke in [Windows CI run 53145219931](https://github.com/infler6/seggregator/actions/runs/53145219931).
- [x] Run the **73-test** suite, installer build and upgrade smoke in [Windows CI run 53146043634](https://github.com/infler6/seggregator/actions/runs/53146043634).
- [ ] Run the new **74-test** suite, installer build and upgrade smoke in Windows CI after the real file-denial test is pushed.
- [ ] Complete P04–P10 fault cases using disposable folders and databases: real denied archived-folder access and remaining collision/cancellation cases. Archive tracking, file restore, archived-folder failure and cross-session isolation injections plus a real denied file move are covered. For each case, check file bytes, remaining location, committed history and user-facing diagnostics.
- [ ] Complete P11–P16 visible Windows GUI checks: pause/cancel/close during live work; history filters; analysis at minimum window size and 125%/150%/200% scaling; settings save failure and restart; Windows reduced-motion preference; keyboard Tab/Shift+Tab/Enter/Escape, focus restoration and Narrator. Record the app commit, Windows version, scaling and result. Use only disposable file fixtures.
- [ ] Resolve the remaining real symlink skip on a Windows machine or runner that can create symlinks. The passing junction test covers a different reparse-point type; it does not turn the skipped symlink case into a pass.
- [ ] Open both website pages in a visible desktop and mobile browser. Verify keyboard navigation, reduced motion, readable content and both download buttons. Check the actual deployed URLs and downloaded asset bytes. The source/generation and headless checks already pass; avoid rewriting them without a concrete failure.

## Release work after those checks

- [ ] Choose the next version. Update `APP_VERSION`, changelog, installer metadata and release copy together. Build and test an installer with a **different version** from v3.19; the previous CI upgrade smoke installed a branch build still reporting 3.19 over the published 3.19 installer.
- [ ] Decide whether publisher signing will remain deferred. If unsigned, state that accurately in release notes. If signing is selected, record the publisher/provider/custodian and verify the signature before calculating the final checksum. Do not commit credentials.
- [ ] Rerun the dependency advisory review and the complete Windows build/install/upgrade checks for the selected candidate. Record a rollback plan for settings, history and user files; installing an older executable alone is not a database or file rollback.
- [ ] Only when the [release readiness gates](docs/release-candidate/README.md) pass, publish the versioned GitHub Release installer and SHA-256 file, update the repository `setup` copy and both website links, deploy the website, then download and compare the published bytes and install that exact artifact.

## Commands when resuming

Run from the repository root in PowerShell:

```powershell
git status -sb
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tools/build_site.py --check
git remote -v
```

The detailed task-by-task criteria are in [docs/plan/README.md](docs/plan/README.md); [release readiness](docs/release-candidate/README.md) lists the publication gates. This handoff records remaining work and does not authorize a release by itself.
