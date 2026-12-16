"use strict";

const { menuRevision, menuPath } = document.body.dataset;
let unsaved = false;
document.addEventListener("input", event => {
  if (event.target.form?.method.toLowerCase() === "post") unsaved = true;
});
document.addEventListener("submit", () => { unsaved = false; });
window.addEventListener("beforeunload", event => {
  if (unsaved) {
    event.preventDefault();
    event.returnValue = "";
  }
});

async function refreshMenu() {
  if (!menuRevision || document.hidden) return;
  try {
    const response = await fetch("/session/menu-revision?path=" + encodeURIComponent(menuPath));
    if (response.status === 401 || response.status === 403) {
      unsaved = false;
      location.replace(response.status === 401 ? "/login?notice=expired" : "/session/home?notice=revoked");
    } else if (response.ok && !unsaved) {
      const { revision } = await response.json();
      if (revision !== menuRevision) location.replace(location.pathname + location.search);
    }
  } catch {
    // A transient transport error will be retried on the next interval.
  }
}

window.setInterval(refreshMenu, 15000);
