PREFIX ?= $(HOME)/.local
BINDIR := $(PREFIX)/bin
LIBDIR := $(PREFIX)/lib/klippie
APPSDIR := $(PREFIX)/share/applications
ICONDIR := $(PREFIX)/share/icons/hicolor/scalable/apps
SYSTEMDDIR := $(HOME)/.config/systemd/user
FORCE ?= 0

.PHONY: all install install-system _install-system-impl

all:
	@echo "Klippie scaffold ready. Run 'make install' or 'sudo make install-system'."

install:
	@if [ "$(FORCE)" != "1" ] && [ "$$(readlink "$(BINDIR)/klippie" 2>/dev/null || true)" = "/usr/local/bin/klippie" ]; then \
		echo "ERROR: $(BINDIR)/klippie points to system-wide /usr/local/bin/klippie." >&2; \
		echo "Run 'sudo make install-system' to update the system-wide install without split-brain (or pass FORCE=1 to override)." >&2; \
		exit 1; \
	fi
	@mkdir -p $(BINDIR) $(APPSDIR) $(ICONDIR) $(SYSTEMDDIR)
	chmod +x bin/klippie
	ln -sfn "$(CURDIR)/bin/klippie" "$(BINDIR)/klippie"
	cp -f assets/klippie.svg "$(ICONDIR)/klippie.svg"
	sed -e "s|/usr/local/bin/klippie|$(BINDIR)/klippie|g" \
	    -e "s|/usr/local/share/icons/hicolor/scalable/apps/klippie.svg|$(ICONDIR)/klippie.svg|g" \
	    assets/klippie.desktop > "$(APPSDIR)/klippie.desktop"
	@echo "Installed Klippie to $(BINDIR)."

install-system:
	@$(MAKE) _install-system-impl PREFIX=/usr/local

_install-system-impl:
	@mkdir -p $(LIBDIR)/src/klippie $(LIBDIR)/bin $(LIBDIR)/assets $(APPSDIR) $(ICONDIR)
	rsync -a --delete --exclude='__pycache__' --exclude='*.pyc' src/klippie/ "$(LIBDIR)/src/klippie/"
	install -m 0755 bin/klippie "$(LIBDIR)/bin/klippie"
	install -m 0644 assets/klippie.svg "$(LIBDIR)/assets/klippie.svg"
	install -m 0644 assets/klippie.svg "$(ICONDIR)/klippie.svg"
	install -m 0644 assets/klippie.desktop "$(APPSDIR)/klippie.desktop"
	ln -sfn "$(LIBDIR)/bin/klippie" "$(BINDIR)/klippie"
	python3 -m compileall -q -f "$(LIBDIR)/src/klippie"
	@echo "Installed Klippie system-wide to $(LIBDIR) and $(BINDIR)."
