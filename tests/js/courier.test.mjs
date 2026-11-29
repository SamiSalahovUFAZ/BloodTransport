import assert from "node:assert/strict";
import test from "node:test";
import {job, roleHarness} from "./role-harness.mjs";

test("courier overdue filter shows active work and excludes delivered requests", () => {
    const {get, role} = roleHarness("courier");
    role.setJobs([
        job("Late", {due_at: "2000-01-01T10:00:00Z"}),
        job("Delivered", {status: "delivered", due_at: "2000-01-01T10:00:00Z"}),
        job("No deadline", {status: "picked_up"}),
    ]);
    get("role-deadline").value = "overdue";
    get("role-deadline").change();
    assert.equal(get("role-cards").children.length, 1);
    assert.equal(get("role-feedback").textContent, "1 of 3 assignments");
});

test("courier pickup date uses the browser local day", () => {
    const {get, role} = roleHarness("courier");
    const date = new Date(2030, 1, 7, 23).toISOString();
    role.setJobs([job("Scheduled", {pickup_at: date}), job("Unscheduled")]);
    get("role-pickup-day").value = "2030-02-07";
    get("role-pickup-day").change();
    assert.equal(role.localPickupDay(date), "2030-02-07");
    assert.equal(get("role-feedback").textContent, "1 of 2 assignments");
});

test("handoff notes are retained only for the same request and stage", () => {
    const {get, role} = roleHarness("courier");
    const first = job("One");
    const second = job("Two");
    const note = get("handoff-form").elements.note;
    role.setJobs([first, second]);
    role.openDetails(first);
    note.value = "Use the side entrance.";
    note.input();
    role.openDetails(second);
    assert.equal(note.value, "");
    role.openDetails(first);
    assert.equal(note.value, "Use the side entrance.");
    first.status = "picked_up";
    role.openDetails(first);
    assert.equal(note.value, "");
});

test("assignment CSV escapes text cells and includes recorded pickup count", () => {
    const {role} = roleHarness("courier");
    const csv = role.courierQueueCsv([
        job("=SAMPLE", {origin: 'Clinic "East"', picked_up_count: 3}),
    ]);
    assert.match(csv, /Collected containers/);
    assert.ok(csv.includes("\"'=SAMPLE\",\"Clinic \"\"East\"\"\""));
    assert.ok(csv.endsWith('"5","3"'));
});
