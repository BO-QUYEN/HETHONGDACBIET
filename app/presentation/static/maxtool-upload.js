"use strict";

for (const field of document.querySelectorAll("[data-maxtool-upload]")) {
  const input = field.querySelector('input[type="file"]');
  const error = field.querySelector('[role="status"]');
  const guide = field.querySelector("[data-upload-guide]");
  const limit = Number(field.dataset.limit);
  const format = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 });

  const validate = () => {
    const file = input.files[0];
    const oversized = file && file.size > limit;
    const message = oversized
      ? `Tệp đã chọn nặng ${format.format(file.size / 1_000_000)} MB, vượt mức ${format.format(limit / 1_000_000)} MB. Hãy làm theo hướng dẫn bên dưới.`
      : "";
    input.setCustomValidity(message);
    error.textContent = message;
    error.hidden = !oversized;
    if (oversized) guide.open = true;
    return !oversized;
  };
  input.addEventListener("change", validate);
  window.addEventListener("pageshow", validate);
  input.form.addEventListener("submit", event => {
    if (!validate()) {
      event.preventDefault();
      input.reportValidity();
    }
  });
}
