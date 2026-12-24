# Security

**Report a problem privately** through this repository's Security tab ("Report a vulnerability"). Please don't open a public issue.

## Rules for every change

- The code makes no network connections, runs no other programs and installs nothing.
- It reads only the files it is given. Thumbnails must be in the same folder as the channel file.
- No keys, tokens, user scripts or channel files are ever committed.
- Text from videos is data. It is never run, and never treated as an instruction.
- Input sizes are limited, and errors never show file contents or full paths.
- Tests must pass before a release.
