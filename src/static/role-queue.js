const id = (name) => document.getElementById(name);
const mode = id("role-board").dataset.mode;
const lab = mode === "laboratory";
const types = JSON.parse(id("role-sample-types").textContent);
const csrf = document.querySelector('meta[name="csrf-token"]').content;
const appRoot = document.querySelector('meta[name="app-root"]')?.content ?? "";
const endpoint = appRoot + "/api/transport-requests";
const dialog = id("role-dialog");
const stages = new Map([
    ["delivered", lab ? "Ready for intake" : "Delivered"],
    ["picked_up", "In transit"],
    ["assigned", "Awaiting pickup"],
    ["pending", "Awaiting assignment"],
    ["received", "Received"],
    ["cancelled", "Cancelled"],
]);
const stageKeys = lab ? ["delivered", "picked_up", "assigned", "pending", "received", "cancelled"]
    : ["assigned", "picked_up", "delivered", "received", "cancelled"];
const priorities = {critical: 0, urgent: 1, standard: 2};
const receiptLabels = {accepted: "Accepted", issue: "Received with issue", partial: "Partial receipt"};
const time = new Intl.DateTimeFormat("en", {dateStyle: "medium", timeStyle: "short"});
let jobs = [];
let visibleJobs = [];
let selectedId = null;
let busy = false;
const handoffDrafts = new Map();

function node(tag, text, className) {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    if (className) el.className = className;
    return el;
}

function action(label, callback, className = "secondary") {
    const el = node("button", label, className);
    el.type = "button";
    el.addEventListener("click", callback);
    el.disabled = busy;
    return el;
}

function stamp(timestamp) {
    if (!timestamp) return "—";
    return time.format(new Date(timestamp.includes("T") ? timestamp : timestamp.replace(" ", "T") + "Z"));
}

function showError(el, message = "") {
    el.hidden = !message;
    el.textContent = message;
}

async function api(path, method = "GET", data) {
    const response = await fetch(path, {
        method, cache: "no-store",
        headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf},
        body: data === undefined ? undefined : JSON.stringify(data),
    });
    if (response.status === 401) location.assign(appRoot + "/login");
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "Could not complete the request.");
    return result;
}

function renderSummary() {
    id("stage-summary").replaceChildren(...stageKeys.map((stage) => {
        const count = jobs.filter((job) => job.status === stage).length;
        const tile = action("", () => {
            id("role-stage").value = id("role-stage").value === stage ? "" : stage;
            render();
        }, "summary-item stage-tile" + (stage === "delivered" ? " complete" : ""));
        tile.setAttribute("aria-pressed", String(id("role-stage").value === stage));
        tile.append(node("span", stages.get(stage)), node("strong", String(count)));
        return tile;
    }));
}

function isOverdue(job, now = Date.now()) {
    const active = lab ? !["received", "cancelled", "delivered"].includes(job.status)
        : ["assigned", "picked_up"].includes(job.status);
    return active && Boolean(job.due_at) && Date.parse(job.due_at) < now;
}

function renderCard(job) {
    const card = node("article", "", "role-card");
    const heading = node("div", "", "role-card-heading");
    heading.append(node("h3", job.sample_code), node("span", types[job.sample_type] || "Unspecified", "sample-label"));
    const stage = node("span", stages.get(job.status), "status");
    stage.dataset.status = job.status;
    card.append(heading, node("p", job.origin + " → " + job.destination, "muted"), stage);
    const facts = node("dl", "", "role-facts");
    const addFact = (label, value) => facts.append(node("dt", label), node("dd", value));
    addFact("Priority", (job.priority || "standard").replace(/^\w/, (s) => s.toUpperCase()));
    addFact("Deadline", stamp(job.due_at));
    if (job.pickup_at) addFact("Scheduled pickup", stamp(job.pickup_at));
    addFact("Containers", String(job.container_count));
    if (isOverdue(job)) {
        addFact("Schedule", "Overdue");
    }
    if (lab) addFact("Courier", job.courier_name || "Unassigned");
    if (job.open_incidents) addFact("Open issues", String(job.open_incidents));
    if (job.receipt_condition) addFact("Receipt", receiptLabels[job.receipt_condition]);
    if (job.received_count != null) addFact("Containers accepted", String(job.received_count));
    card.append(facts);
    const actions = node("div", "", "row-actions");
    if (!lab && job.status === "assigned") actions.append(action("Mark as picked up", () => openDetails(job, true), ""));
    if (!lab && job.status === "picked_up") actions.append(action("Mark as delivered", () => openDetails(job, true), ""));
    const view = action(lab && job.status === "delivered" ? "Review intake" : "View details", () => openDetails(job));
    actions.append(view);
    if (lab && job.receipt_condition === "accepted") {
        const link = node("a", "Publish result");
        link.href = appRoot + "/results?sample=" + encodeURIComponent(job.id);
        actions.append(link);
    }
    card.append(actions);
    return card;
}

