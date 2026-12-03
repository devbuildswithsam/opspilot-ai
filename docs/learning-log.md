# Learning log

Short notes on concepts learned while building OpsPilot AI, one entry per
story. Newest at the bottom.

---

## OPS-2: Repository setup (2026-12-03)

**`.gitignore`** tells Git which files never to track. We list `.env` (and
`.env.*`) there *before* any code exists, so a file with real passwords or API
keys can't be committed by accident, even with `git add .`. The line
`!.env.example` is an exception: the `!` means "track this one anyway".

**`.env` vs `.env.example`:** the app reads settings like database passwords
from environment variables. `.env` holds your real values and stays on your
machine. `.env.example` is committed and lists only the setting *names*, so
anyone cloning the repo knows what to fill in.

**Verify it:** `git check-ignore -v .env` prints the `.gitignore` rule that
ignores the file. If it prints nothing, the file is *not* ignored.

**`.gitattributes` and line endings:** Windows ends lines with CRLF
(`\r\n`), Linux with LF (`\n`). A shell script with CRLF breaks inside a Linux
Docker container. `* text=auto eol=lf` makes Git use LF for text files.

**A repo inside a folder that is already a repo:** this project folder sat
inside a larger Git repo (the whole Desktop). Running `git init` here creates
a separate, *nested* repository. Git commands run inside the project folder
use the project's own repo, and the outer repo simply sees an untracked folder.

**MIT licence:** a permissive open-source licence. Anyone may use, change and
redistribute the code as long as they keep the copyright notice. It also says
the software comes with no warranty.

---

## OPS-3: Team-style Git workflow (2026-12-03)

**Branch:** a separate line of work. You change files on
`chore/OPS-3-git-workflow` while `main` stays untouched, until the PR merges.

**Pull request (PR):** a request to merge a branch into `main`. GitHub shows
the diff, runs checks (CI, from OPS-8), and keeps the discussion. It's the
single gate every change passes through.

**Squash merge:** all commits on the branch are combined into one commit on
`main`. One story becomes one commit, so the history stays readable.

**Linear history:** `main` is a straight line of commits with no "merge
bubbles". Squash merging gives us this automatically.

**Branch protection:** rules GitHub enforces on `main`. Ours: PR required (admins
included, so the owner can't skip it either), linear history, no force-push, no
deletion. A rule written only in a doc can be forgotten. A rule GitHub enforces
can't.

**Conventional Commits:** `type(scope): summary`, e.g.
`feat(OPS-4): add health endpoint`. The type says *what kind* of change it is,
and the scope links it to the Jira story.

**PowerShell vs Bash:** Windows PowerShell 5.1 doesn't support `&&`. Run the
commands on separate lines, or separate them with `;`.
