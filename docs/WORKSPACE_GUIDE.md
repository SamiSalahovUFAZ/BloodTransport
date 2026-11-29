# BloodTransport workspace guide

Use a local demo database and sample codes such as `DEMO-001` when following this guide. Create a dispatcher, a courier, and a laboratory account from the registration page. Use the same laboratory name in its registration and in the request's delivery location.

## Dispatcher

1. Create a transport request with the sample code, pickup location, laboratory and planned container count. Add a pickup time and deadline if the request has a schedule.
2. Search or filter the queue, then use **Select visible pending** to add the matching unassigned requests to the current selection. Selection carries across filters and is limited to 50. **Clear selection** removes all selections.
3. Choose **Assign selected**, verify the preview, pick a registered courier, and confirm. If a request was changed after selection, the result lists it as skipped. Refresh and inspect it before trying again.
4. Open **Courier workload** to see who has active, in-transit, or overdue assignments. Active workload covers assigned and picked-up requests.
5. **Export CSV** exports the filtered queue. Planned, collected, and accepted counts occupy separate columns. Empty cells mean a count was not recorded, and zero is a recorded count.

Verify with two pending requests and one already assigned request. Select the visible pending requests, change a filter, and clear the selection. Re-select the intended rows, assign them, and confirm the courier workload increased.
