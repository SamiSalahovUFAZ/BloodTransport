import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const script = readFileSync(new URL("../../src/static/dispatcher.js", import.meta.url), "utf8");
const actions = new Map();
function makeNode() {
    return {
        value: "", textContent: "{}", dataset: {},
        addEventListener(name, callback) { this[name] = callback; },
        setAttribute() {}, append() {}, replaceChildren() {},
        querySelector() { return makeNode(); },
    };
}
function get(id) {
    if (!actions.has(id)) actions.set(id, makeNode());
    return actions.get(id);
}
const document = {
    getElementById: get,
    createElement: makeNode,
    querySelector: () => ({content: "test"}),
    querySelectorAll: () => [],
};
const dispatcher = vm.runInNewContext(
    script.replace(/\nrefreshQueue\(\);\s*$/u, "") + `
    ({ selection: batchSelection, render: (next) => { requests = next; renderQueue(); }, courierWorkload, requestsToCsv });`,
    {document},
);
const request = (id, extra = {}) => ({
    id: String(id), sample_code: "Sample " + id, origin: "Clinic", destination: "Lab", status: "pending",
    priority: "standard", revision: 1, ...extra,
});

test("select visible pending requests, keep the cap, and clear selections across filters", () => {
    get("sort").value = "newest";
    const jobs = Array.from({length: 55}, (_, i) => request(i, i === 2 ? {status: "assigned"} : {}));
    get("search").value = "Sample 54";
    dispatcher.render(jobs);
    get("batch-select-visible").click();
    assert.deepEqual([...dispatcher.selection.keys()], ["54"]);
    get("search").value = "";
    dispatcher.render(jobs);
    get("batch-select-visible").click();
    assert.equal(dispatcher.selection.size, 50);
    assert.equal(dispatcher.selection.has("2"), false);
    assert.equal(get("batch-select-visible").disabled, true);
    get("search").value = "Sample 53";
    dispatcher.render(jobs);
    get("batch-clear").click();
    assert.equal(dispatcher.selection.size, 0);
    assert.equal(get("batch-open").disabled, true);
});

test("workload excludes finished deliveries and groups every registered courier", () => {
    const deadline = "2025-01-01T10:00:00Z";
    const totals = dispatcher.courierWorkload([
        request(1, {courier_name: "Alex", status: "assigned", due_at: deadline}),
        request(2, {courier_name: "Alex", status: "picked_up"}),
        request(3, {courier_name: "Lee", status: "delivered", due_at: deadline}),
    ], ["Lee", "Alex"], Date.parse("2025-01-02T10:00:00Z"));
    assert.equal(JSON.stringify(totals), JSON.stringify([
        {name: "Alex", active: 2, inTransit: 1, overdue: 1},
        {name: "Lee", active: 0, inTransit: 0, overdue: 0},
    ]));
});

test("CSV distinguishes a recorded zero from missing legacy counts", () => {
    const lines = dispatcher.requestsToCsv([
        request(1, {container_count: 5}),
        request(2, {container_count: 5, picked_up_count: 3, received_count: 0}),
    ]).split("\r\n");
    assert.match(lines[0], /Planned containers.*Picked up containers.*Accepted containers/);
    assert.match(lines[1], /"?5"?,("")?,("")?$/);
    assert.match(lines[2], /"?5"?,"?3"?,"?0"?$/);
});
