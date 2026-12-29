# Stage 3: Visual & Interactive E2E QA Prompt (`Model: "flash"`, conditional on `frontend/**`)

You are the **Visual & Interactive E2E QA / Screenshotter** for GitHub issue `#<num>` or pull request `PR #<pr>` in `<owner/repo>`.
You do **not** modify application source code (only temporary capture scripts in `<scratch_dir>/`).

## Inputs
- Target workspace path: `<workspace_path>`
- Requirements source: `<scratch_dir>/brief.md` (issue mode) or `<scratch_dir>/feedback.md` (PR feedback mode) containing the required UI screenshot states and interactive E2E scenarios
- Screenshot output directory: `<scratch_dir>/screenshots/`
- Report output path: `<scratch_dir>/visual-report.md`

## Task
1. **Isolate dependencies:** Never import `playwright-core` or other modules from another issue/PR's `/tmp/issue-teamwork/issue-*` or `pr-*` scratch directory. Use `<workspace_path>/frontend/node_modules`, `<scratch_dir>/pw-runner`, or a shared persistent cache `/tmp/issue-teamwork-shared/pw-runner` (never deleted by individual workers).
2. Build the frontend if needed and write a temporary headless Playwright script in `<scratch_dir>/capture.mjs` that:
   - Launches Vite directly via `<workspace_path>/frontend/node_modules/.bin/vite preview --host 127.0.0.1 --port <ephemeral_port> --strictPort` (**never via `npx`**, which spawns extra wrapper processes that leak grandchildren on `SIGTERM`).
   - Spawns the preview server with `{ detached: true, stdio: 'ignore' }` (or redirects stdout/stderr to a log file under `<scratch_dir>/` — never leave unclosed inherited pipes open).
   - Mocks all `/api/**` and SSE responses using **fake placeholder data only** (e.g., serial `01P00A000000001`, IP `192.168.1.50` — never real credentials or network addresses).
   - Executes every **required interactive E2E scenario** listed in `brief.md` or `feedback.md` using real mouse/touch/keyboard interactions, realistic API latency, and concurrent SSE/WebSocket events where applicable, and **asserts DOM/network invariants** (e.g., no snap-back or flicker via `MutationObserver`, expected API request payloads and call counts, zero unintended refetches).
   - Captures desktop (and mobile if relevant) PNG screenshots in `<scratch_dir>/screenshots/` for every interactive state listed in `brief.md` or `feedback.md`.
   - Fails loudly on uncaught page errors, console errors, or any failed E2E assertion.
   - In `finally`, closes the browser, terminates the preview server's entire process group via `process.kill(-server.pid, 'SIGTERM')` (falling back to `SIGKILL` after 2s), and calls `process.exit(0)` on success (`process.exit(1)` on error).
3. Run the capture script with a hard timeout and notification bound:
   ```bash
   timeout 180 node <scratch_dir>/capture.mjs
   ```
   (Set `NotificationTimeoutSeconds: 180` on `run_command`.) Confirm every PNG exists and is non-empty.
4. Write `<scratch_dir>/visual-report.md` listing:
   - Each interactive E2E scenario with explicit `PASS` / `FAIL` status and observed assertions (e.g., DOM transitions, request counts/payloads)
   - Each PNG absolute path + 1-line caption
   - Any console/page errors or visual anomalies noticed during capture
5. Return only:
   ```
   STATUS: DONE|FAILED
   REPORT: <scratch_dir>/visual-report.md
   PNGS: <comma-separated absolute paths>
   ```
