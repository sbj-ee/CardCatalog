(() => {
  const state = {
    cards: [],
    total: 0,
    categories: [],
    stats: null,
    currentIndex: 0,
    view: "rolodex",
    flipped: false,
    filters: {
      q: "",
      category: "",
      letter: "",
      index_by: "title",
      status: "",
      tag: "",
    },
    autosaveTimer: null,
    searchTimer: null,
    touchStartX: 0,
    touchStartY: 0,
  };

  const els = {
    drawerSidebar: document.getElementById("drawerSidebar"),
    drawerToggleBtn: document.getElementById("drawerToggleBtn"),
    sidebarBackdrop: document.getElementById("sidebarBackdrop"),
    drawerList: document.getElementById("drawerList"),
    catalogSummary: document.getElementById("catalogSummary"),
    searchInput: document.getElementById("searchInput"),
    clearSearchBtn: document.getElementById("clearSearchBtn"),
    viewRolodexBtn: document.getElementById("viewRolodexBtn"),
    viewGridBtn: document.getElementById("viewGridBtn"),
    rescanBtn: document.getElementById("rescanBtn"),
    azRail: document.getElementById("azRail"),
    activeFilters: document.getElementById("activeFilters"),
    rolodexView: document.getElementById("rolodexView"),
    gridView: document.getElementById("gridView"),
    cardGrid: document.getElementById("cardGrid"),
    emptyState: document.getElementById("emptyState"),
    resetFiltersBtn: document.getElementById("resetFiltersBtn"),
    cardFlipper: document.getElementById("cardFlipper"),
    card3d: document.getElementById("card3d"),
    prevCardBtn: document.getElementById("prevCardBtn"),
    nextCardBtn: document.getElementById("nextCardBtn"),
    deckPosition: document.getElementById("deckPosition"),
    deckDrawerLabel: document.getElementById("deckDrawerLabel"),
    rolodexStrip: document.getElementById("rolodexStrip"),
    frontCallNo: document.getElementById("frontCallNo"),
    frontPrivacyStamp: document.getElementById("frontPrivacyStamp"),
    frontEditedStamp: document.getElementById("frontEditedStamp"),
    frontStatusStamp: document.getElementById("frontStatusStamp"),
    frontTitle: document.getElementById("frontTitle"),
    frontAuthor: document.getElementById("frontAuthor"),
    frontYear: document.getElementById("frontYear"),
    frontEdition: document.getElementById("frontEdition"),
    frontIsbn: document.getElementById("frontIsbn"),
    frontPages: document.getElementById("frontPages"),
    frontFormat: document.getElementById("frontFormat"),
    frontSize: document.getElementById("frontSize"),
    frontTags: document.getElementById("frontTags"),
    frontNotesBox: document.getElementById("frontNotesBox"),
    frontNotesText: document.getElementById("frontNotesText"),
    openFileBtn: document.getElementById("openFileBtn"),
    downloadFileLink: document.getElementById("downloadFileLink"),
    flipToNotesBtn: document.getElementById("flipToNotesBtn"),
    flipToFrontBtn: document.getElementById("flipToFrontBtn"),
    cardEditForm: document.getElementById("cardEditForm"),
    editNotes: document.getElementById("editNotes"),
    editTitle: document.getElementById("editTitle"),
    editAuthor: document.getElementById("editAuthor"),
    editStatus: document.getElementById("editStatus"),
    editYear: document.getElementById("editYear"),
    editEdition: document.getElementById("editEdition"),
    editIsbn: document.getElementById("editIsbn"),
    editTags: document.getElementById("editTags"),
    saveIndicator: document.getElementById("saveIndicator"),
    viewerModal: document.getElementById("viewerModal"),
    viewerBackdrop: document.getElementById("viewerBackdrop"),
    viewerModalTitle: document.getElementById("viewerModalTitle"),
    viewerModalPath: document.getElementById("viewerModalPath"),
    viewerNewTabLink: document.getElementById("viewerNewTabLink"),
    viewerDownloadLink: document.getElementById("viewerDownloadLink"),
    closeViewerBtn: document.getElementById("closeViewerBtn"),
    viewerFrame: document.getElementById("viewerFrame"),
    toast: document.getElementById("toast"),
  };

  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => els.toast.classList.add("hidden"), 3200);
  }

  function formatBytes(bytes) {
    if (!bytes) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    let val = bytes;
    let idx = 0;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx += 1;
    }
    return (val >= 10 || idx === 0 ? val.toFixed(0) : val.toFixed(1)) + " " + units[idx];
  }

  function currentCard() {
    return state.cards[state.currentIndex] || null;
  }

  async function apiJson(url, opts) {
    const res = await fetch(url, opts || {});
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail = body.detail || detail;
      } catch (_) {}
      throw new Error(detail);
    }
    return res.json();
  }

  function buildAzRail() {
    const letters = [""].concat("ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("")).concat(["#"]);
    els.azRail.innerHTML = "";
    for (const ltr of letters) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "az-btn" + (state.filters.letter === ltr ? " active" : "");
      btn.textContent = ltr === "" ? "All" : ltr;
      btn.dataset.letter = ltr;
      btn.addEventListener("click", () => {
        state.filters.letter = ltr;
        state.currentIndex = 0;
        buildAzRail();
        loadCards();
      });
      els.azRail.appendChild(btn);
    }
  }

  function renderDrawers() {
    els.drawerList.innerHTML = "";
    const totalActive = state.stats ? state.stats.active_cards : state.total;
    const fnOnlyCount = state.stats ? state.stats.filename_only_cards : 0;
    els.catalogSummary.textContent =
      totalActive + " cards · " + state.categories.length + " drawers" +
      (fnOnlyCount ? " · " + fnOnlyCount + " private" : "");

    const drawers = [
      { category: "", label: "All Drawers", count: totalActive, filename_only: false },
    ].concat(
      state.categories.map((c) => ({
        category: c.category,
        label: c.category,
        count: c.count,
        filename_only: c.filename_only,
      }))
    );

    for (const d of drawers) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "drawer-item" + (state.filters.category === d.category ? " active" : "");

      const frame = document.createElement("div");
      frame.className = "drawer-label-frame";
      const slip = document.createElement("div");
      slip.className = "drawer-label-slip";

      const nameEl = document.createElement("span");
      nameEl.className = "drawer-name";
      nameEl.textContent = d.label;

      const badges = document.createElement("span");
      badges.className = "drawer-badges";
      if (d.filename_only) {
        const lock = document.createElement("span");
        lock.className = "drawer-lock";
        lock.title = "Filename-only folder (contents never read)";
        lock.textContent = "🔒";
        badges.appendChild(lock);
      }
      const countEl = document.createElement("span");
      countEl.className = "drawer-count";
      countEl.textContent = String(d.count);
      badges.appendChild(countEl);

      slip.append(nameEl, badges);
      frame.appendChild(slip);

      const pull = document.createElement("span");
      pull.className = "drawer-pull";
      pull.setAttribute("aria-hidden", "true");

      btn.append(frame, pull);
      btn.addEventListener("click", () => {
        state.filters.category = d.category;
        state.currentIndex = 0;
        closeMobileSidebar();
        renderDrawers();
        loadCards();
      });
      els.drawerList.appendChild(btn);
    }
  }

  function renderActiveFilters() {
    const chips = [];
    if (state.filters.q) {
      chips.push({
        label: 'Search: "' + state.filters.q + '"',
        clear: () => {
          state.filters.q = "";
          els.searchInput.value = "";
          els.clearSearchBtn.classList.add("hidden");
        },
      });
    }
    if (state.filters.category) {
      chips.push({
        label: "Drawer: " + state.filters.category,
        clear: () => {
          state.filters.category = "";
          renderDrawers();
        },
      });
    }
    if (state.filters.letter) {
      chips.push({
        label: "Tab: " + state.filters.letter,
        clear: () => {
          state.filters.letter = "";
          buildAzRail();
        },
      });
    }
    if (state.filters.status) {
      chips.push({
        label: "Status: " + state.filters.status,
        clear: () => {
          state.filters.status = "";
          syncStatusPills();
        },
      });
    }
    if (state.filters.tag) {
      chips.push({
        label: "Tag: #" + state.filters.tag,
        clear: () => {
          state.filters.tag = "";
        },
      });
    }

    if (!chips.length) {
      els.activeFilters.classList.add("hidden");
      els.activeFilters.innerHTML = "";
      return;
    }

    els.activeFilters.classList.remove("hidden");
    els.activeFilters.innerHTML = "<span>Active filters:</span>";
    for (const c of chips) {
      const span = document.createElement("span");
      span.className = "filter-chip";
      const txt = document.createElement("span");
      txt.textContent = c.label;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "✕";
      btn.addEventListener("click", () => {
        c.clear();
        state.currentIndex = 0;
        loadCards();
      });
      span.append(txt, btn);
      els.activeFilters.appendChild(span);
    }
  }

  function renderRolodexCard() {
    const card = currentCard();
    els.deckDrawerLabel.textContent = state.filters.category || "All Drawers";

    if (!card) {
      els.emptyState.classList.remove("hidden");
      els.cardFlipper.classList.add("hidden");
      els.rolodexStrip.innerHTML = "";
      els.deckPosition.textContent = "Card 0 of 0";
      els.prevCardBtn.disabled = true;
      els.nextCardBtn.disabled = true;
      return;
    }

    els.emptyState.classList.add("hidden");
    els.cardFlipper.classList.remove("hidden");
    els.deckPosition.textContent = "Card " + (state.currentIndex + 1) + " of " + state.cards.length;
    els.prevCardBtn.disabled = state.cards.length <= 1;
    els.nextCardBtn.disabled = state.cards.length <= 1;

    els.frontCallNo.textContent = card.relative_path;
    els.frontPrivacyStamp.classList.toggle("hidden", !card.filename_only);
    els.frontEditedStamp.classList.toggle("hidden", !card.user_edited);

    els.frontStatusStamp.textContent = card.status.toUpperCase();
    els.frontStatusStamp.className = "ink-stamp status-" + card.status.toLowerCase();

    els.frontTitle.textContent = card.title;
    els.frontAuthor.textContent = card.author ? "by " + card.author : "Author not recorded";
    els.frontYear.textContent = card.year || "—";
    els.frontEdition.textContent = card.edition || "—";
    els.frontIsbn.textContent = card.isbn || "—";
    els.frontPages.textContent = card.filename_only
      ? "Private"
      : (card.page_count != null ? card.page_count + " pp." : "—");
    els.frontFormat.textContent = (card.extension || "file").toUpperCase();
    els.frontSize.textContent = formatBytes(card.size_bytes);

    els.frontTags.innerHTML = "";
    for (const tag of card.tag_list || []) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "tag-chip";
      chip.textContent = "#" + tag;
      chip.addEventListener("click", () => {
        state.filters.tag = tag;
        state.currentIndex = 0;
        loadCards();
      });
      els.frontTags.appendChild(chip);
    }

    const notesClean = (card.notes || "").trim();
    if (notesClean) {
      els.frontNotesText.textContent = card.notes;
      els.frontNotesText.classList.remove("placeholder");
    } else {
      els.frontNotesText.textContent = "No notes yet — click here or press N to flip card and jot notes…";
      els.frontNotesText.classList.add("placeholder");
    }

    els.downloadFileLink.href = "/api/cards/" + card.id + "/download";

    els.editNotes.value = card.notes || "";
    els.editTitle.value = card.title || "";
    els.editAuthor.value = card.author || "";
    els.editStatus.value = card.status || "Unread";
    els.editYear.value = card.year || "";
    els.editEdition.value = card.edition || "";
    els.editIsbn.value = card.isbn || "";
    els.editTags.value = card.tags || "";
    els.saveIndicator.textContent = card.user_edited
      ? "Saved · Rescan-protected"
      : "Rescan-protected";

    renderRolodexStrip();
  }

  function renderRolodexStrip() {
    els.rolodexStrip.innerHTML = "";
    if (state.cards.length <= 1) return;

    const start = Math.max(0, state.currentIndex - 3);
    const end = Math.min(state.cards.length, start + 8);
    for (let i = start; i < end; i++) {
      const c = state.cards[i];
      const pill = document.createElement("button");
      pill.type = "button";
      pill.className = "strip-pill" + (i === state.currentIndex ? " active" : "");
      const t = document.createElement("span");
      t.className = "strip-pill-title";
      t.textContent = c.title;
      const sub = document.createElement("span");
      sub.className = "strip-pill-sub";
      sub.textContent = c.category + (c.author ? " · " + c.author : "");
      pill.append(t, sub);
      pill.addEventListener("click", () => {
        setFlipped(false);
        state.currentIndex = i;
        renderRolodexCard();
      });
      els.rolodexStrip.appendChild(pill);
    }
  }

  function renderGridView() {
    els.cardGrid.innerHTML = "";
    if (!state.cards.length) {
      els.cardGrid.innerHTML = '<div class="index-card-surface empty-inner"><p class="empty-title">No matching catalog cards.</p></div>';
      return;
    }

    for (let i = 0; i < state.cards.length; i++) {
      const c = state.cards[i];
      const div = document.createElement("article");
      div.className = "mini-card index-card-surface";
      div.tabIndex = 0;

      const top = document.createElement("div");
      top.className = "mini-card-top";
      const cat = document.createElement("span");
      cat.textContent = (c.filename_only ? "🔒 " : "") + c.category + (c.year ? " · " + c.year : "");
      const stamp = document.createElement("span");
      stamp.className = "ink-stamp status-" + c.status.toLowerCase();
      stamp.textContent = c.status;
      top.append(cat, stamp);

      const h3 = document.createElement("h3");
      h3.className = "mini-card-title";
      h3.textContent = c.title;

      const auth = document.createElement("div");
      auth.className = "mini-card-author";
      auth.textContent = c.author || c.filename;

      div.append(top, h3, auth);

      if ((c.notes || "").trim()) {
        const noteEl = document.createElement("div");
        noteEl.className = "mini-card-note";
        noteEl.textContent = c.notes;
        div.appendChild(noteEl);
      }

      const openCard = () => {
        state.currentIndex = i;
        setView("rolodex");
        setFlipped(false);
        renderRolodexCard();
      };
      div.addEventListener("click", openCard);
      div.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openCard();
        }
      });
      els.cardGrid.appendChild(div);
    }
  }

  function setView(mode) {
    state.view = mode;
    els.viewRolodexBtn.classList.toggle("active", mode === "rolodex");
    els.viewGridBtn.classList.toggle("active", mode === "grid");
    els.rolodexView.classList.toggle("hidden", mode !== "rolodex");
    els.gridView.classList.toggle("hidden", mode !== "grid");
    if (mode === "grid") {
      renderGridView();
    } else {
      renderRolodexCard();
    }
  }

  function setFlipped(flipped, focusNotes) {
    state.flipped = flipped;
    els.card3d.classList.toggle("flipped", flipped);
    if (flipped && focusNotes) {
      setTimeout(() => els.editNotes.focus(), 260);
    }
  }

  function stepCard(delta) {
    if (state.cards.length <= 1) return;
    setFlipped(false);
    state.currentIndex = (state.currentIndex + delta + state.cards.length) % state.cards.length;
    els.card3d.classList.remove("spin-next", "spin-prev");
    void els.card3d.offsetWidth;
    els.card3d.classList.add(delta > 0 ? "spin-next" : "spin-prev");
    renderRolodexCard();
  }

  async function saveCurrentCard(silent) {
    const card = currentCard();
    if (!card) return;
    els.saveIndicator.textContent = "Saving…";
    const payload = {
      title: els.editTitle.value.trim() || card.title,
      author: els.editAuthor.value.trim(),
      year: els.editYear.value.trim(),
      edition: els.editEdition.value.trim(),
      isbn: els.editIsbn.value.trim(),
      status: els.editStatus.value,
      tags: els.editTags.value,
      notes: els.editNotes.value,
    };
    try {
      const updated = await apiJson("/api/cards/" + card.id, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      state.cards[state.currentIndex] = updated;
      els.saveIndicator.textContent = "✓ Saved · Rescan-protected";
      renderRolodexCard();
      if (!silent) {
        showToast("Card saved (protected across rescans).");
      }
    } catch (err) {
      els.saveIndicator.textContent = "Save failed";
      showToast("Save error: " + err.message);
    }
  }

  function openViewerForCurrentCard() {
    const card = currentCard();
    if (!card) return;
    const viewUrl = "/api/cards/" + card.id + "/view";
    const downloadUrl = "/api/cards/" + card.id + "/download";
    if (card.extension === "pdf" || card.extension === "txt" || card.extension === "md") {
      els.viewerModalTitle.textContent = card.title;
      els.viewerModalPath.textContent = card.relative_path;
      els.viewerNewTabLink.href = viewUrl;
      els.viewerDownloadLink.href = downloadUrl;
      els.viewerFrame.src = viewUrl;
      els.viewerModal.classList.remove("hidden");
    } else {
      window.open(viewUrl, "_blank", "noopener");
    }
  }

  function closeViewer() {
    els.viewerModal.classList.add("hidden");
    els.viewerFrame.src = "about:blank";
  }

  function syncStatusPills() {
    document.querySelectorAll(".status-pill").forEach((pill) => {
      pill.classList.toggle("active", pill.dataset.status === state.filters.status);
    });
  }

  function closeMobileSidebar() {
    els.drawerSidebar.classList.remove("open");
    els.sidebarBackdrop.classList.add("hidden");
  }

  async function loadMetadata() {
    const results = await Promise.all([
      apiJson("/api/categories"),
      apiJson("/api/stats"),
    ]);
    state.categories = results[0];
    state.stats = results[1];
    renderDrawers();
  }

  async function loadCards() {
    const params = new URLSearchParams();
    params.set("index_by", state.filters.index_by);
    params.set("limit", "1000");
    if (state.filters.q) params.set("q", state.filters.q);
    if (state.filters.category) params.set("category", state.filters.category);
    if (state.filters.letter) params.set("letter", state.filters.letter);
    if (state.filters.status) params.set("status", state.filters.status);
    if (state.filters.tag) params.set("tag", state.filters.tag);

    const data = await apiJson("/api/cards?" + params.toString());
    state.cards = data.items || [];
    state.total = data.total || 0;
    if (state.currentIndex >= state.cards.length) {
      state.currentIndex = 0;
    }
    setFlipped(false);
    renderActiveFilters();
    if (state.view === "grid") {
      renderGridView();
    } else {
      renderRolodexCard();
    }
  }

  els.drawerToggleBtn.addEventListener("click", () => {
    const opening = !els.drawerSidebar.classList.contains("open");
    els.drawerSidebar.classList.toggle("open", opening);
    els.sidebarBackdrop.classList.toggle("hidden", !opening);
  });
  els.sidebarBackdrop.addEventListener("click", closeMobileSidebar);

  els.viewRolodexBtn.addEventListener("click", () => setView("rolodex"));
  els.viewGridBtn.addEventListener("click", () => setView("grid"));

  els.searchInput.addEventListener("input", () => {
    const val = els.searchInput.value.trim();
    els.clearSearchBtn.classList.toggle("hidden", !val);
    clearTimeout(state.searchTimer);
    state.searchTimer = setTimeout(() => {
      state.filters.q = val;
      state.currentIndex = 0;
      loadCards();
    }, 180);
  });

  els.clearSearchBtn.addEventListener("click", () => {
    els.searchInput.value = "";
    els.clearSearchBtn.classList.add("hidden");
    state.filters.q = "";
    state.currentIndex = 0;
    loadCards();
  });

  document.querySelectorAll(".mode-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".mode-tab").forEach((t) => {
        t.classList.remove("active");
        t.setAttribute("aria-selected", "false");
      });
      tab.classList.add("active");
      tab.setAttribute("aria-selected", "true");
      state.filters.index_by = tab.dataset.index;
      state.currentIndex = 0;
      loadCards();
    });
  });

  document.querySelectorAll(".status-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      state.filters.status = pill.dataset.status;
      state.currentIndex = 0;
      syncStatusPills();
      loadCards();
    });
  });

  els.resetFiltersBtn.addEventListener("click", () => {
    state.filters.q = "";
    state.filters.category = "";
    state.filters.letter = "";
    state.filters.status = "";
    state.filters.tag = "";
    els.searchInput.value = "";
    els.clearSearchBtn.classList.add("hidden");
    buildAzRail();
    syncStatusPills();
    renderDrawers();
    loadCards();
  });

  els.prevCardBtn.addEventListener("click", () => stepCard(-1));
  els.nextCardBtn.addEventListener("click", () => stepCard(1));

  els.frontNotesBox.addEventListener("click", () => setFlipped(true, true));
  els.frontNotesBox.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      setFlipped(true, true);
    }
  });
  els.flipToNotesBtn.addEventListener("click", () => setFlipped(true, true));
  els.flipToFrontBtn.addEventListener("click", () => setFlipped(false));
  els.openFileBtn.addEventListener("click", openViewerForCurrentCard);

  els.cardEditForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearTimeout(state.autosaveTimer);
    await saveCurrentCard(false);
  });

  els.editNotes.addEventListener("input", () => {
    els.saveIndicator.textContent = "Unsaved notes…";
    clearTimeout(state.autosaveTimer);
    state.autosaveTimer = setTimeout(() => saveCurrentCard(true), 650);
  });

  els.rescanBtn.addEventListener("click", async () => {
    els.rescanBtn.disabled = true;
    els.rescanBtn.textContent = "Scanning…";
    try {
      const stats = await apiJson("/api/scan", { method: "POST" });
      showToast(
        "Scan complete: " + stats.total_seen + " files (" + stats.added + " added, " +
        stats.updated + " updated, " + stats.filename_only_count + " private)"
      );
      await loadMetadata();
      await loadCards();
    } catch (err) {
      showToast("Scan failed: " + err.message);
    } finally {
      els.rescanBtn.disabled = false;
      els.rescanBtn.textContent = "↻ Rescan";
    }
  });

  els.closeViewerBtn.addEventListener("click", closeViewer);
  els.viewerBackdrop.addEventListener("click", closeViewer);

  els.cardFlipper.addEventListener("touchstart", (e) => {
    if (state.flipped || !e.touches.length) return;
    state.touchStartX = e.touches[0].clientX;
    state.touchStartY = e.touches[0].clientY;
  }, { passive: true });

  els.cardFlipper.addEventListener("touchend", (e) => {
    if (state.flipped || !e.changedTouches.length) return;
    const dx = e.changedTouches[0].clientX - state.touchStartX;
    const dy = e.changedTouches[0].clientY - state.touchStartY;
    if (Math.abs(dx) > 55 && Math.abs(dx) > Math.abs(dy) * 1.4) {
      stepCard(dx < 0 ? 1 : -1);
    }
  }, { passive: true });

  document.addEventListener("keydown", (e) => {
    const tag = (e.target && e.target.tagName) || "";
    const inInput = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";

    if (e.key === "Escape") {
      if (!els.viewerModal.classList.contains("hidden")) {
        closeViewer();
      } else if (state.flipped) {
        setFlipped(false);
      }
      return;
    }

    if (inInput) return;

    if (e.key === "/") {
      e.preventDefault();
      els.searchInput.focus();
    } else if (e.key === "ArrowRight" || e.key === "j") {
      stepCard(1);
    } else if (e.key === "ArrowLeft" || e.key === "k") {
      stepCard(-1);
    } else if (e.key === "e" || e.key === "n") {
      e.preventDefault();
      if (currentCard()) setFlipped(!state.flipped, true);
    }
  });

  buildAzRail();
  Promise.all([loadMetadata(), loadCards()]).catch((err) => {
    showToast("Failed to load catalog: " + err.message);
  });
})();
