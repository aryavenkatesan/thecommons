// rules.json is the real barrier. This also covers forms that submit with GET,
// and keeps a page from showing its "thank you" state.
window.addEventListener("submit", (e) => {
  e.preventDefault();
  e.stopImmediatePropagation();
}, true);
HTMLFormElement.prototype.submit = () => {};
