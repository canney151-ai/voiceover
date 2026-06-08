.PHONY: build run stop restart logs shell download-model install-systemd setup-uinput

IMAGE   := voiceover
MODEL   ?= large-v3-turbo

# Ensure model storage directory exists before any compose operation
MODELS_DIR := $(HOME)/.local/share/voiceover/models
$(shell mkdir -p $(MODELS_DIR))

COMPOSE := VOICEOVER_MODELS_DIR=$(MODELS_DIR) podman-compose

build:
	$(COMPOSE) build

run: check-model
	@pgrep -x ydotoold >/dev/null 2>&1 || (nohup ydotoold >/dev/null 2>&1 & sleep 0.3 && echo "ydotoold started")
	$(COMPOSE) up -d
	@echo "VoiceOver started. Use 'make logs' to watch output, 'make stop' to quit."

stop:
	$(COMPOSE) down

restart: stop run

logs:
	$(COMPOSE) logs -f

shell:
	podman exec -it $(IMAGE) /bin/bash

# Download a whisper.cpp GGML model into the named volume
download-model:
	@echo "Downloading model: $(MODEL)"
	@mkdir -p $(MODELS_DIR)
	bash scripts/download-model.sh $(MODEL) $(MODELS_DIR)

check-model:
	@if [ ! -f "$(MODELS_DIR)/ggml-$(MODEL).bin" ]; then \
		echo "Model not found. Run: make download-model MODEL=$(MODEL)"; \
		exit 1; \
	fi

# Install as a Podman Quadlet systemd user service
install-systemd:
	mkdir -p ~/.config/containers/systemd
	cp systemd/voiceover.container ~/.config/containers/systemd/
	systemctl --user daemon-reload
	@echo ""
	@echo "Installed. Commands:"
	@echo "  systemctl --user start voiceover"
	@echo "  systemctl --user stop  voiceover"
	@echo "  systemctl --user enable voiceover  # start on login"

# One-time: allow current user to write to /dev/uinput (for ydotool fallback)
setup-uinput:
	@echo 'KERNEL=="uinput", MODE="0660", GROUP="input"' | sudo tee /etc/udev/rules.d/99-voiceover-uinput.rules
	sudo udevadm control --reload-rules && sudo udevadm trigger
	sudo usermod -aG input $(shell whoami)
	@echo "Log out and back in for group changes to take effect."
