# Security

Please report a vulnerability privately, through
[GitHub's form](https://github.com/chazzawarner/talaria/security/advisories/new), not in a public issue.
Say what it lets someone do, and how to make it happen.

Only the latest commit on `main` is supported.

Two things are by design, and not vulnerabilities:

- Guidance is a plugin, so an installed one runs as ordinary Python with your permissions. Install only
  what you trust.
- Talaria is research code. A plan or a run that is wrong is a bug: please
  [open an issue](https://github.com/chazzawarner/talaria/issues). It must not be relied on to fly anything.

Basilisk, Eigen and MuJoCo are other people's work. If the fault is in one of them, tell its authors too.
