IMAGE     := rts-tracker
CONTAINER := rts-tracker
PORT      := 8000
DATA_DIR  := $(PWD)/data

.PHONY: build start stop restart logs import shell open help

## Build the container image
build:
	podman build -t $(IMAGE) .

## Build and start the app (http://localhost:$(PORT))
start: build
	@mkdir -p $(DATA_DIR)
	podman run -d \
	  --name $(CONTAINER) \
	  -p 127.0.0.1:$(PORT):8000 \
	  -v $(DATA_DIR):/app/data:Z \
	  --replace \
	  $(IMAGE)
	@echo "Started: http://localhost:$(PORT)"

## Stop and remove the container (data is preserved in ./data/)
stop:
	podman stop $(CONTAINER) 2>/dev/null || true
	podman rm   $(CONTAINER) 2>/dev/null || true
	@echo "Stopped."

## Restart the container (picks up code changes)
restart: stop start

## Tail container logs
logs:
	podman logs -f $(CONTAINER)

## Import an xlsx file — container must be running
## Usage: make import XLSX=/path/to/RTS_Assignment_Tracker_v2.xlsx
import:
	@test -n "$(XLSX)" || (echo "Usage: make import XLSX=/path/to/file.xlsx" && exit 1)
	@podman container exists $(CONTAINER) || (echo "Container not running. Run 'make start' first." && exit 1)
	podman cp "$(XLSX)" $(CONTAINER):/tmp/import.xlsx
	podman exec $(CONTAINER) python -m app.import_excel /tmp/import.xlsx

## Open the app in the default browser (macOS)
open:
	open http://localhost:$(PORT)

## Open a shell inside the running container
shell:
	podman exec -it $(CONTAINER) /bin/bash

help:
	@grep -E '^## ' Makefile | sed 's/## //'