function localPickupDay(timestamp) {
    if (!timestamp) return "";
    const date = new Date(timestamp);
    if (Number.isNaN(date.getTime())) return "";
    return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"),
        String(date.getDate()).padStart(2, "0")].join("-");
}

function render() {
    renderSummary();
    const query = id("role-search").value.trim().toLowerCase();
    const stage = id("role-stage").value;
    const type = id("role-type").value;
    const condition = id("role-condition")?.value;
    const priority = id("role-priority")?.value;
    const followUpOnly = id("role-follow-up")?.value === "follow-up";
    const overdueOnly = id("role-deadline")?.value === "overdue";
    const pickupDay = id("role-pickup-day")?.value;
    const now = Date.now();
    const visible = jobs.filter((job) => (
        (!query || [job.sample_code, job.origin, job.destination].some((value) => value.toLowerCase().includes(query)))
        && (!stage || job.status === stage) && (!type || job.sample_type === type)
        && (!condition || job.receipt_condition === condition) && (!priority || job.priority === priority)
        && (!overdueOnly || isOverdue(job, now))
        && (!pickupDay || localPickupDay(job.pickup_at) === pickupDay)
        && (!followUpOnly || job.receipt_condition === "partial" || job.open_incidents > 0)
    )).sort((a, b) => (
        stageKeys.indexOf(a.status) - stageKeys.indexOf(b.status)
        || (priorities[a.priority] ?? 2) - (priorities[b.priority] ?? 2)
        || (a.due_at ? Date.parse(a.due_at) : Infinity) - (b.due_at ? Date.parse(b.due_at) : Infinity)
    ));
    visibleJobs = visible;
    const exportButton = id("role-export");
    if (exportButton) exportButton.disabled = visibleJobs.length === 0;
    if (lab) renderIntakeTotals(visible);
    id("role-feedback").textContent = visible.length + " of " + jobs.length + (lab ? " samples" : " assignments");
    id("role-cards").replaceChildren(...(visible.length ? visible.map(renderCard) : [
        node("p", jobs.length ? "No records match these filters." : (lab ? "No samples are addressed to your laboratory yet." : "No transports have been assigned to you yet."), "queue-message muted")
    ]));
}

function renderIntakeTotals(visible) {
    let waiting = 0;
    let accepted = 0;
    let partial = 0;
    let issue = 0;
    for (const job of visible) {
        if (job.status === "delivered") waiting += 1;
        if (job.receipt_condition === "accepted") accepted += 1;
        if (job.receipt_condition === "partial") partial += 1;
        if (job.receipt_condition === "issue") issue += 1;
    }
    id("intake-totals").textContent = [
        waiting + " ready for intake",
        accepted + " accepted",
        partial + " partial",
        issue + " received with issue",
    ].join(" · ");
}

function encodeQueueCsv(rows) {
    return rows.map((row) => row.map((value) => {
        const raw = String(value ?? "");
        const safe = /^\s*[=+\-@]|^[\t\r\n]/.test(raw) ? "'" + raw : raw;
        return '"' + safe.replaceAll('"', '""') + '"';
    }).join(",")).join("\r\n");
}

function courierQueueCsv(records) {
    return encodeQueueCsv([
        ["Sample code", "Pickup location", "Delivery location", "Stage", "Scheduled pickup (UTC)",
            "Deadline (UTC)", "Planned containers", "Collected containers"],
        ...records.map((job) => [
            job.sample_code, job.origin, job.destination, stages.get(job.status), job.pickup_at,
            job.due_at, job.container_count, job.picked_up_count,
        ]),
    ]);
}

function laboratoryQueueCsv(records) {
    return encodeQueueCsv([
        ["Sample code", "Sample type", "Origin", "Laboratory", "Stage", "Receipt outcome",
            "Planned containers", "Collected containers", "Accepted containers", "Open issues"],
        ...records.map((job) => [
            job.sample_code, types[job.sample_type], job.origin, job.destination, stages.get(job.status),
            receiptLabels[job.receipt_condition], job.container_count, job.picked_up_count,
            job.received_count, job.open_incidents,
        ]),
    ]);
}

