# How to do your part

There are 4 members. Each has 6 small tasks (member 3 has 7 short ones), 5 to 20 minutes each. Your guide is
`docs/memberN.md`, where N is your number (1 to 4). To understand the whole app, read [docs/DESIGN.md](docs/DESIGN.md).
In every command below, replace `N` with your number, `T` with the task number, and `FILE` with the file you changed.

You need Git, Docker (running) and Python 3.11 or newer. On Windows, use Git Bash.

## Steps

**1. Get the project** (once)

```bash
git clone https://github.com/henhananm123-sys/agent-debate-game.git
cd agent-debate-game
```

**2. Make your own branch** (once)

```bash
git checkout -b memberN-tasks
```

The name must start with `member` and your number. GitHub uses it to decide which checks to run.

**3. Do one task**

Open `docs/memberN.md`, go to the file and line, write the missing piece, and delete the `TODO(memberN-taskT)` comment.

**4. Run its check**

```bash
python scripts/check.py mN-tT     # for example: python scripts/check.py m2-t1
```

Run it in the project folder. If `python` is not found, type `py`. Most checks need Docker Desktop to be running.

`FAIL` tells you in one line what is missing. Change the file and run it again until it says `PASS`.

**5. Commit that task**

```bash
git add FILE
git commit -m "memberN task T: what you did"
```

Repeat steps 3 to 5 for each task, so you get one commit per task. Then check them all:

```bash
python scripts/check.py mN
```

**6. Push your branch**

```bash
git push -u origin memberN-tasks
```

**7. Open a pull request**

Open https://github.com/henhananm123-sys/agent-debate-game/pulls, press **New pull request**, choose your branch, and
press **Create pull request**. After a minute or two the page shows one line per task, "Member N, task 1" and so on, each
green or red. Press **Details** on a line to read the reason.

You can open the pull request before you are finished: open tasks stay red, and every `git push` runs the checks again.

**8. Review and merge**

Ask another member to review it, and explain your changes to them. Merge when all lines are green.

## Good to know

- Change only your own files. Then the four pull requests do not conflict, and you can merge them in any order.
- Never commit `.env`. It is ignored by git; check with `git status` before you commit.
- You need to be a collaborator to push: the owner adds you under Settings, Collaborators.
- If somebody else's pull request was merged and you want it too: `git pull origin main`.
- The finished version is in the branch `solution`. Try first, then compare: `git diff origin/main origin/solution -- FILE`.
