# Next Steps

## 1. xlsx upload via the UI
A drag-and-drop import button in the app so anyone can re-import without touching a terminal. Most useful if others on the team ever need to refresh the data themselves.

## 2. Status one-click edit in the Tracker
The same inline-edit pattern already used for Product and Allocation % — click the status chip, get a dropdown, save immediately. Right now status requires opening the full modal.

## 3. Person overload indicator in the Tracker
A small warning icon on any assignment row where that person's total allocation in the overlapping months exceeds 100%. Surfaces commitment risk without switching to the Capacity tab.

## 4. Account pipeline view
A fifth tab showing demand grouped by account — total headcount booked, status breakdown, months active. Useful for commercial conversations and spotting which accounts are consuming most capacity.

## 5. Auto-start on Mac login
A `make enable` target that registers the container as a launchd service, so the app is available at `http://localhost:8000` automatically after each reboot without running `make start`.
