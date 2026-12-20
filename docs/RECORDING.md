# UE606 recording plan · target 14:30

Record at 1080p with large terminal text. Each speaker narrates their own section. Display their name when they start. Camera optional. Use a clean clone, test data, a clean browser profile and no visible tokens, documents, private notifications or passwords. Keep the original recordings. The schedule below is a target, not evidence of a recorded run.

## Before recording

- Open the README diagram, the [PR list](https://github.com/SamiSalahovUFAZ/BloodTransport/pulls?q=is%3Apr), [Actions](https://github.com/SamiSalahovUFAZ/BloodTransport/actions), [Render service](https://dashboard.render.com/web/srv-dck4v1afngtc73fn2vf0), [live site](https://medilink-ue606.onrender.com/login) and UptimeRobot. Use a monitor for the exact HTTPS **/login** URL. Confirm it is Up before filming.
- Verify Docker Desktop, Git identity, GitHub push access and the Render rollback menu. Pull the base image before recording. Leave the real build and run in the video.
- Keep a clock with seconds visible for segments 5 and 6. On macOS, a second terminal can show `while true; do date +%T; sleep 1; done`.
- The release service is a disposable demo. It uses temporary storage. Do not use the AlwaysData site or any records belonging to real users for the incident.

## 0 · 00:00 — Sami · introduction

Show team names and the README diagram. “MediLink connects a patient journal with a laboratory workflow. A courier can deliver a sample without seeing the result. We will follow a change from a branch to a live Docker service, then recover from a failed release.”

## 1 · 00:45 — Tamara · PW1 and PW2

Show the branch list, the Files changed tab and commits on PRs 11, 12, 13 and 31. Identify an actual change by each contributor. Show the dispatcher workload and sample registry code. Explain how an approved laboratory receives a sample. Use the real account history and describe who performed each task.

```bash
git fetch origin
git branch -r
git shortlog -sn --no-merges origin/main
git log --graph --oneline -12 origin/main
```

## 2 · 02:05 — Tamara · PW2 and PW5

From the prepared virtual environment run Flask, open /login and a fictional patient's journal. Show /static/dashboard.css as a static asset and /health as JSON. Stop Flask with Control-C. Point out the non-root user, port and Gunicorn command in Dockerfile.

```bash
python -m flask --app src.app run --port 5001
docker build -t medilink:demo .
docker run -d --name ue606-recording -p 127.0.0.1:5002:5000 medilink:demo
curl -fsS http://127.0.0.1:5002/health
```

Refresh the browser on port 5002. Explain that 5002 is the host port and 5000 is the container port.

## 3 · 03:45 — Tunar · PW3

Run `make check PYTHON=python`. In tests/test_transitions.py change the expected value for pending → received from False to True. Run `python -m pytest -q tests/test_transitions.py`. Explain why an unassigned sample cannot be received. Undo that one edit, rerun the test and show a clean `git diff`. Do not commit the failing expectation.

## 4 · 05:05 — Tunar · design patterns

- Show src/app.py calling repository.get and then src/repository.py. “The route is concerned with access and the HTTP response. The repository owns the query and conversion from a database row.”
- Show src/transport_events.py and the call from the repository. “A single handoff has two possible effects. The history subscriber always records it. The incident subscriber only runs its insert when a problem is reported. Sharing a transaction keeps the records consistent.”
- If time allows, show create_app and the separate test database in tests/test_care.py.

## 5 · 06:20 — Sami · PW4, PW6 and PW7 · one continuous take

Start from a clean main branch. Keep the live page visible before the change. Record the following in one take. Speed up waiting only, between 2× and 8×. Never cut or pause.

```bash
git switch main
git pull --ff-only origin main
git switch -c demo/journal-title
```

In src/templates/auth.html change “Your health, in one place.” to “Your visits and results, together.” Save. Show the diff.

```bash
git diff
git add src/templates/auth.html
git commit -m "Clarify what patients can find on the sign-in page"
git push -u origin demo/journal-title
```

Open the PR to main. Show the three running checks and their green results, then merge. Show the merge SHA, Publish container → publish → image tags and digest. Show Render Events and the matching commit with its automatic trigger. Refresh /login to show the new heading. Explain that GHCR publication and the Render build both follow main. Never present a manual deployment as automatic.

## 6 · 10:40 — Kamil · PW8 · one continuous take

Use only the isolated Render demo. Before recording, identify the last healthy deploy and prepare a separate, reviewed PR for a deliberate HTTP failure. Keep it unmerged until the camera is running. Keep /health working so the demonstration can reach the live service. The monitored page must be /login. Show the outage honestly, including unexpected results.

For a controlled service failure, temporarily add the following inside create_app, just before return app. Verify the Render hostname and keep the hostname guard. This is a rehearsal example, not part of the normal application.

```python
    @app.before_request
    def demo_login_outage():
        if request.host == "medilink-ue606.onrender.com" and request.path == "/login":
            app.logger.error("UE606 demo: sign-in unavailable")
            return "Sign-in temporarily unavailable", 503
```

1. Start on a healthy /login and green monitor. Merge the prepared change on camera and show Render deploying it.
2. Refresh /login. Show the HTTP 503 in browser developer tools and the matching log entry in Render. Wait for the real UptimeRobot Down status. Keep the clock visible.
3. In Render Events, choose the previous healthy deploy and Rollback. Show the recovered sign-in page and the monitor when it recovers. Accelerate only waiting time.
4. After recording, revert the failure PR in GitHub, pass CI and merge the repair. Verify the fix is on main before restoring automatic deployments in Render. Confirm the site is healthy and leave it online through grading.

If a step fails, show the actual logs and describe the limitation. Submit on time. Do not splice either continuous segment.

## 7 · 13:45 — Kamil and team · wrap-up

Explain each person's verified work and one lesson. Example: “A green test suite was only part of the evidence. We also needed to check the running version and the page a patient would use.” Finish by 14:30. The hard limit is 15:00.

## Submission

Upload one unlisted YouTube video or a viewable Google Drive file. Replace the README recording note with its link. Copy the same actual chapter times into both the README and video description. Test the public repository, video and Render links in a private window. Submit only the public repository URL by 22 December at 23:59.
