# BloodTransport workspace guide

Use a local demo database and sample codes such as `DEMO-001` when following this guide. Create a dispatcher, a courier, and a laboratory account from the registration page. Use the same laboratory name in its registration and in the request's delivery location.

## Dispatcher

1. Create a transport request with the sample code, pickup location, laboratory and planned container count. Add a pickup time and deadline if the request has a schedule.
2. Search or filter the queue, then use **Select visible pending** to add the matching unassigned requests to the current selection. Selection carries across filters and is limited to 50. **Clear selection** removes all selections.
3. Choose **Assign selected**, verify the preview, pick a registered courier, and confirm. If a request was changed after selection, the result lists it as skipped. Refresh and inspect it before trying again.
4. Open **Courier workload** to see who has active, in-transit, or overdue assignments. Active workload covers assigned and picked-up requests.
5. **Export CSV** exports the filtered queue. Planned, collected, and accepted counts occupy separate columns. Empty cells mean a count was not recorded, and zero is a recorded count.

Verify with two pending requests and one already assigned request. Select the visible pending requests, change a filter, and clear the selection. Re-select the intended rows, assign them, and confirm the courier workload increased.

## Courier

The workspace shows the requests assigned to the signed-in courier. Use **Scheduled pickup date** for the local date of planned pickups, or choose **Overdue only** to find active assignments past their delivery deadline. These filters can be combined. **Export assignments** downloads the current filtered list and displays its timestamps in UTC.

For pickup, open the request and enter the actual collected count. Compare it with the planned count shown in the form. If it differs, explain the discrepancy before confirming. The request history records the count, and the difference creates an incident.

For delivery, reopen the request after pickup and confirm delivery. A note can identify the receiving desk or explain the handoff. The workspace remembers an unsent handoff note when you switch between requests in the same open page. The note belongs to that request and stage and clears after successful submission.

Verify with a request planned for five containers. Record pickup of three with a note, deliver the request, and confirm that the history shows the pickup discrepancy and delivery separately.

## Laboratory

The queue contains requests addressed to the laboratory selected when registering the account. Use **Ready for intake** to find deliveries awaiting receipt. **Follow-up** shows partial receipts and records with open issues. The outcome totals reflect the current filters. **Export intake records** downloads the visible rows with collected and accepted counts.

When recording intake, compare the accepted count with the collected count shown in the form. For older requests without a recorded pickup count, the planned count serves as the reference.

| Outcome | Accepted count | Receipt note |
| --- | --- | --- |
| Accepted | All collected containers | Optional |
| Partial receipt | At least one and fewer than all collected containers | Required |
| Received with issue | Zero to all collected containers | Required |

After submission, the received count and outcome appear in the request. A partial receipt or receipt with an issue also opens an incident for the dispatcher to review.

Verify using the courier scenario above. Try entering four accepted containers when three were collected, then record a partial receipt of two with a reason. Check that the request appears in Follow-up and that the export contains three collected and two accepted.

## Individual sample manifests

Open **Samples** to find shipments available to your role. Dispatchers can enter sample codes one per line before pickup. Codes are unique within a shipment. Print each sample's QR label from its entry. A scan opens the matching sample in its shipment manifest after sign-in.

Couriers can open **Sample manifest** from their assignment details and verify the sample list during handoff. The laboratory can open the same manifest after delivery and mark each sample Accepted, Missing, or Needs review. Missing samples and samples needing review require a note. Enter the separate count of accepted containers, select the shipment outcome, and confirm. The manifest records the staff member and time, and shipment issues appear in the dispatcher incident centre. Shipments without individually registered samples use the standard receipt form.

## Approving registrations

New staff submit an application. The first administrator is created from the trusted hosting console using `flask --app src.app create-admin` with the same `DATABASE_PATH` as the web service. Enter the password at the prompt. To use a verified existing dispatcher account instead, run `flask --app src.app promote-first-admin --username <username>`.

- The administrator opens **Applications** to approve dispatcher access.
- An approved dispatcher opens **Applications** to review courier and laboratory requests. Applicants upload an authorization and a licence or qualification as two PDFs, each up to 2 MB.
- When rejecting, enter a reason. Applicants see their status and can submit again. Files are available only to reviewers while the application is pending. The application removes its copies after a decision and retains the decision, reviewer, date and note.
- Old accounts that predate approval are reviewed before regaining access. Previously recorded transport data stays in the database.

Use test PDFs for demonstrations. An administrator account cannot be created through public registration.
