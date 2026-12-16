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
  const search = document.querySelector("#permission-search");
  search.addEventListener("input", () => {
    const query = search.value.trim().toLocaleLowerCase("vi");
    for (const item of Array.from(permissionTree.querySelectorAll("li")).reverse()) {
      item.hidden = Boolean(query && !item.textContent.toLocaleLowerCase("vi").includes(query));
      const branch = item.querySelector(":scope > details");
      if (branch && query && !item.hidden) branch.open = true;
    }
  });
  const preview = document.querySelector("#permission-preview-list");
  function addPreview(source, destination) {
    for (const item of source.children) {
      const branch = item.querySelector(":scope > details");
      const leaf = item.querySelector(':scope > label input[name="menus"]');
      if (!branch && !leaf?.checked) continue;
      const entry = document.createElement("li");
      if (branch) {
        const children = document.createElement("ul");
        addPreview(branch.querySelector(":scope > ul"), children);
        if (!children.childElementCount) continue;
        entry.textContent = branch.querySelector(":scope > summary").textContent.trim();
        entry.append(children);
      } else {
        entry.textContent = leaf.parentElement.textContent.trim();
      }
      destination.append(entry);
    }
  }
  document.querySelector("#permission-preview").addEventListener("click", () => {
    preview.replaceChildren();
    addPreview(permissionTree, preview);
    if (!preview.childElementCount) {
      const empty = document.createElement("li");
      empty.textContent = "Chưa chọn chức năng.";
      preview.append(empty);
    }
    preview.hidden = !preview.hidden;
  });
  refresh();
}

const assignmentForm = document.querySelector("#assignment-form");
if (assignmentForm) {
  assignmentForm.addEventListener("change", event => {
    if (event.target.name === "confirmed") return;
    const count = assignmentForm.querySelectorAll('input[name="users"]:checked').length;
    document.querySelector("#assignment-count").textContent = count + " tài khoản được chọn";
    assignmentForm.elements.confirmed.checked = false;
  });
}

const moveForm = document.querySelector("#catalog-move");
if (moveForm) {
  for (const button of document.querySelectorAll("[data-catalog-expand]")) {
    button.addEventListener("click", () => {
      for (const branch of document.querySelectorAll("#catalog-tree details[data-catalog-branch]")) {
        branch.open = button.dataset.catalogExpand === "open";
      }
    });
  }
  let source;
  document.querySelector("#catalog-tree").addEventListener("dragstart", event => {
    const handle = event.target.closest("[data-catalog-id]");
    if (!handle) return;
    source = handle.dataset.catalogId;
    event.dataTransfer.setData("text/plain", source);
    event.dataTransfer.effectAllowed = "move";
  });
  for (const target of document.querySelectorAll("[data-drop-placement]")) {
    target.addEventListener("dragover", event => {
      if (source && source !== target.dataset.dropId) event.preventDefault();
    });
    target.addEventListener("drop", event => {
      if (!source || source === target.dataset.dropId) return;
      event.preventDefault();
      moveForm.elements.node.value = source;
      moveForm.elements.destination.value = target.dataset.dropId;
      moveForm.elements.placement.value = target.dataset.dropPlacement;
      source = undefined;
      moveForm.requestSubmit();
    });
  }
  document.addEventListener("dragend", () => { source = undefined; });
}