function downloadRoleCsv(csv, filename) {
    const url = URL.createObjectURL(new Blob([csv], {type: "text/csv;charset=utf-8"}));
    const link = node("a");
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function refresh() {
    jobs = (await api(endpoint)).requests;
    render();
}

function setBusy(value) {
    busy = value;
    document.querySelectorAll("#role-board button, #role-dialog button").forEach((button) => { button.disabled = value; });
}

async function perform(work, error) {
    if (busy) return;
    setBusy(true);
    showError(error);
    try {
        await work();
    } catch (failure) {
        showError(error, failure.message);
    } finally {
        setBusy(false);
    }
}

function updatePickupCount(form) {
    const job = jobs.find((item) => item.id === selectedId);
    const field = form.elements.picked_up_count;
    const note = form.elements.note;
    const summary = id("pickup-count-summary");
    const pickup = job?.status === "assigned";
    const entered = field.valueAsNumber;
    const validCount = pickup && field.validity.valid;
    const mismatch = validCount && entered !== job.container_count;

    summary.hidden = !pickup;
    note.required = mismatch;
    note.setCustomValidity(mismatch && !note.value.trim() ? "Explain why the pickup count differs from the plan." : "");
    if (pickup) {
        const actual = validCount ? entered : "—";
        const instruction = mismatch ? " Add a handoff note explaining the difference." : "";
        summary.textContent = "Planned: " + job.container_count + " · Entered: " + actual + "." + instruction;
    }
}

function updateReceiptCount(form) {
    const job = jobs.find((item) => item.id === selectedId);
    if (!job || job.status !== "delivered") return;
    const expected = job.picked_up_count ?? job.container_count;
    const count = form.elements.received_count;
    const accepted = count.valueAsNumber;
    const condition = form.elements.condition.value;
    const note = form.elements.note;
    count.max = expected;
    const mismatch = condition === "accepted" && accepted !== expected;
    const invalidPartial = condition === "partial" && !(accepted > 0 && accepted < expected);
    const hint = mismatch ? "For a count difference, choose partial receipt or received with issue."
        : invalidPartial ? "Partial receipt requires at least one, but fewer than all collected containers."
            : "";
    count.setCustomValidity(hint);
    note.required = condition !== "accepted";
    note.setCustomValidity(note.required && !note.value.trim() ? "Enter a receipt note explaining the issue." : "");
    id("receipt-count-summary").textContent = "Collected: " + expected + " · Accepted: "
        + (Number.isNaN(accepted) ? "—" : accepted) + "." + (hint ? " " + hint : "");
}

async function loadDetails() {
    const job = jobs.find((item) => item.id === selectedId);
    if (!job) return;
    id("role-dialog-title").textContent = "Sample " + job.sample_code;
    id("role-manifest").href = appRoot + "/samples/shipments/" + encodeURIComponent(job.id);
    const description = [types[job.sample_type], job.origin + " → " + job.destination, stages.get(job.status)];
    if (job.receipt_note) description.push("Receipt note: " + job.receipt_note);
    id("role-dialog-description").textContent = description.filter(Boolean).join(" · ");
    const plan = [
        ["Containers", String(job.container_count)],
        ["Collected at pickup", job.picked_up_count == null ? "" : String(job.picked_up_count)],
        ["Accepted at receipt", job.received_count == null ? "" : String(job.received_count)],
        ["Scheduled pickup", stamp(job.pickup_at)],
        ["Delivery deadline", stamp(job.due_at)],
        ["Pickup contact", job.pickup_contact],
        ["Delivery contact", job.delivery_contact],
        ["Handoff instructions", job.instructions],
    ];
    id("role-plan").replaceChildren(...plan.filter(([, value]) => value).flatMap(([label, value]) => [
        node("dt", label), node("dd", value),
    ]));
    if (lab) {
        const form = id("receipt-form");
        form.hidden = job.status !== "delivered";
        const expected = job.picked_up_count ?? job.container_count;
        form.elements.received_count.max = expected;
        if (job.status === "delivered" && !form.elements.received_count.value) form.elements.received_count.value = expected;
        updateReceiptCount(form);
    }
    else {
        id("handoff-form").hidden = !["assigned", "picked_up"].includes(job.status);
        const pickup = job.status === "assigned";
        const count = id("handoff-form").elements.picked_up_count;
        id("pickup-count-field").hidden = !pickup;
        count.disabled = !pickup;
        count.required = pickup;
        if (pickup && !count.value) count.value = job.container_count;
        updatePickupCount(id("handoff-form"));
        id("handoff-submit").textContent = job.status === "assigned" ? "Confirm pickup" : "Confirm delivery";
    }
    const data = await api(endpoint + "/" + job.id + "/history");
    id("role-history").replaceChildren(...(data.history.length ? data.history.map((event) => {
        const item = node("li");
        item.append(node("strong", stages.get(event.status)), node("span", event.actor + " · " + stamp(event.changed_at), "muted"));
        if (event.note) item.append(node("p", event.note));
        return item;
    }) : [node("li", "No handoffs recorded yet.")]));
    id("role-issues").replaceChildren(...(data.incidents.length ? data.incidents.map((issue) => {
        const item = node("li");
        item.append(node("p", issue.description), node("span", issue.reported_by + " · " + stamp(issue.reported_at), "muted"));
        if (issue.resolved_at) item.append(node("span", "Resolved by " + issue.resolved_by, "resolution"));
        return item;
    }) : [node("li", "No issues reported.")]));
}

function openDetails(job, focusHandoff = false) {
    selectedId = job.id;
    id("role-history").replaceChildren();
    id("role-issues").replaceChildren();
    id("role-issue-form").reset();
    if (lab) {
        id("receipt-form").reset();
    } else {
        const form = id("handoff-form");
        form.reset();
        const draft = handoffDrafts.get(job.id);
        if (draft?.status === job.status) form.elements.note.value = draft.note;
    }
    dialog.showModal();
    perform(async () => {
        await loadDetails();
        if (focusHandoff) id("handoff-form").elements.note.focus();
    }, id("role-dialog-error"));
}

for (const stage of stageKeys) {
    const option = node("option", stages.get(stage));
    option.value = stage;
    id("role-stage").append(option);
}
id("role-search").addEventListener("input", render);
for (const name of ["role-stage", "role-type", "role-condition", "role-priority", "role-deadline", "role-follow-up", "role-pickup-day"]) id(name)?.addEventListener("change", render);
id("role-refresh").addEventListener("click", () => perform(refresh, id("role-error")));
id("role-close").addEventListener("click", () => dialog.close());
id("role-export")?.addEventListener("click", () => {
    if (!visibleJobs.length) return;
    const csv = lab ? laboratoryQueueCsv(visibleJobs) : courierQueueCsv(visibleJobs);
    downloadRoleCsv(csv, lab ? "laboratory-intake.csv" : "courier-assignments.csv");
});
dialog.addEventListener("cancel", (event) => { if (busy) event.preventDefault(); });
id("role-issue-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    perform(async () => {
        await api(endpoint + "/" + selectedId + "/incidents", "POST", data);
        form.reset();
        await refresh();
        await loadDetails();
    }, id("role-dialog-error"));
});
if (lab) {
    const form = id("receipt-form");
    form.elements.condition.addEventListener("change", () => updateReceiptCount(form));
    for (const name of ["received_count", "note"]) {
        form.elements[name].addEventListener("input", () => updateReceiptCount(form));
    }
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        const data = Object.fromEntries(new FormData(form));
        const job = jobs.find((item) => item.id === selectedId);
        data.received_count = Number(data.received_count);
        data.revision = job.revision;
        perform(async () => {
            await api(endpoint + "/" + selectedId + "/receipt", "POST", data);
            form.reset();
            await refresh();
            await loadDetails();
        }, id("role-dialog-error"));
    });
} else {
    const form = id("handoff-form");
    for (const name of ["picked_up_count", "note"]) {
        form.elements[name].addEventListener("input", () => updatePickupCount(form));
    }
    form.elements.note.addEventListener("input", () => {
        const job = jobs.find((item) => item.id === selectedId);
        if (!job) return;
        const note = form.elements.note.value;
        if (note) handoffDrafts.set(job.id, {status: job.status, note});
        else handoffDrafts.delete(job.id);
    });
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        const job = jobs.find((item) => item.id === selectedId);
        const status = job.status === "assigned" ? "picked_up" : "delivered";
        perform(async () => {
            await api(endpoint + "/" + job.id + "/status", "PATCH", {
                status, note: form.elements.note.value, revision: job.revision,
                ...(status === "picked_up" ? {picked_up_count: Number(form.elements.picked_up_count.value)} : {}),
            });
            form.reset();
            handoffDrafts.delete(job.id);
            await refresh();
            dialog.close();
        }, id("role-dialog-error"));
    });
}
perform(refresh, id("role-error"));
