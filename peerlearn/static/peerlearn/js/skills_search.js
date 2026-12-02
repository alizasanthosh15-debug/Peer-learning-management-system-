const searchForm = document.getElementById("skill-search-form");

if (searchForm) {
  const searchInput = document.getElementById("skill-search");
  const categorySelect = document.getElementById("skill-category");
  const resultsBody = document.getElementById("skill-offers-results");
  const statusMessage = document.getElementById("skill-results-status");
  let debounceTimer;
  let activeRequest;

  function addCell(row, value) {
    const cell = document.createElement("td");
    cell.textContent = value || "";
    row.appendChild(cell);
    return cell;
  }

  function addActionLink(cell, label, url, className = "table-link") {
    if (!url) {
      return;
    }
    if (cell.childNodes.length > 0) {
      cell.appendChild(document.createTextNode(" | "));
    }
    const link = document.createElement("a");
    link.className = className;
    link.href = url;
    link.textContent = label;
    cell.appendChild(link);
  }

  function renderResults(offers) {
    resultsBody.replaceChildren();
    if (offers.length === 0) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 7;
      cell.textContent = "No matching skills found. Be the first to offer one!";
      row.appendChild(cell);
      resultsBody.appendChild(row);
      statusMessage.textContent = "No matching skills found.";
      return;
    }

    offers.forEach((offer) => {
      const row = document.createElement("tr");
      addCell(row, offer.teacher);

      const skillCell = addCell(row, offer.skill);
      if (offer.description) {
        const description = document.createElement("small");
        description.className = "cell-note";
        description.textContent = offer.description;
        skillCell.appendChild(description);
      }

      addCell(row, offer.category);
      addCell(row, offer.level);
      addCell(row, offer.duration);
      addCell(row, offer.time_credits);

      const actionsCell = document.createElement("td");
      if (offer.edit_url || offer.delete_url) {
        addActionLink(actionsCell, "Edit", offer.edit_url);
        addActionLink(actionsCell, "Delete", offer.delete_url);
      } else if (offer.request_url) {
        addActionLink(
          actionsCell,
          "Request Session",
          offer.request_url,
          "btn btn-primary request-session-button",
        );
      } else {
        actionsCell.textContent = "—";
      }
      row.appendChild(actionsCell);
      resultsBody.appendChild(row);
    });

    statusMessage.textContent = `Showing ${offers.length} matching skill offer${offers.length === 1 ? "" : "s"}.`;
  }

  async function searchSkills() {
    if (activeRequest) {
      activeRequest.abort();
    }
    const controller = new AbortController();
    activeRequest = controller;
    statusMessage.textContent = "Loading skills...";

    try {
      const parameters = new URLSearchParams(new FormData(searchForm));
      const response = await fetch(`${searchForm.dataset.apiUrl}?${parameters}`, {
        headers: { Accept: "application/json" },
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error(`Skill search failed with status ${response.status}.`);
      }
      const payload = await response.json();
      if (!Array.isArray(payload.results)) {
        throw new Error("The skill search response was invalid.");
      }
      renderResults(payload.results);
    } catch (error) {
      if (error.name === "AbortError") {
        return;
      }
      statusMessage.textContent = "Unable to load skills. Please try again.";
      console.error("Unable to load skill search results.", error);
    } finally {
      if (activeRequest === controller) {
        activeRequest = null;
      }
    }
  }

  function scheduleSearch() {
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(searchSkills, 300);
  }

  searchInput.addEventListener("input", scheduleSearch);
  categorySelect.addEventListener("change", scheduleSearch);
  searchForm.addEventListener("submit", (event) => {
    event.preventDefault();
    window.clearTimeout(debounceTimer);
    searchSkills();
  });
}
