import { readFileSync } from "node:fs";
import vm from "node:vm";

const script = readFileSync(new URL("../../src/static/role-queue.js", import.meta.url), "utf8")
    .replace(/\nperform\(refresh, id\("role-error"\)\);\s*$/u, "");

export function roleHarness(mode) {
    const nodes = new Map();
    function makeNode() {
        return {
            value: "", valueAsNumber: NaN, textContent: "", children: [], dataset: {},
            addEventListener(name, callback) { this[name] = callback; },
            append(...children) { this.children.push(...children); },
            replaceChildren(...children) { this.children = children; },
            setAttribute() {}, showModal() {},
            setCustomValidity(message) { this.validationMessage = message; },
            reset() { this.elements.note.value = ""; },
            elements: new Proxy({}, { get: (fields, name) => fields[name] ?? (fields[name] = makeNode()) }),
        };
    }
    function get(id) {
        if (mode === "courier" && ["role-condition", "role-follow-up", "receipt-form"].includes(id)) return null;
        if (mode === "laboratory" && ["role-priority", "role-deadline", "role-pickup-day", "handoff-form"].includes(id)) return null;
        if (!nodes.has(id)) nodes.set(id, makeNode());
        return nodes.get(id);
    }
    get("role-board").dataset.mode = mode;
    get("role-sample-types").textContent = "{}";
    const document = {getElementById: get, createElement: makeNode,
        querySelector: () => ({content: "test"}), querySelectorAll: () => []};
    const role = vm.runInNewContext(script + `
        perform = () => {};
        ({setJobs(next) { jobs = next; render(); }, openDetails, localPickupDay, isOverdue, courierQueueCsv, laboratoryQueueCsv,
            validateReceipt(job, form) { selectedId = job.id; updateReceiptCount(form); }});
    `, {document});
    return {get, role};
}

export function job(code, details = {}) {
    return {id: code, sample_code: code, status: "assigned", origin: "Clinic",
        destination: "Lab", priority: "standard", container_count: 5, ...details};
}
