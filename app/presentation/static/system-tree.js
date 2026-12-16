"use strict";

const permissionTree = document.querySelector("#permission-tree");
if (permissionTree) {
  const leaves = root => Array.from(root.querySelectorAll('input[name="menus"]'));
  const folders = permissionTree.querySelectorAll("[data-folder]");
  function refresh() {
    for (const folder of folders) {
      const items = leaves(folder.closest("details"));
      const count = items.filter(item => item.checked).length;
      folder.checked = count > 0 && count === items.length;
      folder.indeterminate = count > 0 && count < items.length;
      folder.disabled = items.length === 0;
    }
  }
  permissionTree.addEventListener("change", event => {
    if (event.target.matches("[data-folder]")) {
      for (const item of leaves(event.target.closest("details"))) item.checked = event.target.checked;
    }
    refresh();
  });
  for (const button of document.querySelectorAll("[data-tree-command]")) {
    button.addEventListener("click", () => {
      const command = button.dataset.treeCommand;
      if (command === "check" || command === "clear") {
        for (const item of leaves(permissionTree)) item.checked = command === "check";
        refresh();
      } else {
        for (const branch of permissionTree.querySelectorAll("details")) branch.open = command === "open";
      }
    });
  }
  refresh();
}

const assignmentForm = document.querySelector("#assignment-form");
if (assignmentForm) {
  assignmentForm.addEventListener("change", event => {
    if (!event.target.matches('input[name="users"]')) return;
    const count = assignmentForm.querySelectorAll('input[name="users"]:checked').length;
    document.querySelector("#assignment-count").textContent = count + " tài khoản được chọn";
    assignmentForm.elements.confirmed.checked = false;
  });
}
