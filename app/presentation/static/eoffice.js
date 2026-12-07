"use strict";

const form = document.querySelector("#eoffice-autostart");
if (form) {
  const submit = form.querySelector("button");
  form.addEventListener("submit", () => {
    submit.hidden = true;
    form.querySelector("[role=status]").hidden = false;
  });
  form.requestSubmit();
}
