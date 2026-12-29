# Changelog

## v3.19

- Fixed empty app-created Archives cleanup after undo, even without archived-folder records in the selected session.
- Preserve non-empty and untracked Archives directories, report cleanup failures, and check cancellation before folder restoration.
- Added eight filesystem regression tests. Windows build, installation and launch checks passed.
- Updated the website and setup installer to version 3.19. Older untracked Archives directories remain preserved.

- Organized the source, installer assets, and historical backups.
- Added the Windows build-and-launch check and source, build, and release guides.
- Added a complete clickable file tree to the repository homepage.
- Promoted the project guides and Windows build commands to the repository root.

## v3.18

- Published the [Windows installer, SHA-256 checksum, and source archives](https://github.com/infler6/sorting-machine/releases/tag/v3.18).
- Included folder scanning, a preview of proposed moves, sorting by file type, and Undo History.
