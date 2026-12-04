const form = document.querySelector("#sample-intake");
const error = document.querySelector("#sample-intake-error");
const csrf = document.querySelector('meta[name="csrf-token"]').content;
const submit = form.querySelector('button[type="submit"]');

const scan = document.querySelector("#sample-scan-input");
const scanResult = document.querySelector("#sample-scan-result");

function findSample() {
    const value = scan.value.trim();
    const target = value.match(/\/samples\/scan\/[^/]+\/([a-f0-9-]{36})$/i);
    const fields = Array.from(form.querySelectorAll("[data-sample-id]"));
    const entry = fields.find((row) => target
        ? row.dataset.sampleId === target[1].toLowerCase()
        : row.dataset.sampleCode.toLowerCase() === value.toLowerCase());
    if (!entry) {
        scanResult.textContent = "No matching sample in this shipment.";
        return;
    }
    scanResult.textContent = "Found " + entry.dataset.sampleCode + ".";
    entry.querySelector('[name="sample_status"]').focus();
}

document.querySelector("#sample-scan-find").addEventListener("click", findSample);
scan.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    findSample();
});

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const sampleReceipts = Array.from(form.querySelectorAll("[data-sample-id]"), (entry) => ({
        id: entry.dataset.sampleId,
        status: entry.querySelector('[name="sample_status"]').value,
        note: entry.querySelector('[name="sample_note"]').value,
    }));
    const payload = {
        sample_receipts: sampleReceipts,
        condition: form.elements.condition.value,
        note: form.elements.note.value,
        received_count: form.elements.received_count.valueAsNumber,
        revision: Number(form.dataset.revision),
    };
    submit.disabled = true;
    error.hidden = true;
    try {
        const response = await fetch(form.dataset.receiptUrl, {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf},
            body: JSON.stringify(payload),
        });
        if (!response.ok) {
            const result = await response.json().catch(() => ({}));
            throw new Error(result.error || "Could not record intake.");
        }
        window.location.reload();
    } catch (failure) {
        error.textContent = failure.message;
        error.hidden = false;
        submit.disabled = false;
    }
});
