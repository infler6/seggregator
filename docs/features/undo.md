# Feature: Session undo

## Status
Existing. All implementation steps below are Proposed later work. Existing status refers to observed baseline behavior, not completion of the proposed steps. No application code changed in Stage 6.

## User outcome
Choose a session, review confirmation and undo.

## Scope
Covers session undo in the current product. Accounts, cloud synchronization and automatic updating are excluded unless explicitly identified as later decisions.

## Dependencies
History; archive ownership; operation controls; undo path-validation parity. See [architecture](../architecture/README.md), [design](../design/README.md), [database](../database/README.md) and [security](../auth-and-security/README.md).

## User flow
Choose a session, review confirmation and undo. Restore archived directories first, then files. Collisions preserve remaining items; cancellation preserves completed restorations.

## UI requirements
Follow the screen, dialog, keyboard and status rules in the [design guide](../design/README.md). Show loading, empty, partial, cancelled and failure states only where applicable. Preserve focus when results update and expose full paths through details.

## Data and interfaces
sorting_history.undone, archived_folders.restored and undo_problems.

Existing extension points: undo_session, ReverseSortWorker.run, restore_archived_folders. Desktop symbols are in [src/sorting_machine.py](../../src/sorting_machine.py); distribution and website paths are listed in the [audit](../audit/README.md). No new API, IPC contract or schema is approved by this guide.

## Permissions
Desktop operations run under the current OS user's permissions. Filesystem-changing actions require confirmation and worker-side validation. Website visitors receive public content only. Release publication requires maintainer/workflow authorization. Apply the operation-specific [access matrix](../auth-and-security/README.md#access-matrix-and-enforcement).

## Implementation steps
1. Add consistent ancestor/reparse validation to the later implementation plan, with compatibility review.
2. Exercise current missing-file, occupied-path and database-failure branches using copies.
3. Verify repeated/partial undo updates only outstanding records.
4. Check session selection and confirmation against the exact batch ID.

## Acceptance criteria
- Selecting a card does not execute undo.
- Other sessions remain intact.
- Restored counts match committed rows.
- Unresolved items retain recoverable locations.

## Verification
The P05/P06 suite tests unsafe-path rejection without moving a file and cancellation after one restoration while the next remains outstanding. The path guard test executes the production reparse-point helper and rejects a real Windows junction in both source and target ancestors locally and in [Windows run 52932299115](https://github.com/infler6/seggregator/actions/runs/52932299115). File restore failure tests passed in [Windows run 53137861493](https://github.com/infler6/seggregator/actions/runs/53137861493). Archived-folder tests inject a denied move, a history update failure and a second failure while compensating. The last case preserves the folder at its original path while history remains pending, and history refresh shows “Folders need review” after restart. A two-session test verifies that undoing one batch leaves another batch's file, folder and history untouched, then clears shared Archives warnings after both are restored. All 73 tests, installer build and upgrade smoke passed in [Windows run 53146043634](https://github.com/infler6/seggregator/actions/runs/53146043634). A new local Windows ACL test denies delete access on a disposable sorted file, checks that Undo preserves its bytes/history and records a permission problem, then removes the deny rule. That test needs CI; real denied archived-folder access and installed-app behavior remain open. A real symlink case still skips because this account lacks symlink privilege.

The existing filesystem suite runs from repository root with `python -m unittest discover -s tests -v`. It covers only the cases described in [the test source](../../tests/test_archive_cleanup.py). A pass is not evidence that all acceptance criteria in this guide are satisfied. GUI checks require a configured desktop development environment.

## Release and recovery
History describes file locations but cannot make filesystem/SQL operations atomic. Retain failed records and avoid blind retries after external changes.

