import assert from "node:assert/strict";
import test from "node:test";
import {job, roleHarness} from "./role-harness.mjs";

test("follow-up queue includes partial receipts and open incidents", () => {
    const {get, role} = roleHarness("laboratory");
    role.setJobs([
        job("Partial", {status: "received", receipt_condition: "partial"}),
        job("Incident", {status: "received", receipt_condition: "issue", open_incidents: 1}),
        job("Clear", {status: "received", receipt_condition: "accepted", open_incidents: 0}),
    ]);
    get("role-follow-up").value = "follow-up";
    get("role-follow-up").change();
    assert.equal(get("role-feedback").textContent, "2 of 3 samples");
    assert.equal(get("intake-totals").textContent, "0 ready for intake · 0 accepted · 1 partial · 1 received with issue");
});

test("partial receipt uses collected count and requires a nonblank note", () => {
    const {get, role} = roleHarness("laboratory");
    const delivery = job("Intake", {status: "delivered", container_count: 5, picked_up_count: 3});
    role.setJobs([delivery]);
    const form = get("receipt-form");
    const {condition, received_count, note} = form.elements;
    condition.value = "accepted";
    received_count.valueAsNumber = 2;
    role.validateReceipt(delivery, form);
    assert.equal(received_count.max, 3);
    assert.match(received_count.validationMessage, /count difference/);
    condition.value = "partial";
    note.value = " ";
    role.validateReceipt(delivery, form);
    assert.equal(received_count.validationMessage, "");
    assert.match(note.validationMessage, /receipt note/);
    note.value = "Damaged seal";
    role.validateReceipt(delivery, form);
    assert.equal(note.validationMessage, "");
    assert.match(get("receipt-count-summary").textContent, /Collected: 3 · Accepted: 2/);
    received_count.valueAsNumber = 3;
    role.validateReceipt(delivery, form);
    assert.match(received_count.validationMessage, /fewer than all/);
});

test("intake CSV keeps a zero accepted count and the receipt outcome", () => {
    const {role} = roleHarness("laboratory");
    const csv = role.laboratoryQueueCsv([
        job("Issue", {status: "received", receipt_condition: "issue", picked_up_count: 3, received_count: 0, open_incidents: 1}),
    ]);
    assert.match(csv, /Received with issue/);
    assert.ok(csv.endsWith('"5","3","0","1"'));
});
